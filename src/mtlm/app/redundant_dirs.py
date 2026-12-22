"""Dossiers en trop (2.7.0) : dossiers dont **chaque fichier** existe déjà, identique octet pour
octet, **ailleurs** (hors de ce dossier).

Différent des « dossiers en double » (deux dossiers exactement pareils) : ici, le contenu d'un
dossier peut être éparpillé ailleurs, ou n'être qu'une partie d'un autre dossier plus
complet. Mettre un tel dossier à la Corbeille ne fait perdre **aucun** fichier.

* Un dossier qui contient un seul fichier sans copie ailleurs, un fichier pas encore lu en
  entier (empreinte non validée), un lien ou un fichier spécial n'est **jamais** proposé (ni
  ses dossiers parents). Les fichiers système (``.DS_Store``…) ne comptent pas.
* Seuls les dossiers « les plus hauts » sont listés.
* Deux dossiers copies l'un de l'autre ne sont **jamais** proposés tous les deux : une fois un
  dossier proposé, ses fichiers ne comptent plus comme « copie ailleurs » pour les suivants.
  On propose d'abord ceux qui ressemblent à une copie (« copie », « backup », « old »…), puis
  les plus profonds.

La mise à la Corbeille passe par :meth:`FolderDuplicateService.trash_copies` : dossier relu
juste avant, chaque fichier vérifié (inchangé, copie identique conservée vérifiée octet par
octet), outils extérieurs qui en ont besoin protégés, « Remettre en place » possible.
"""

from __future__ import annotations

import os
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass

from mtlm.app.folder_dups import FolderCopy, _rank, is_junk
from mtlm.app.prefix import bounds, under
from mtlm.core.control import TaskControl


@dataclass(frozen=True)
class RedundantFolder:
    copy: FolderCopy
    kept_example: str  # un fichier identique conservé ailleurs (pour vérifier soi-même)

    @property
    def path(self) -> str:
        return self.copy.path


def _parent(rel_dir: str) -> str:
    return rel_dir.rpartition("/")[0]


class RedundantFolderService:
    """``same_name`` (2.7.6, par défaut) : un fichier ne compte comme « déjà ailleurs » que si
    la copie conservée porte **exactement le même nom** (et le même contenu). « GoldFX fix »
    identique octet pour octet à « GoldFX » ne rend donc pas son dossier « en trop »."""

    def __init__(self, conn: sqlite3.Connection, *, same_name: bool = True) -> None:
        self._conn = conn
        self._same_name = same_name
        self._idents: dict[tuple[int, str], int] = {}
        self._contents: dict[int, tuple[int, str]] = {}

    def _ident(self, content_id: int, name: str) -> int:
        """Identité d'un fichier : son contenu, et aussi son nom si ``same_name``."""
        if not self._same_name:
            self._contents.setdefault(content_id, (content_id, name))
            return content_id
        key = (content_id, name)
        found = self._idents.get(key)
        if found is None:
            found = self._idents[key] = len(self._idents) + 1
            self._contents[found] = key
        return found

    def find(self, *, control: TaskControl | None = None) -> list[RedundantFolder]:
        roots = {
            int(r[0]): str(r[1])
            for r in self._conn.execute("SELECT id, path FROM source_root WHERE status = 'ok'")
        }
        total: Counter[int] = Counter()
        rows = []
        for number, row in enumerate(
            self._conn.execute(
                "SELECT f.root_id, f.rel_path, f.content_id, f.size, f.hash_state = 'validated'"
                " AND f.file_type = 'file' AND f.is_symlink = 0 FROM file_record f"
                " JOIN source_root s ON s.id = f.root_id"
                " WHERE f.presence = 'present' AND s.status = 'ok'"
            )
        ):
            if control is not None and number % 20000 == 0:
                control.checkpoint()
            root_id, rel_path, content_id, size, usable = row
            folder, _, name = str(rel_path).rpartition("/")
            if is_junk(name):
                continue
            ident = self._ident(int(content_id), name) if usable else 0
            rows.append((int(root_id), folder, ident, int(size or 0), bool(usable)))
            if usable:
                total[ident] += 1
        direct: dict[tuple[int, str], Counter[int]] = defaultdict(Counter)
        sizes: Counter[tuple[int, str]] = Counter()
        bad: set[tuple[int, str]] = set()
        dirs: set[tuple[int, str]] = set()
        for root_id, folder, content_id, size, usable in rows:
            key = (root_id, folder)
            current = folder
            while (root_id, current) not in dirs:
                dirs.add((root_id, current))
                if not current:
                    break
                current = _parent(current)
            if not usable or total[int(content_id)] < 2:
                bad.add(key)  # fichier sans copie ailleurs (ou pas encore lu) : on le garde
                continue
            direct[key][int(content_id)] += 1
            sizes[key] += size
        del rows
        children: dict[tuple[int, str], list[tuple[int, str]]] = defaultdict(list)
        for root_id, rel_dir in dirs:
            if rel_dir:
                children[(root_id, _parent(rel_dir))].append((root_id, rel_dir))
        content: dict[tuple[int, str], Counter[int]] = {}
        redundant: set[tuple[int, str]] = set()
        for key in sorted(dirs, key=lambda k: -(k[1].count("/") + (1 if k[1] else 0))):
            subs = children.get(key, [])
            if key in bad or any(s not in content for s in subs):
                for s in subs:
                    content.pop(s, None)
                continue
            merged = direct.pop(key, Counter())
            for s in subs:
                child = content.pop(s)
                if len(child) > len(merged):
                    merged, child = child, merged
                merged.update(child)
                sizes[key] += sizes[s]
            content[key] = merged
            if key[1] and merged and all(n < total[c] for c, n in merged.items()):
                redundant.add(key)
            if control is not None and len(content) % 5000 == 0:
                control.checkpoint()
        # Seulement les plus hauts, puis choix sans jamais proposer toutes les copies.
        tops = [k for k in redundant if not self._inside_any(k, redundant)]
        content = {k: self._content(*k) for k in tops}  # relu pour chaque dossier retenu
        copies = [
            FolderCopy(
                root,
                rel,
                os.path.join(roots[root], *rel.split("/")),  # noqa: PTH118
                sum(content[(root, rel)].values()),
                sizes[(root, rel)],
            )
            for root, rel in tops
        ]
        copies.sort(key=_rank, reverse=True)  # d'abord ceux qu'on garderait en dernier
        remaining = Counter(total)
        chosen: list[RedundantFolder] = []
        for copy in copies:
            inside = content[(copy.root_id, copy.rel_dir)]
            if all(n < remaining[c] for c, n in inside.items()):
                for c, n in inside.items():
                    remaining[c] -= n
                chosen.append(RedundantFolder(copy, self._example(copy, next(iter(inside)))))
        chosen.sort(key=lambda r: (-r.copy.size, r.copy.path.casefold()))
        return chosen

    @staticmethod
    def _inside_any(key: tuple[int, str], keys: set[tuple[int, str]]) -> bool:
        root_id, current = key
        while current:
            current = _parent(current)
            if current and (root_id, current) in keys:
                return True
        return False

    def _content(self, root_id: int, rel_dir: str) -> Counter[int]:
        found: Counter[int] = Counter()
        for rel_path, content_id in self._conn.execute(
            "SELECT rel_path, content_id FROM file_record WHERE root_id = ?"
            f" AND {under()} AND presence = 'present'",
            (root_id, *bounds(rel_dir + "/")),
        ):
            name = str(rel_path).rpartition("/")[2]
            if not is_junk(name):
                found[self._ident(int(content_id), name)] += 1
        return found

    def _example(self, copy: FolderCopy, ident: int) -> str:
        content_id, name = self._contents.get(ident, (ident, ""))
        row = self._conn.execute(
            "SELECT s.path, f.rel_path FROM file_record f JOIN source_root s ON s.id = f.root_id"
            " WHERE f.content_id = ? AND f.presence = 'present' AND s.status = 'ok'"
            " AND (? = '' OR f.name = ?)"
            f" AND NOT (f.root_id = ? AND {under('f.rel_path')}) LIMIT 1",
            (
                content_id,
                name if self._same_name else "",
                name,
                copy.root_id,
                *bounds(copy.rel_dir + "/"),
            ),
        ).fetchone()
        return os.path.join(str(row[0]), *str(row[1]).split("/")) if row else ""  # noqa: PTH118
