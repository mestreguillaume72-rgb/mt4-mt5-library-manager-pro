"""Dossiers vides (2.7.0) : dossiers où il n'y a **rien** (ou seulement des fichiers créés
par le système : ``.DS_Store``, ``Thumbs.db``, ``._*``…), sous-dossiers vides compris.

* La recherche lit seulement le disque (liste des dossiers, jamais le contenu des fichiers).
* Seuls les dossiers vides « les plus hauts » sont listés : si ``A`` ne contient que des
  sous-dossiers vides, ``A`` est listé une fois, pas chacun de ses sous-dossiers.
* Le dossier d'une source lui-même n'est jamais proposé.
* Un dossier illisible, un lien ou un fichier spécial rend le dossier « non vide » : dans le
  doute, il n'est pas proposé.

Mise à la Corbeille : le dossier est relu juste avant ; s'il n'est plus vide, il est laissé en
place. Il part ensuite **à la Corbeille** (jamais effacé définitivement : « Remettre » dans le
Finder) et chaque mise à la Corbeille est inscrite au journal.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field

from mtlm.app.folder_dups import is_junk
from mtlm.app.prefix import bounds, under
from mtlm.audit.journal import ACTOR_USER, AuditJournal
from mtlm.core.clock import Clock
from mtlm.core.control import TaskControl
from mtlm.core.i18n import tr
from mtlm.store.database import file_action_writes, transaction
from mtlm.transfer.trash import TrashBackend, TrashError


@dataclass(frozen=True)
class EmptyFolder:
    root_id: int
    rel_dir: str  # chemin dans la source, séparé par « / »
    path: str  # chemin complet
    subfolders: int  # sous-dossiers vides qu'il contient


@dataclass
class EmptyTrashResult:
    folders: int = 0
    refused: list[tuple[str, str]] = field(default_factory=list)


def _is_empty(path: bytes) -> tuple[bool, int]:
    """(vide ?, nombre de sous-dossiers) — relu sur le disque, sans suivre les liens."""
    subfolders = 0
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                if entry.is_symlink():
                    return False, subfolders
                if entry.is_dir(follow_symlinks=False):
                    empty, inner = _is_empty(entry.path)
                    if not empty:
                        return False, subfolders
                    subfolders += 1 + inner
                elif not (
                    entry.is_file(follow_symlinks=False) and is_junk(os.fsdecode(entry.name))
                ):
                    return False, subfolders
    except OSError:
        return False, subfolders
    return True, subfolders


class EmptyFolderService:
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

    def find(self, *, control: TaskControl | None = None) -> list[EmptyFolder]:
        found: list[EmptyFolder] = []
        for root_id, root in self._conn.execute(
            "SELECT id, path FROM source_root WHERE status = 'ok' ORDER BY id"
        ).fetchall():
            top = os.fsencode(str(root))
            if not os.path.isdir(top):  # noqa: PTH112 — chemins en octets
                continue
            self._walk(int(root_id), top, top, found, control)
        found.sort(key=lambda f: f.path.casefold())
        return found

    def _walk(
        self,
        root_id: int,
        top: bytes,
        folder: bytes,
        found: list[EmptyFolder],
        control: TaskControl | None,
    ) -> bool:
        """Parcourt ``folder`` ; retourne vrai s'il est vide (pour son parent)."""
        if control is not None:
            control.checkpoint()
        empty = True
        empty_children: list[tuple[bytes, int]] = []
        try:
            with os.scandir(folder) as entries:
                listing = list(entries)
        except OSError:
            return False
        for entry in listing:
            try:
                if entry.is_symlink():
                    empty = False
                elif entry.is_dir(follow_symlinks=False):
                    if self._walk(root_id, top, entry.path, found, None):
                        empty_children.append((entry.path, 0))
                    else:
                        empty = False
                elif not (
                    entry.is_file(follow_symlinks=False) and is_junk(os.fsdecode(entry.name))
                ):
                    empty = False
            except OSError:
                empty = False
        if empty and folder != top:
            return True  # le parent le listera (ou un dossier encore plus haut)
        for child, _n in empty_children:  # ce dossier n'est pas vide : ses enfants vides
            _ok, inner = _is_empty(child)
            rel = os.fsdecode(os.path.relpath(child, top)).replace(os.sep, "/")
            found.append(EmptyFolder(root_id, rel, os.fsdecode(child), inner))
        return False

    def trash(
        self,
        folders: list[EmptyFolder],
        *,
        control: TaskControl | None = None,
        report: Callable[[str], None] | None = None,
    ) -> EmptyTrashResult:
        with file_action_writes(self._conn):
            return self._trash_now(folders, control=control, report=report)

    def _trash_now(
        self,
        folders: list[EmptyFolder],
        *,
        control: TaskControl | None = None,
        report: Callable[[str], None] | None = None,
    ) -> EmptyTrashResult:
        result = EmptyTrashResult()
        if self._backend is None:
            raise TrashError(tr("La mise à la Corbeille n'est disponible que sur Mac et Windows."))
        for number, folder in enumerate(folders, 1):
            if control is not None:
                control.checkpoint()
            if report is not None:
                report(tr("Dossier {n} / {total}", n=number, total=len(folders)))
            path = os.fsencode(folder.path)
            if not folder.rel_dir:
                result.refused.append((folder.path, tr("dossier d'une source : jamais retiré")))
                continue
            if not os.path.isdir(path) or os.path.islink(path):  # noqa: PTH112, PTH114
                result.refused.append((folder.path, tr("dossier introuvable")))
                continue
            empty, _inner = _is_empty(path)
            if not empty:
                result.refused.append(
                    (folder.path, tr("le dossier n'est plus vide : il est laissé en place"))
                )
                continue
            try:
                location = self._backend(path)
            except (TrashError, OSError) as exc:
                result.refused.append((folder.path, tr("Corbeille : {exc}", exc=exc)))
                continue
            prefix = folder.rel_dir + "/"
            with transaction(self._conn):  # fichiers système (.DS_Store…) partis avec lui
                self._conn.execute(
                    "UPDATE file_record SET presence = 'missing' WHERE root_id = ?"
                    f" AND {under()} AND presence = 'present'",
                    (folder.root_id, *bounds(prefix)),
                )
            result.folders += 1
            self._journal.append(
                ACTOR_USER,
                "trash.empty_folder",
                folder.path,
                details={"corbeille": os.fsdecode(location), "sous_dossiers": folder.subfolders},
            )
        return result
