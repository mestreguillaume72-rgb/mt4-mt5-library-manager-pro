"""« Rassembler dans un nouveau dossier » depuis Explorer (2.5.0, demande du propriétaire).

Pour chaque fichier trouvé, l'utilisateur décide **jusqu'où remonter** : le fichier seul,
son dossier (« Gold Scalper »), le dossier au-dessus (« Robot nouveau »)… jusqu'au premier
dossier de la bibliothèque. Tout ce qui est choisi va dans un nouveau dossier, en gardant
l'organisation intérieure des dossiers pris en entier.

Deux façons, au choix :

* **Déplacer** (rien n'est dupliqué) : le nouveau dossier doit être dans une de vos
  bibliothèques, pour que l'index suive chaque fichier (même numéro : analyses, liens et
  décisions sont gardés). Même garanties que le rangement des SET : simulation d'abord,
  jamais d'écrasement, fichier modifié depuis l'analyse refusé, renommage sur le même disque
  ou copie vérifiée puis original à la Corbeille, **annulable** ;
* **Copier** : les originaux ne bougent pas ; chaque copie est vérifiée par son empreinte.

Les dossiers d'origine restés vides après un déplacement sont retirés (seulement s'ils sont
vides ; un fichier inconnu de l'analyse y reste et le dossier avec lui).
"""

from __future__ import annotations

import contextlib
import os
import sqlite3
from dataclasses import dataclass, field

from mtlm.app.folder_dups import is_junk
from mtlm.app.moves import MoveError, MoveService, _join, _Record
from mtlm.audit.journal import ACTOR_USER, AuditJournal
from mtlm.core.clock import Clock, iso_utc
from mtlm.core.control import TaskControl
from mtlm.core.filenames import portable_name
from mtlm.core.i18n import tr
from mtlm.fs.reader import FileIdentity
from mtlm.store.database import transaction
from mtlm.transfer.copy import CopyError, copy_verified
from mtlm.transfer.move import make_folder, remove_empty_folder
from mtlm.transfer.trash import TrashBackend, TrashError

MODES = ("move", "copy")


@dataclass(frozen=True)
class Level:
    """Ce qu'on peut prendre pour un fichier : lui seul, ou un de ses dossiers parents."""

    root_id: int
    rel: str  # chemin dans la bibliothèque (« / »)
    is_folder: bool
    files: int
    size: int

    @property
    def name(self) -> str:
        return self.rel.rpartition("/")[2]


@dataclass(frozen=True)
class GatherItem:
    file_id: int
    from_root: int
    from_rel: str
    from_rel_bytes: bytes
    source: bytes
    target: bytes
    to_root: int | None
    to_rel: str
    to_rel_bytes: bytes
    problem: str | None = None


@dataclass
class GatherPlan:
    mode: str
    folder: str  # dossier d'arrivée (lisible)
    folder_path: bytes
    to_root: int | None
    folder_rel: str  # dans la bibliothèque d'arrivée (déplacement)
    units: list[Level] = field(default_factory=list)
    items: list[GatherItem] = field(default_factory=list)

    @property
    def movable(self) -> list[GatherItem]:
        return [i for i in self.items if i.problem is None]

    @property
    def refused(self) -> list[GatherItem]:
        return [i for i in self.items if i.problem is not None]


@dataclass
class GatherResult:
    batch_id: int | None
    done: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)


def _inside(rel: str, folder: str) -> bool:
    return rel == folder or rel.startswith(folder + "/")


class GatherService:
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
        self._moves = MoveService(conn, clock, journal, trash)

    # -- choix du niveau -------------------------------------------------------------------
    def _count(self, root_id: int, folder: str) -> tuple[int, int]:
        prefix = folder + "/"
        row = self._conn.execute(
            "SELECT count(*), coalesce(sum(size), 0) FROM file_record WHERE root_id = ?"
            " AND presence = 'present' AND substr(rel_path, 1, ?) = ?",
            (root_id, len(prefix), prefix),
        ).fetchone()
        return int(row[0]), int(row[1])

    def levels(self, file_id: int) -> list[Level]:
        """Le fichier seul, puis chaque dossier au-dessus, jusqu'au premier dossier de la
        bibliothèque (jamais la bibliothèque entière)."""
        row = self._conn.execute(
            "SELECT root_id, rel_path, size FROM file_record WHERE id = ?", (file_id,)
        ).fetchone()
        if row is None:
            raise MoveError(tr("Fichier {v} inconnu", v=file_id))
        root_id, rel, size = int(row[0]), str(row[1]), int(row[2] or 0)
        found = [Level(root_id, rel, False, 1, size)]
        folder = rel.rpartition("/")[0]
        while folder:
            files, total = self._count(root_id, folder)
            found.append(Level(root_id, folder, True, files, total))
            folder = folder.rpartition("/")[0]
        return found

    def contents(self, level: Level, limit: int = 3000) -> list[str]:
        """Ce que contient un choix, pour le vérifier : chemins à partir du dossier choisi
        (son nom en premier), sous-dossiers compris ; le nom du fichier pour un fichier."""
        if not level.is_folder:
            return [level.name]
        prefix = level.rel + "/"
        start = len(level.rel.rpartition("/")[0])
        start = start + 1 if start else 0
        return [
            str(r[0])[start:]
            for r in self._conn.execute(
                "SELECT rel_path FROM file_record WHERE root_id = ? AND presence = 'present'"
                " AND substr(rel_path, 1, ?) = ? ORDER BY rel_path LIMIT ?",
                (level.root_id, len(prefix), prefix, limit),
            )
        ]

    def folder_level(self, root_id: int, folder: str) -> Level:
        files, total = self._count(root_id, folder)
        return Level(root_id, folder, True, files, total)

    def destination_root(self, path: str) -> tuple[int, str] | None:
        """Bibliothèque qui contient ce dossier, et son chemin dans la bibliothèque."""
        wanted = os.path.normcase(os.path.normpath(os.path.abspath(path)))
        for root_id, root in self._conn.execute(
            "SELECT id, path FROM source_root WHERE status = 'ok'"
        ):
            base = os.path.normcase(os.path.normpath(str(root)))
            if wanted == base or wanted.startswith(base.rstrip(os.sep) + os.sep):
                relative = os.path.relpath(os.path.normpath(os.path.abspath(path)), str(root))
                rel = "" if relative == "." else relative.replace(os.sep, "/")
                return int(root_id), rel
        return None

    # -- simulation ------------------------------------------------------------------------
    def plan(self, units: list[Level], parent: str, name: str, mode: str) -> GatherPlan:
        if mode not in MODES:
            raise MoveError(tr("Mode inconnu : {v}", v=mode))
        clean = portable_name(name.strip(), fallback="")
        if not clean:
            raise MoveError(tr("Donnez un nom au nouveau dossier."))
        folder = os.path.normpath(os.path.join(parent, clean))
        place = self.destination_root(folder)
        if mode == "move" and place is None:
            raise MoveError(
                tr(
                    "Pour DÉPLACER, le nouveau dossier doit être dans une de vos bibliothèques "
                    "(sinon l'index perdrait vos fichiers). Choisissez un dossier dans une "
                    "bibliothèque, ou « Copier »."
                )
            )
        if os.path.lexists(folder) and not os.path.isdir(folder):
            raise MoveError(tr("« {v} » existe déjà et n'est pas un dossier.", v=folder))
        # un dossier choisi en entier couvre les fichiers et dossiers choisis dedans
        chosen: list[Level] = []
        for unit in sorted(units, key=lambda u: (not u.is_folder, u.rel.count("/"), u.rel)):
            if any(
                c.is_folder and c.root_id == unit.root_id and _inside(unit.rel, c.rel)
                for c in chosen
            ):
                continue
            if all((c.root_id, c.rel) != (unit.root_id, unit.rel) for c in chosen):
                chosen.append(unit)
        if place is not None:
            for unit in chosen:
                if unit.is_folder and unit.root_id == place[0] and _inside(place[1], unit.rel):
                    raise MoveError(
                        tr(
                            "Le nouveau dossier serait à l'intérieur de « {v} », qui est "
                            "rassemblé : choisissez un autre emplacement.",
                            v=unit.rel,
                        )
                    )
        to_root, folder_rel = place if place else (None, "")
        plan = GatherPlan(mode, folder, os.fsencode(folder), to_root, folder_rel, chosen)
        targets: set[bytes] = set()
        for unit in chosen:
            for file_id in self._files_of(unit):
                plan.items.append(self._item(file_id, unit, plan, targets))
        return plan

    def _files_of(self, unit: Level) -> list[int]:
        if not unit.is_folder:
            row = self._conn.execute(
                "SELECT id FROM file_record WHERE root_id = ? AND rel_path = ?",
                (unit.root_id, unit.rel),
            ).fetchone()
            return [int(row[0])] if row else []
        prefix = unit.rel + "/"
        return [
            int(r[0])
            for r in self._conn.execute(
                "SELECT id FROM file_record WHERE root_id = ? AND presence = 'present'"
                " AND substr(rel_path, 1, ?) = ? ORDER BY rel_path",
                (unit.root_id, len(prefix), prefix),
            )
        ]

    def _item(self, file_id: int, unit: Level, plan: GatherPlan, targets: set[bytes]) -> GatherItem:
        record = self._moves._record(file_id)
        # chemin gardé à partir du dossier pris en entier (ou le nom du fichier seul)
        start = unit.rel.rpartition("/")[0]
        inner = record.rel_path[len(start) + 1 :] if start else record.rel_path
        to_rel = f"{plan.folder_rel}/{inner}" if plan.to_root is not None else ""
        to_rel_bytes = os.fsencode(to_rel)
        target = os.path.normpath(os.path.join(plan.folder_path, os.fsencode(inner)))
        source = _join(record.root_path, record.rel_path_bytes)
        if plan.mode == "move":
            problem = self._moves._problem(
                record, source, target, plan.to_root or 0, to_rel_bytes, targets
            )
        else:
            problem = self._copy_problem(record, source, target, targets)
        targets.add(os.path.normcase(target))
        return GatherItem(
            file_id,
            record.root_id,
            record.rel_path,
            record.rel_path_bytes,
            source,
            target,
            plan.to_root,
            to_rel,
            to_rel_bytes,
            problem,
        )

    @staticmethod
    def _copy_problem(
        record: _Record, source: bytes, target: bytes, targets: set[bytes]
    ) -> str | None:
        if record.presence != "present":
            return tr("absent du disque : relancez l'analyse")
        if record.sha256 is None:
            return tr("empreinte inconnue : relancez l'analyse")
        try:
            now = FileIdentity.of(os.lstat(source))
        except OSError:
            return tr("introuvable sur le disque : relancez l'analyse")
        if not now.same_file(record.identity):
            return tr("modifié depuis l'analyse : relancez l'analyse")
        if os.path.normcase(target) in targets or os.path.lexists(target):
            return tr("un fichier du même nom est déjà à l'arrivée : rien n'est écrasé")
        return None

    # -- exécution -------------------------------------------------------------------------
    def execute(self, plan: GatherPlan, control: TaskControl | None = None) -> GatherResult:
        movable = plan.movable
        if not movable:
            raise MoveError(tr("Aucun fichier à rassembler."))
        created = make_folder(plan.folder_path)
        if plan.mode == "copy":
            return self._copy(plan, movable, control)
        now = iso_utc(self._clock.now())
        with transaction(self._conn):
            batch_id = int(
                self._conn.execute(
                    "INSERT INTO move_batch(created_at, robot_file_id, mode, folder, created_dir,"
                    " kind) VALUES (?, ?, 'new_folder', ?, ?, 'gather')",
                    (now, movable[0].file_id, plan.folder, plan.folder_path if created else None),
                ).lastrowid
                or 0
            )
        result = GatherResult(batch_id)
        for item in movable:
            if control is not None:
                control.checkpoint()
            record = self._moves._record(item.file_id)
            try:
                method, trashed = self._moves._move_file(record, item.source, item.target)
            except (OSError, CopyError, TrashError, MoveError) as exc:
                result.failed.append((item.from_rel, str(exc)))
                continue
            with transaction(self._conn):
                self._moves._point_index(
                    item.file_id, item.to_root or 0, item.to_rel, item.to_rel_bytes
                )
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
            result.done += 1
        self._clean_sources(plan)
        self._journal.append(
            ACTOR_USER,
            "explorer.gather",
            plan.folder,
            details={"lot": batch_id, "deplaces": result.done, "echecs": len(result.failed)},
        )
        return result

    def _copy(
        self, plan: GatherPlan, items: list[GatherItem], control: TaskControl | None
    ) -> GatherResult:
        result = GatherResult(None)
        for item in items:
            if control is not None:
                control.checkpoint()
            record = self._moves._record(item.file_id)
            try:
                copy_verified(
                    item.source,
                    item.target,
                    expected_sha256=record.sha256 or b"",
                    expected_identity=record.identity,
                )
            except (OSError, CopyError) as exc:
                result.failed.append((item.from_rel, str(exc)))
                continue
            result.done += 1
        self._journal.append(
            ACTOR_USER,
            "explorer.gather_copy",
            plan.folder,
            details={"copies": result.done, "echecs": len(result.failed)},
        )
        return result

    def _clean_sources(self, plan: GatherPlan) -> None:
        """Dossiers d'origine pris en entier : retirés s'ils sont restés vides (les fichiers
        du système .DS_Store / Thumbs.db vont à la Corbeille)."""
        for unit in plan.units:
            if not unit.is_folder:
                continue
            root = self._conn.execute(
                "SELECT path FROM source_root WHERE id = ?", (unit.root_id,)
            ).fetchone()
            if root is None:
                continue
            top = _join(str(root[0]), os.fsencode(unit.rel))
            for current, _dirs, names in os.walk(top, topdown=False):
                if names and all(is_junk(os.fsdecode(n)) for n in names) and self._trash:
                    for name in names:
                        with contextlib.suppress(TrashError, OSError):
                            self._trash(os.path.join(current, name))
                remove_empty_folder(current)
