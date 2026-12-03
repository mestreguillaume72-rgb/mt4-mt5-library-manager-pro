"""Dossiers en double (2.3.0) : dossiers dont **tout** le contenu est identique.

Deux dossiers sont « en double » quand ils contiennent exactement les mêmes fichiers, aux
mêmes places (mêmes noms, mêmes sous-dossiers) et que chaque fichier a le même contenu
(empreinte SHA-256 validée). Les fichiers système (``.DS_Store``, ``Thumbs.db``,
``desktop.ini``, ``._*``) sont ignorés : le Finder et Windows les créent tout seuls.

* Un dossier dont un fichier n'est pas encore lu en entier (empreinte non validée), un lien
  ou un fichier spécial n'est **jamais** proposé (ni ses dossiers parents).
* Seuls les dossiers « les plus hauts » sont listés : si ``A`` et ``B`` sont identiques, leurs
  sous-dossiers identiques ``A/x`` et ``B/x`` ne sont pas listés en plus.
* Un dossier de chaque groupe est **gardé** (proposé : hors dossiers « copie/backup/old », le
  moins profond, le chemin le plus court ; modifiable par l'utilisateur).

Mise à la Corbeille d'un dossier en trop : il est relu sur le disque juste avant. Il est
refusé s'il contient un fichier que l'analyse ne connaît pas, s'il a changé depuis la
recherche, ou si un outil **hors de ce dossier** a besoin d'un de ses fichiers. Chaque
fichier passe ensuite par :class:`~mtlm.app.deletion.DeletionService` (inchangé depuis
l'analyse, copie identique conservée vérifiée octet par octet, registre, « Remettre en
place »). Le dossier, vidé, est retiré ; rien n'est jamais effacé définitivement.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from mtlm.app.deletion import DeletionService
from mtlm.app.duplicates import looks_like_copy
from mtlm.audit.journal import ACTOR_USER, AuditJournal
from mtlm.core.clock import Clock
from mtlm.core.control import TaskControl
from mtlm.core.i18n import tr
from mtlm.transfer.move import remove_empty_folder
from mtlm.transfer.trash import TrashBackend, TrashError

#: Fichiers créés par le système, ignorés dans la comparaison des dossiers.
JUNK_NAMES = frozenset({".ds_store", "thumbs.db", "desktop.ini", "icon\r", ".localized"})


def is_junk(name: str) -> bool:
    lowered = name.lower()
    return lowered in JUNK_NAMES or lowered.startswith("._")


def _parent(rel_dir: str) -> str:
    return rel_dir.rpartition("/")[0]


@dataclass(frozen=True)
class FolderCopy:
    root_id: int
    rel_dir: str  # chemin du dossier dans sa source, séparé par « / »
    path: str  # chemin complet, pour l'affichage
    files: int
    size: int

    @property
    def name(self) -> str:
        return self.rel_dir.rpartition("/")[2]


@dataclass
class FolderGroup:
    key: str  # empreinte du contenu (identique pour tous les dossiers du groupe)
    copies: list[FolderCopy]  # le dossier gardé en premier

    @property
    def kept(self) -> FolderCopy:
        return self.copies[0]

    @property
    def extra(self) -> list[FolderCopy]:
        return self.copies[1:]

    @property
    def files(self) -> int:
        return self.kept.files

    @property
    def size(self) -> int:
        return self.kept.size

    @property
    def wasted(self) -> int:
        return self.size * (len(self.copies) - 1)

    def keep(self, root_id: int, rel_dir: str) -> None:
        """Le dossier choisi devient celui qui est gardé."""
        for index, copy in enumerate(self.copies):
            if (copy.root_id, copy.rel_dir) == (root_id, rel_dir):
                self.copies.insert(0, self.copies.pop(index))
                return
        raise ValueError(rel_dir)


@dataclass
class FolderTrashResult:
    folders: int = 0
    files: int = 0
    trashed_bytes: int = 0
    refused: list[tuple[str, str]] = field(default_factory=list)  # (dossier, raison)


def _rank(copy: FolderCopy) -> tuple[int, int, int, int, str]:
    return (
        1 if looks_like_copy(copy.rel_dir) else 0,
        copy.rel_dir.count("/"),
        len(copy.rel_dir),
        copy.root_id,
        copy.rel_dir,
    )


class FolderDuplicateService:
    def __init__(
        self,
        conn: sqlite3.Connection,
        clock: Clock,
        journal: AuditJournal,
        backend: TrashBackend | None = None,
    ) -> None:
        self._conn = conn
        self._clock = clock
        self._journal = journal
        self._backend = backend

    # ---- recherche -----------------------------------------------------------------------
    def find(self, *, min_files: int = 2, control: TaskControl | None = None) -> list[FolderGroup]:
        roots = {
            int(r[0]): str(r[1])
            for r in self._conn.execute("SELECT id, path FROM source_root WHERE status = 'ok'")
        }
        files: dict[tuple[int, str], list[tuple[str, int]]] = defaultdict(list)
        sizes: Counter[tuple[int, str]] = Counter()
        counts: Counter[tuple[int, str]] = Counter()
        bad: set[tuple[int, str]] = set()
        dirs: set[tuple[int, str]] = set()
        rows = self._conn.execute(
            "SELECT f.root_id, f.rel_path, f.content_id, f.size, f.hash_state = 'validated'"
            " AND f.file_type = 'file' AND f.is_symlink = 0 FROM file_record f"
            " JOIN source_root s ON s.id = f.root_id"
            " WHERE f.presence = 'present' AND s.status = 'ok'"
        )
        for number, (root_id, rel_path, content_id, size, usable) in enumerate(rows):
            if control is not None and number % 20000 == 0:
                control.checkpoint()
            folder, _, name = str(rel_path).rpartition("/")
            key = (int(root_id), folder)
            if key not in dirs:
                current = folder
                while True:
                    dirs.add((key[0], current))
                    if not current:
                        break
                    current = _parent(current)
                    if (key[0], current) in dirs:
                        break
            if is_junk(name):
                continue
            if not usable:
                bad.add(key)
                continue
            files[key].append((name, int(content_id)))
            sizes[key] += int(size or 0)
            counts[key] += 1
        children: dict[tuple[int, str], list[tuple[int, str]]] = defaultdict(list)
        for root_id, rel_dir in dirs:
            if rel_dir:
                children[(root_id, _parent(rel_dir))].append((root_id, rel_dir))
        digest: dict[tuple[int, str], str | None] = {}
        for key in sorted(dirs, key=lambda k: -k[1].count("/") - (1 if k[1] else 0)):
            subs = children.get(key, [])
            if key in bad or any(digest.get(s) is None for s in subs):
                digest[key] = None
                continue
            items = sorted(("f", name, str(content)) for name, content in files.get(key, []))
            items += sorted(("d", s[1].rpartition("/")[2], digest[s] or "") for s in subs)
            digest[key] = hashlib.sha256(repr(items).encode("utf-8", "replace")).hexdigest()
            for s in subs:
                sizes[key] += sizes[s]
                counts[key] += counts[s]
        by_digest: dict[str, list[tuple[int, str]]] = defaultdict(list)
        for key, value in digest.items():
            if value is not None and key[1] and counts[key] >= min_files:
                by_digest[value].append(key)
        duplicated = {d for d, members in by_digest.items() if len(members) > 1}
        groups: list[FolderGroup] = []
        for value in duplicated:
            members = by_digest[value]
            if all(
                _parent(rel) and digest.get((root, _parent(rel))) in duplicated
                for root, rel in members
            ):
                continue  # déjà compris dans des dossiers parents en double
            copies = sorted(
                (
                    FolderCopy(
                        root,
                        rel,
                        os.path.join(roots[root], *rel.split("/")),
                        counts[(root, rel)],
                        sizes[(root, rel)],
                    )
                    for root, rel in members
                ),
                key=_rank,
            )
            groups.append(FolderGroup(value[:16], copies))
        groups.sort(key=lambda g: (-g.wasted, g.kept.rel_dir))
        return groups

    # ---- Corbeille -------------------------------------------------------------------------
    def _indexed(self, copy: FolderCopy) -> list[tuple[int, str, int]]:
        prefix = copy.rel_dir + "/"
        return [
            (int(r[0]), str(r[1])[len(prefix) :], int(r[2] or 0))
            for r in self._conn.execute(
                "SELECT id, rel_path, size FROM file_record WHERE root_id = ?"
                " AND presence = 'present' AND substr(rel_path, 1, ?) = ?",
                (copy.root_id, len(prefix), prefix),
            )
        ]

    def _needed_outside(self, copy: FolderCopy, ids: list[int]) -> list[str]:
        """Outils **hors du dossier** qui ont besoin d'un de ses fichiers."""
        prefix = copy.rel_dir + "/"
        users: set[str] = set()
        for start in range(0, len(ids), 500):
            chunk = ids[start : start + 500]
            marks = ",".join("?" * len(chunk))
            for (user,) in self._conn.execute(
                "SELECT u.rel_path FROM tool_dependency d JOIN file_record u"
                " ON u.id = d.user_file_id WHERE u.presence = 'present'"
                f" AND d.used_file_id IN ({marks})"
                " AND NOT (u.root_id = ? AND substr(u.rel_path, 1, ?) = ?)"
                " UNION SELECT t.rel_path FROM companion_link l JOIN file_record t"
                " ON t.id = l.tool_file_id WHERE t.presence = 'present'"
                " AND l.confidence = 'certain' AND l.kind IN ('dll', 'include')"
                f" AND l.companion_file_id IN ({marks})"
                " AND NOT (t.root_id = ? AND substr(t.rel_path, 1, ?) = ?)",
                (
                    *chunk,
                    copy.root_id,
                    len(prefix),
                    prefix,
                    *chunk,
                    copy.root_id,
                    len(prefix),
                    prefix,
                ),
            ):
                users.add(str(user))
        return sorted(users)

    def trash_copies(
        self,
        copies: list[FolderCopy],
        *,
        control: TaskControl | None = None,
        report: Callable[[str], None] | None = None,
    ) -> FolderTrashResult:
        """Met à la Corbeille les dossiers donnés (jamais le dossier gardé : l'appelant ne
        donne que les dossiers en trop)."""
        deletion = DeletionService(self._conn, self._clock, self._journal, self._backend)
        result = FolderTrashResult()
        for number, copy in enumerate(copies, 1):
            if control is not None:
                control.checkpoint()
            if report is not None:
                report(
                    tr(
                        "Dossier {n} / {total} : {name}",
                        n=number,
                        total=len(copies),
                        name=copy.path,
                    )
                )
            problem = self._trash_one(copy, deletion, result)
            if problem:
                result.refused.append((copy.path, problem))
        return result

    def _trash_one(
        self, copy: FolderCopy, deletion: DeletionService, result: FolderTrashResult
    ) -> str | None:
        top = os.fsencode(copy.path)
        if not os.path.isdir(top):
            return tr("dossier introuvable")
        indexed = self._indexed(copy)
        known = {rel for _i, rel, _s in indexed}
        on_disk: list[str] = []
        for current, _dirs, names in os.walk(top):
            relative = os.path.relpath(current, top)
            for name in names:
                text = os.fsdecode(name)
                path = text if relative == b"." else f"{os.fsdecode(relative)}/{text}"
                on_disk.append(path.replace(os.sep, "/"))
        unknown = [p for p in on_disk if p not in known and not is_junk(p.rpartition("/")[2])]
        if unknown:
            return tr(
                "{v} fichier(s) inconnu(s) de l'analyse (ex. {name}) : relancez l'analyse",
                v=len(unknown),
                name=unknown[0],
            )
        real = [(i, rel, s) for i, rel, s in indexed if not is_junk(rel.rpartition("/")[2])]
        gone = {rel for _i, rel, _s in real} - set(on_disk)
        if gone or len(real) != copy.files or sum(s for _i, _r, s in real) != copy.size:
            return tr("le dossier a changé depuis la recherche : relancez-la")
        needed = self._needed_outside(copy, [i for i, _r, _s in real])
        if needed:
            return tr(
                "des outils hors de ce dossier ont besoin de ses fichiers : {v}",
                v=", ".join(needed[:3]),
            )
        done = deletion.trash([i for i, _r, _s in real], "doublons")
        result.files += done.trashed
        result.trashed_bytes += done.trashed_bytes
        if done.refused:
            return tr(
                "{v} fichier(s) laissé(s) en place ({why}) ; le dossier est gardé",
                v=len(done.refused),
                why=done.refused[0][1],
            )
        junk = [i for i, rel, _s in indexed if is_junk(rel.rpartition("/")[2])]
        if junk:
            deletion.trash(junk, "doublons", allow_unique=True)
        for current, _dirs, names in os.walk(top, topdown=False):
            for name in names:
                if is_junk(os.fsdecode(name)) and self._backend is not None:
                    with contextlib.suppress(TrashError, OSError):
                        self._backend(os.path.join(current, name))
            remove_empty_folder(current)
        self._journal.append(
            ACTOR_USER,
            "trash.folder",
            copy.path,
            details={"fichiers": done.trashed, "octets": done.trashed_bytes},
        )
        if os.path.isdir(top):
            return tr("fichiers à la Corbeille, mais le dossier n'a pas pu être retiré")
        result.folders += 1
        return None
