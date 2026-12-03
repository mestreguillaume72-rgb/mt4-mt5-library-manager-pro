"""Ranger un SET avec son robot en le **déplaçant** (2.2, demande du propriétaire).

Deux façons, au choix de l'utilisateur :

* ``robot_folder`` — le SET va dans le dossier où se trouve déjà le robot ;
* ``new_folder`` — un nouveau dossier au nom du robot est créé à côté de lui ; le robot (et
  son fichier compilé ou source du même nom, rangé avec lui) et les SET y sont déplacés.

Sûreté :

* **simulation d'abord** : chaque déplacement est listé (d'où → vers où) avant
  confirmation, avec les refus et leur motif ;
* jamais d'écrasement : un fichier du même nom à l'arrivée ⇒ ce fichier n'est pas déplacé ;
* un fichier modifié depuis l'analyse, absent ou en quarantaine n'est pas déplacé ;
* sur le même disque : simple renommage (le contenu n'est ni lu ni réécrit) ; vers un autre
  disque : copie vérifiée par empreinte, puis l'original va **à la Corbeille** (jamais
  supprimé définitivement) ;
* chaque déplacement est noté : **« Annuler le rangement »** remet chaque fichier à sa
  place, et retire le dossier créé s'il est resté vide ;
* l'index suit le fichier (même numéro) : associations, décisions et analyses sont gardées.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from mtlm.audit.journal import ACTOR_USER, AuditJournal
from mtlm.core.clock import Clock, iso_utc
from mtlm.core.errors import MtlmError
from mtlm.core.filenames import portable_name
from mtlm.core.i18n import tr
from mtlm.fs.reader import FileIdentity
from mtlm.store.database import transaction
from mtlm.transfer.copy import CopyError
from mtlm.transfer.move import MoveFileError, make_folder, move_file, remove_empty_folder
from mtlm.transfer.trash import TrashBackend, TrashError

MODES = ("robot_folder", "new_folder")


class MoveError(MtlmError):
    """Rangement refusé."""


@dataclass(frozen=True)
class MoveItem:
    file_id: int
    role: str  # « robot », « compagnon » (même nom, rangé avec le robot) ou « SET »
    from_root: int
    from_rel: str
    from_rel_bytes: bytes
    to_root: int
    to_rel: str
    to_rel_bytes: bytes
    source: bytes  # chemin complet actuel
    target: bytes  # chemin complet d'arrivée
    problem: str | None = None


@dataclass
class MovePlan:
    robot_file_id: int
    mode: str
    folder: str  # dossier d'arrivée (lisible)
    folder_path: bytes
    creates_folder: bool
    items: list[MoveItem] = field(default_factory=list)

    @property
    def movable(self) -> list[MoveItem]:
        return [i for i in self.items if i.problem is None]

    @property
    def refused(self) -> list[MoveItem]:
        return [i for i in self.items if i.problem is not None]


@dataclass
class MoveResult:
    batch_id: int | None
    moved: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)  # (fichier, motif)


@dataclass(frozen=True)
class _Record:
    file_id: int
    root_id: int
    root_path: str
    rel_path: str
    rel_path_bytes: bytes
    identity: FileIdentity
    content_id: int | None
    sha256: bytes | None
    presence: str
    in_quarantine: bool


def _join(root: str, rel: bytes) -> bytes:
    return os.path.normpath(os.path.join(os.fsencode(root), rel))


class MoveService:
    def __init__(
        self,
        conn: sqlite3.Connection,
        clock: Clock,
        journal: AuditJournal,
        trash: TrashBackend | None,
    ) -> None:
        self._conn = conn
        self._clock = clock
        self._journal = journal
        self._trash = trash

    # -- lecture de l'index ---------------------------------------------------------------------
    def _record(self, file_id: int) -> _Record:
        row = self._conn.execute(
            "SELECT f.id, f.root_id, s.path, f.rel_path, f.rel_path_bytes, f.size, f.mtime_ns,"
            " f.inode, f.device, f.content_id, c.sha256, f.presence, f.in_quarantine"
            " FROM file_record f JOIN source_root s ON s.id = f.root_id"
            " LEFT JOIN content c ON c.id = f.content_id WHERE f.id = ?",
            (file_id,),
        ).fetchone()
        if row is None:
            raise MoveError(tr("Fichier {v} inconnu", v=file_id))
        return _Record(
            int(row[0]),
            int(row[1]),
            str(row[2]),
            str(row[3]),
            bytes(row[4]),
            FileIdentity(int(row[5] or 0), int(row[6] or 0), int(row[7] or 0), int(row[8] or 0)),
            row[9],
            bytes(row[10]) if row[10] is not None else None,
            str(row[11]),
            bool(row[12]),
        )

    def accepted_robot(self, set_file_id: int) -> int | None:
        """Le robot relié à ce SET par l'utilisateur (association acceptée), s'il y en a un."""
        row = self._conn.execute(
            "SELECT robot_file_id FROM association WHERE set_file_id = ?"
            " AND user_decision = 'accepted' ORDER BY decided_at DESC, id DESC LIMIT 1",
            (set_file_id,),
        ).fetchone()
        return int(row[0]) if row else None

    def _companions(self, robot: _Record) -> list[_Record]:
        """Fichier source ou compilé du même nom, rangé dans le même dossier que le robot."""
        directory, _, name = robot.rel_path.rpartition("/")
        stem = name.rsplit(".", 1)[0]
        prefix = f"{directory}/" if directory else ""
        found = []
        for (file_id,) in self._conn.execute(
            "SELECT id FROM file_record WHERE root_id = ? AND presence = 'present'"
            " AND id <> ? AND lower(rel_path) IN (?, ?, ?, ?)",
            (
                robot.root_id,
                robot.file_id,
                *(f"{prefix}{stem}.{ext}".casefold() for ext in ("mq4", "ex4", "mq5", "ex5")),
            ),
        ):
            found.append(self._record(int(file_id)))
        return found

    # -- simulation -----------------------------------------------------------------------------
    def plan(self, set_file_ids: list[int], robot_file_id: int, mode: str) -> MovePlan:
        if mode not in MODES:
            raise MoveError(tr("Mode de rangement inconnu : {v}", v=mode))
        if not set_file_ids:
            raise MoveError(tr("Aucun SET choisi."))
        robot = self._record(robot_file_id)
        if robot.presence != "present":
            raise MoveError(tr("Le robot n'est plus à sa place : relancez l'analyse."))
        directory, _, robot_name = robot.rel_path.rpartition("/")
        stem = robot_name.rsplit(".", 1)[0]
        movers: list[tuple[str, _Record]] = []
        if mode == "new_folder" and PurePosixPath(directory).name.casefold() != (
            portable_name(stem).casefold()
        ):
            folder_rel = f"{directory}/{portable_name(stem)}" if directory else portable_name(stem)
            movers.append(("robot", robot))
            movers += [("compagnon", c) for c in self._companions(robot)]
            creates = True
        else:  # dossier du robot (ou le robot est déjà dans un dossier à son nom)
            folder_rel = directory
            creates = False
        movers += [("SET", self._record(s)) for s in dict.fromkeys(set_file_ids)]
        folder_bytes = os.fsencode(folder_rel)
        folder_path = _join(robot.root_path, folder_bytes)
        if creates and os.path.lexists(folder_path) and not os.path.isdir(folder_path):
            raise MoveError(
                tr("« {v} » existe déjà et n'est pas un dossier : rien n'est fait.", v=folder_rel)
            )
        plan = MovePlan(
            robot_file_id,
            mode,
            os.path.normpath(os.path.join(robot.root_path, folder_rel)),
            folder_path,
            creates and not os.path.isdir(folder_path),
        )
        targets: set[bytes] = set()
        for role, record in movers:
            # l'index note les chemins avec « / » sur tous les systèmes (Windows compris)
            name = record.rel_path_bytes.rpartition(b"/")[2]
            to_rel_bytes = folder_bytes + b"/" + name if folder_bytes else name
            to_rel = os.fsdecode(to_rel_bytes)
            target = _join(robot.root_path, to_rel_bytes)
            source = _join(record.root_path, record.rel_path_bytes)
            problem = self._problem(record, source, target, robot.root_id, to_rel_bytes, targets)
            targets.add(os.path.normcase(target))
            plan.items.append(
                MoveItem(
                    record.file_id,
                    role,
                    record.root_id,
                    record.rel_path,
                    record.rel_path_bytes,
                    robot.root_id,
                    to_rel,
                    to_rel_bytes,
                    source,
                    target,
                    problem,
                )
            )
        return plan

    def _problem(
        self,
        record: _Record,
        source: bytes,
        target: bytes,
        to_root: int,
        to_rel_bytes: bytes,
        targets: set[bytes],
    ) -> str | None:
        if record.presence != "present":
            return tr("absent du disque : relancez l'analyse")
        if record.in_quarantine:
            return tr("en quarantaine : restaurez-le d'abord")
        if (record.root_id, record.rel_path_bytes) == (to_root, to_rel_bytes):
            return tr("déjà à sa place")
        try:
            now = FileIdentity.of(os.lstat(source))
        except OSError:
            return tr("introuvable sur le disque : relancez l'analyse")
        if not now.same_file(record.identity):
            return tr("modifié depuis l'analyse : relancez l'analyse")
        if os.path.normcase(target) in targets or os.path.lexists(target):
            return tr("un fichier du même nom est déjà à l'arrivée : rien n'est écrasé")
        taken = self._conn.execute(
            "SELECT 1 FROM file_record WHERE root_id = ? AND rel_path_bytes = ?",
            (to_root, to_rel_bytes),
        ).fetchone()
        if taken:
            return tr("un fichier du même nom est connu à l'arrivée : relancez l'analyse")
        return None

    # -- exécution ------------------------------------------------------------------------------
    def execute(self, plan: MovePlan) -> MoveResult:
        movable = plan.movable
        if not movable:
            raise MoveError(tr("Aucun fichier à déplacer."))
        now = iso_utc(self._clock.now())
        created = make_folder(plan.folder_path)
        with transaction(self._conn):
            batch_id = int(
                self._conn.execute(
                    "INSERT INTO move_batch(created_at, robot_file_id, mode, folder, created_dir)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (
                        now,
                        plan.robot_file_id,
                        plan.mode,
                        plan.folder,
                        plan.folder_path if created else None,
                    ),
                ).lastrowid
                or 0
            )
        result = MoveResult(batch_id)
        for item in movable:
            record = self._record(item.file_id)
            try:
                method, trashed = self._move_file(record, item.source, item.target)
            except (OSError, CopyError, TrashError, MoveError) as exc:
                result.failed.append((item.from_rel, str(exc)))
                continue
            with transaction(self._conn):
                self._point_index(item.file_id, item.to_root, item.to_rel, item.to_rel_bytes)
                self._conn.execute(
                    "INSERT INTO move_entry(batch_id, file_id, from_root, from_rel,"
                    " from_rel_bytes, to_root, to_rel, to_rel_bytes, method, trashed_path,"
                    " state, moved_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'moved', ?)",
                    (
                        batch_id,
                        item.file_id,
                        item.from_root,
                        item.from_rel,
                        item.from_rel_bytes,
                        item.to_root,
                        item.to_rel,
                        item.to_rel_bytes,
                        method,
                        trashed,
                        now,
                    ),
                )
            result.moved += 1
        self._journal.append(
            ACTOR_USER,
            "sets.move",
            plan.folder,
            details={
                "lot": batch_id,
                "robot": plan.robot_file_id,
                "mode": plan.mode,
                "deplaces": result.moved,
                "echecs": len(result.failed),
            },
        )
        return result

    def _move_file(self, record: _Record, source: bytes, target: bytes) -> tuple[str, bytes | None]:
        """Déplace un fichier sans jamais écraser (vérifie d'abord qu'il n'a pas changé)."""
        if not FileIdentity.of(os.lstat(source)).same_file(record.identity):
            raise MoveError(tr("modifié depuis l'analyse : relancez l'analyse"))
        try:
            return move_file(source, target, sha256=record.sha256, trash=self._trash)
        except MoveFileError as exc:
            raise MoveError(tr(str(exc))) from exc

    def _point_index(self, file_id: int, root_id: int, rel: str, rel_bytes: bytes) -> None:
        """L'index suit le fichier : même numéro, nouvel emplacement."""
        root = self._conn.execute(
            "SELECT path FROM source_root WHERE id = ?", (root_id,)
        ).fetchone()[0]
        seen = FileIdentity.of(os.lstat(_join(str(root), rel_bytes)))
        self._conn.execute(
            "UPDATE file_record SET root_id = ?, rel_path = ?, rel_path_bytes = ?,"
            " name = ?, size = ?, mtime_ns = ?, inode = ?, device = ? WHERE id = ?",
            (
                root_id,
                rel,
                rel_bytes,
                rel.rpartition("/")[2],
                seen.size,
                seen.mtime_ns,
                seen.inode,
                seen.device,
                file_id,
            ),
        )
        self._conn.execute("UPDATE search_fts SET rel_path = ? WHERE rowid = ?", (rel, file_id))

    # -- annulation -----------------------------------------------------------------------------
    def batches(self, limit: int = 50) -> list[tuple[int, str, str, int, str | None]]:
        """(lot, date, dossier, fichiers déplacés, annulé le)."""
        return [
            (int(r[0]), str(r[1]), str(r[2]), int(r[3]), r[4])
            for r in self._conn.execute(
                "SELECT b.id, b.created_at, b.folder,"
                " (SELECT count(*) FROM move_entry e WHERE e.batch_id = b.id), b.undone_at"
                " FROM move_batch b ORDER BY b.id DESC LIMIT ?",
                (limit,),
            )
        ]

    def last_batch(self, kind: str = "sets") -> int | None:
        """Dernier lot encore annulable : rangement de SET (« sets ») ou rassemblement fait
        depuis Explorer (« gather »)."""
        row = self._conn.execute(
            "SELECT id FROM move_batch WHERE undone_at IS NULL AND kind = ?"
            " AND EXISTS (SELECT 1 FROM move_entry e WHERE e.batch_id = move_batch.id"
            " AND e.state = 'moved') ORDER BY id DESC LIMIT 1",
            (kind,),
        ).fetchone()
        return int(row[0]) if row else None

    def undo(self, batch_id: int) -> MoveResult:
        """Remet chaque fichier du lot à sa place d'origine (sans jamais écraser)."""
        batch = self._conn.execute(
            "SELECT created_dir, undone_at FROM move_batch WHERE id = ?", (batch_id,)
        ).fetchone()
        if batch is None:
            raise MoveError(tr("Rangement {v} inconnu", v=batch_id))
        result = MoveResult(batch_id)
        entries = self._conn.execute(
            "SELECT id, file_id, from_root, from_rel, from_rel_bytes FROM move_entry"
            " WHERE batch_id = ? AND state = 'moved' ORDER BY id DESC",
            (batch_id,),
        ).fetchall()
        for entry_id, file_id, from_root, from_rel, from_rel_bytes in entries:
            record = self._record(int(file_id))
            root = self._conn.execute(
                "SELECT path FROM source_root WHERE id = ?", (from_root,)
            ).fetchone()[0]
            original = _join(str(root), bytes(from_rel_bytes))
            current = _join(record.root_path, record.rel_path_bytes)
            try:
                self._move_file(record, current, original)
            except (OSError, CopyError, TrashError, MoveError) as exc:
                result.failed.append((str(from_rel), str(exc)))
                continue
            with transaction(self._conn):
                self._point_index(
                    int(file_id), int(from_root), str(from_rel), bytes(from_rel_bytes)
                )
                self._conn.execute(
                    "UPDATE move_entry SET state = 'undone' WHERE id = ?", (entry_id,)
                )
            result.moved += 1
        created = batch[0]
        if created is not None and not result.failed:
            # seulement les dossiers restés vides (sous-dossiers d'abord)
            for current, _dirs, _names in os.walk(bytes(created), topdown=False):
                remove_empty_folder(current)
        if not result.failed:
            with transaction(self._conn):
                self._conn.execute(
                    "UPDATE move_batch SET undone_at = ? WHERE id = ?",
                    (iso_utc(self._clock.now()), batch_id),
                )
        self._journal.append(
            ACTOR_USER,
            "sets.move_undo",
            f"lot={batch_id}",
            details={"remis": result.moved, "echecs": len(result.failed)},
        )
        return result
