"""Service de calcul des empreintes (F2, phase 3).

États d'une empreinte : ``not_computed`` → ``in_progress`` → ``validated`` | ``error`` ;
``stale`` si le fichier a changé depuis (relevé par l'inventaire).

* Traitement par lots : chaque lot est marqué ``in_progress`` puis enregistré dans une
  transaction ; après une fermeture brutale, les ``in_progress`` restants sont remis à
  calculer (reprise).
* Calcul parallèle borné : petits fichiers sur plusieurs processus (2.1), gros fichiers
  par threads (``hashlib`` libère le verrou global de Python pendant le calcul).
* Ne lit que les fichiers ordinaires présents ; les fichiers iCloud non téléchargés ne
  sont jamais lus (la lecture déclencherait un téléchargement).
* Pause / annulation : vérifiées entre chaque bloc lu ; un fichier interrompu reprend son
  état précédent, aucune empreinte partielle n'est enregistrée.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from typing import Any

from mtlm import ENGINE_VERSION
from mtlm.app.jobs import JobStore
from mtlm.audit.journal import ACTOR_USER, AuditJournal
from mtlm.core.clock import Clock
from mtlm.core.control import Cancelled, TaskControl
from mtlm.core.parallel import ordered_map, process_count
from mtlm.fs.reader import FileIdentity, NotRegularFileError
from mtlm.hashing.sha256 import HashResult, UnstableFileError, hash_file
from mtlm.store.database import transaction

log = logging.getLogger("mtlm.hashing")

DEFAULT_BATCH = 1000

#: Fichiers MetaTrader : toujours lus en entier (robots, indicateurs, scripts, includes,
#: réglages, modèles de graphique, profils, DLL, fichiers de configuration).
METATRADER_EXTS = frozenset(
    {"mq4", "mq5", "mqh", "ex4", "ex5", "set", "tpl", "chr", "dll", "ini", "mqproj", "csv"}
)
#: Archives : toujours lues (elles peuvent contenir des robots).
ARCHIVE_EXTS = frozenset({"zip", "rar", "7z", "gz", "tgz", "bz2", "xz", "tar"})
#: Dossiers standard de MetaTrader traversés pour trouver le dossier propre d'un robot.
MT_CONTAINERS = frozenset(
    {
        "experts",
        "indicators",
        "scripts",
        "libraries",
        "include",
        "files",
        "presets",
        "mql4",
        "mql5",
        "services",
        "templates",
        "images",
        "sounds",
    }
)
#: Autres fichiers : lus seulement dans un dossier de robot (ou 2 niveaux en dessous).
NEAR_LEVELS = 2
MAX_COMPANION_BYTES = 256 * 1024 * 1024


def default_workers() -> int:
    return max(1, min(4, os.cpu_count() or 1))


@dataclass
class HashSummary:
    job_id: int
    state: str
    candidates: int = 0
    hashed: int = 0
    errors: int = 0
    bytes_read: int = 0
    seconds: float = 0.0
    bytes_total: int = 0
    skipped_unrelated: int = 0

    @property
    def remaining_seconds(self) -> float | None:
        """Temps restant estimé d'après la vitesse mesurée (None tant qu'inconnu)."""
        if self.seconds < 2 or self.bytes_read <= 0:
            return None
        speed = self.bytes_read / self.seconds
        return max(0.0, (self.bytes_total - self.bytes_read) / speed)

    @property
    def mib_per_second(self) -> float:
        return (self.bytes_read / 1048576) / self.seconds if self.seconds > 0 else 0.0


HashProgress = Callable[[HashSummary], None]


@dataclass(frozen=True)
class _Task:
    file_id: int
    path: bytes
    expected: FileIdentity
    previous_state: str


@dataclass(frozen=True)
class _Outcome:
    task: _Task
    result: HashResult | None
    error: str | None
    cancelled: bool = False


#: Au-delà, un fichier est lu par thread (pause possible au milieu de sa lecture).
LARGE_FILE_BYTES = 64 * 1024 * 1024
#: Bloc envoyé à un processus : au plus tant de fichiers, et tant d'octets.
CHUNK_FILES = 64
CHUNK_BYTES = 16 * 1024 * 1024


def _pack(tasks: list[_Task]) -> list[list[_Task]]:
    chunks: list[list[_Task]] = []
    current: list[_Task] = []
    size = 0
    for task in tasks:
        if current and (len(current) >= CHUNK_FILES or size + task.expected.size > CHUNK_BYTES):
            chunks.append(current)
            current, size = [], 0
        current.append(task)
        size += task.expected.size
    if current:
        chunks.append(current)
    return chunks


def hash_one(path: bytes) -> tuple[HashResult | None, str | None]:
    """Empreinte d'un fichier, ou le motif de l'erreur (mêmes messages que les threads)."""
    try:
        # Un fichier modifié par l'utilisateur depuis l'inventaire (robot retouché…) n'est pas
        # une erreur : sa nouvelle version est lue, et son état est mis à jour. La lecture
        # reste refusée si le fichier change PENDANT qu'on le lit.
        return hash_file(path), None
    except UnstableFileError as exc:
        return None, str(exc)
    except NotRegularFileError:
        return None, "pas un fichier ordinaire : non lu"
    except OSError as exc:
        return None, f"lecture impossible : {exc.strerror or exc}"


def _hash_chunk(paths: Sequence[bytes]) -> list[tuple[HashResult | None, str | None]]:
    return [hash_one(path) for path in paths]


class HashService:
    def __init__(self, conn: sqlite3.Connection, clock: Clock, journal: AuditJournal) -> None:
        self._conn = conn
        self._clock = clock
        self._journal = journal
        self._jobs = JobStore(conn, clock)

    def reset_interrupted(self) -> int:
        """Remet à calculer les empreintes laissées « en cours » par une fermeture brutale."""
        with transaction(self._conn):
            cursor = self._conn.execute(
                "UPDATE file_record SET hash_state = 'not_computed'"
                " WHERE hash_state = 'in_progress'"
            )
        return cursor.rowcount

    def _candidates(
        self, source_id: int | None, retry_errors: bool, *, useful_only: bool = False
    ) -> list[_Task]:
        states = ["not_computed", "stale"] + (["error"] if retry_errors else [])
        sql = (
            "SELECT f.id, s.path, f.rel_path_bytes, f.size, f.mtime_ns, f.inode, f.device,"
            " f.hash_state, f.ext, f.root_id, f.rel_path FROM file_record f"
            " JOIN source_root s ON s.id = f.root_id"
            " WHERE s.status = 'ok' AND f.presence = 'present' AND f.file_type = 'file'"
            " AND f.is_dataless = 0"
            f" AND f.hash_state IN ({','.join('?' * len(states))})"
        )
        params: list[object] = list(states)
        if source_id is not None:
            sql += " AND f.root_id = ?"
            params.append(source_id)
        rows = self._conn.execute(sql + " ORDER BY f.id", params).fetchall()
        if useful_only:
            rows = self._useful(rows)
        return [
            _Task(
                int(r[0]),
                os.path.join(os.fsencode(r[1]), bytes(r[2])),  # noqa: PTH118 — chemins en octets
                FileIdentity(int(r[3]), int(r[4]), int(r[5]), int(r[6])),
                r[7],
            )
            for r in rows
        ]

    def _useful(self, rows: list[Any]) -> list[Any]:
        """Fichiers utiles : MetaTrader et archives toujours ; les autres (images, sons,
        documents, sous-dossiers…) seulement s'ils sont rangés dans un dossier qui contient
        des fichiers MetaTrader, ou juste en dessous (2 niveaux), et pas trop gros. Le reste
        du disque (vidéos, photos, images disque…) est seulement listé, pas lu."""
        mt_dirs: set[tuple[int, str]] = set()
        for root, rel in self._conn.execute(
            "SELECT root_id, rel_path FROM file_record WHERE presence = 'present'"
            f" AND ext IN ({','.join('?' * len(METATRADER_EXTS))})",
            tuple(METATRADER_EXTS),
        ):
            directory = str(rel).rpartition("/")[0]
            mt_dirs.add((int(root), directory))
            # Dossier du robot au-dessus de « MQL4/Experts », « Indicators »… : ses notices,
            # images et SET sont lus aussi (le dossier entier peut être copié).
            while directory and directory.rpartition("/")[2].casefold() in MT_CONTAINERS:
                directory = directory.rpartition("/")[0]
                if directory:
                    mt_dirs.add((int(root), directory))

        def near_metatrader(root: int, rel: str) -> bool:
            directory = rel.rpartition("/")[0]
            for _level in range(NEAR_LEVELS + 1):
                if (root, directory) in mt_dirs:
                    return True
                if not directory:
                    return False
                directory = directory.rpartition("/")[0]
                if not directory:
                    return False  # la racine du disque ne compte pas comme dossier de robot
            return False

        kept = []
        for row in rows:
            ext = str(row[8] or "")
            always = ext in METATRADER_EXTS or ext in ARCHIVE_EXTS
            if always or (
                int(row[3] or 0) <= MAX_COMPANION_BYTES
                and near_metatrader(int(row[9]), str(row[10]))
            ):
                kept.append(row)
        return kept

    def run(
        self,
        source_id: int | None = None,
        *,
        retry_errors: bool = False,
        workers: int | None = None,
        control: TaskControl | None = None,
        progress: HashProgress | None = None,
        batch_size: int = DEFAULT_BATCH,
        useful_only: bool = False,
    ) -> HashSummary:
        ctl = control or TaskControl()
        self.reset_interrupted()
        everything = self._candidates(source_id, retry_errors)
        tasks = (
            self._candidates(source_id, retry_errors, useful_only=True)
            if useful_only
            else everything
        )
        job_id = self._jobs.create("hash", {"source_id": source_id, "retry_errors": retry_errors})
        summary = HashSummary(
            job_id=job_id,
            state="running",
            candidates=len(tasks),
            bytes_total=sum(t.expected.size for t in tasks),
            skipped_unrelated=len(everything) - len(tasks),
        )
        self._jobs.progress(job_id, 0, total=len(tasks))
        self._journal.append(
            ACTOR_USER,
            "hash.start",
            f"source={source_id or 'toutes'}",
            details={"job": job_id, "fichiers": len(tasks)},
        )
        started = time.perf_counter()
        # 2.1 : les petits fichiers (presque tous) sont lus sur plusieurs processus, sans le
        # verrou de Python qui rendait les threads très lents sur des milliers de petits
        # fichiers ; les gros fichiers restent lus par threads (pause au milieu possible).
        count = workers or default_workers()
        small = [t for t in tasks if t.expected.size <= LARGE_FILE_BYTES]
        large = [t for t in tasks if t.expected.size > LARGE_FILE_BYTES]
        cancelled = self._run_processes(
            small, count, ctl, summary, job_id, progress, started, batch_size
        )
        if not cancelled and large:
            cancelled = self._run_threads(
                large, count, ctl, summary, job_id, progress, started, batch_size
            )
        summary.seconds = time.perf_counter() - started
        summary.state = "cancelled" if cancelled else "completed"
        self._jobs.finish(job_id, summary.state, asdict(summary))
        self._journal.append(
            ACTOR_USER,
            "hash.end",
            f"source={source_id or 'toutes'}",
            result="cancelled" if cancelled else "ok",
            details=asdict(summary),
        )
        log.info("Empreintes %d : %s (%.1f Mio/s)", job_id, asdict(summary), summary.mib_per_second)
        return summary

    # ------------------------------------------------------------------------------------
    def _report(
        self,
        summary: HashSummary,
        job_id: int,
        progress: HashProgress | None,
        started: float,
    ) -> None:
        summary.seconds = time.perf_counter() - started
        self._jobs.progress(job_id, summary.hashed + summary.errors, errors=summary.errors)
        if progress is not None:
            progress(summary)

    def _run_processes(
        self,
        tasks: list[_Task],
        workers: int,
        ctl: TaskControl,
        summary: HashSummary,
        job_id: int,
        progress: HashProgress | None,
        started: float,
        batch_size: int,
    ) -> bool:
        """Petits fichiers, par blocs, sur plusieurs processus ; enregistrés ici, dans
        l'ordre, par lots. Annulation : les fichiers non enregistrés reprennent leur état."""
        if not tasks:
            return False
        self._mark_in_progress(tasks)
        chunks = _pack(tasks)
        results = ordered_map(
            _hash_chunk,
            [[t.path for t in chunk] for chunk in chunks],
            processes=min(workers, process_count()),
        )
        stored = 0
        pending: list[_Outcome] = []
        cancelled = False

        def flush(everything: bool) -> None:
            """Enregistre par lots de ``batch_size`` (le reste aussi si ``everything``) ;
            s'arrête dès une annulation demandée."""
            nonlocal stored
            while pending and (everything or len(pending) >= batch_size):
                if ctl.cancelled:
                    return
                batch = pending[:batch_size]
                del pending[:batch_size]
                self._store(batch, summary)
                stored += len(batch)
                self._report(summary, job_id, progress, started)

        try:
            for chunk, hashed in zip(chunks, results, strict=False):
                pending.extend(
                    _Outcome(task, result, error)
                    for task, (result, error) in zip(chunk, hashed, strict=True)
                )
                flush(everything=ctl.paused)  # rien d'enregistré n'attend pendant une pause
                try:
                    ctl.checkpoint()
                except Cancelled:
                    cancelled = True
                    break
        finally:
            results.close()
        if not cancelled:
            flush(everything=True)
        cancelled = cancelled or ctl.cancelled
        if stored < len(tasks):  # annulé : état précédent pour les fichiers non lus
            self._store([_Outcome(t, None, None, cancelled=True) for t in tasks[stored:]], summary)
        return cancelled

    def _run_threads(
        self,
        tasks: list[_Task],
        workers: int,
        ctl: TaskControl,
        summary: HashSummary,
        job_id: int,
        progress: HashProgress | None,
        started: float,
        batch_size: int,
    ) -> bool:
        """Gros fichiers : threads, pause et annulation vérifiées entre deux blocs lus."""
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="hash") as pool:
            for offset in range(0, len(tasks), batch_size):
                if ctl.cancelled:
                    return True
                batch = tasks[offset : offset + batch_size]
                self._mark_in_progress(batch)
                outcomes = list(pool.map(lambda t: self._compute(t, ctl), batch))
                self._store(outcomes, summary)
                self._report(summary, job_id, progress, started)
                if any(o.cancelled for o in outcomes):
                    return True
        return False

    def _compute(self, task: _Task, ctl: TaskControl) -> _Outcome:
        def on_chunk(_n: int) -> None:
            ctl.checkpoint()

        try:
            ctl.checkpoint()
            # Un fichier modifié par l'utilisateur depuis l'inventaire (robot retouché…) n'est
            # pas une erreur : sa nouvelle version est lue, et son état est mis à jour. La
            # lecture reste refusée si le fichier change PENDANT qu'on le lit.
            result = hash_file(task.path, on_chunk=on_chunk)
        except Cancelled:
            return _Outcome(task, None, None, cancelled=True)
        except UnstableFileError as exc:
            return _Outcome(task, None, str(exc))
        except NotRegularFileError:
            return _Outcome(task, None, "pas un fichier ordinaire : non lu")
        except OSError as exc:
            return _Outcome(task, None, f"lecture impossible : {exc.strerror or exc}")
        return _Outcome(task, result, None)

    def _mark_in_progress(self, batch: list[_Task]) -> None:
        with transaction(self._conn):
            self._conn.executemany(
                "UPDATE file_record SET hash_state = 'in_progress' WHERE id = ?",
                [(t.file_id,) for t in batch],
            )

    def _store(self, outcomes: list[_Outcome], summary: HashSummary) -> None:
        """Enregistre un lot en une transaction, par requêtes groupées (2.1)."""
        restored: list[tuple[str, int]] = []
        failed: list[tuple[str | None, str, int]] = []
        hashed: list[_Outcome] = []
        for outcome in outcomes:
            if outcome.cancelled:
                restored.append((outcome.task.previous_state, outcome.task.file_id))
            elif outcome.result is not None:
                hashed.append(outcome)
            else:
                failed.append((outcome.error, ENGINE_VERSION, outcome.task.file_id))
        with transaction(self._conn):
            self._conn.executemany("UPDATE file_record SET hash_state = ? WHERE id = ?", restored)
            ids = self._content_ids([o.result for o in hashed if o.result is not None])
            rows = []
            for outcome in hashed:
                result = outcome.result
                assert result is not None  # noqa: S101 — trié juste au-dessus
                seen = result.identity
                changed = not seen.same_file(outcome.task.expected)
                rows.append(
                    (
                        ids[result.sha256],
                        ENGINE_VERSION,
                        seen.size,
                        seen.mtime_ns,
                        seen.inode,
                        seen.device,
                        int(changed),
                        outcome.task.file_id,
                    )
                )
                summary.hashed += 1
                summary.bytes_read += result.size
            self._conn.executemany(
                "UPDATE file_record SET hash_state = 'validated', content_id = ?,"
                " hash_error = NULL, hashed_with_engine = ?, size = ?, mtime_ns = ?,"
                " inode = ?, device = ?,"
                " magic = CASE WHEN ? THEN NULL ELSE magic END WHERE id = ?",
                rows,
            )
            self._conn.executemany(
                "UPDATE file_record SET hash_state = 'error', content_id = NULL,"
                " hash_error = ?, hashed_with_engine = ? WHERE id = ?",
                failed,
            )
            summary.errors += len(failed)

    def _content_ids(self, results: list[HashResult]) -> dict[bytes, int]:
        """Numéro de contenu de chaque empreinte (créé si nouveau)."""
        self._conn.executemany(
            "INSERT OR IGNORE INTO content(sha256, size) VALUES (?, ?)",
            [(r.sha256, r.size) for r in results],
        )
        known: dict[bytes, tuple[int, int]] = {}
        digests = list({r.sha256 for r in results})
        for start in range(0, len(digests), 500):
            part = digests[start : start + 500]
            marks = ",".join("?" * len(part))
            for content_id, sha256, size in self._conn.execute(
                f"SELECT id, sha256, size FROM content WHERE sha256 IN ({marks})", part
            ):
                known[bytes(sha256)] = (int(content_id), int(size))
        for result in results:
            if known[result.sha256][1] != result.size:  # impossible sauf collision SHA-256
                raise RuntimeError("Incohérence : même SHA-256 pour deux tailles différentes")
        return {digest: value[0] for digest, value in known.items()}
