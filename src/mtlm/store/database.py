"""Connexion SQLite configurée pour la fiabilité.

* ``foreign_keys=ON`` : intégrité référentielle ;
* ``journal_mode=WAL`` : lecteurs concurrents pendant les écritures ;
* ``synchronous=FULL`` : durabilité maximale (journal d'audit, quarantaine) ;
* mode « autocommit » de Python désactivé au profit de transactions explicites
  (:func:`transaction`), pour maîtriser exactement ce qui est atomique.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

BUSY_TIMEOUT_MS = 5000


def connect(path: Path | str, *, read_only: bool = False) -> sqlite3.Connection:
    """Ouvre la base de l'application. ``read_only`` ouvre en lecture seule (URI ``mode=ro``)."""
    if read_only:
        uri = Path(path).resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True, isolation_level=None)
    else:
        conn = sqlite3.connect(path, isolation_level=None)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    if not read_only:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = FULL")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Transaction explicite ``BEGIN IMMEDIATE`` : tout ou rien.

    En cas d'exception, tout est annulé (``ROLLBACK``) puis l'exception est relancée.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


@contextmanager
def analysis_writes(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Pendant l'analyse (2.1) : ``synchronous=NORMAL``. Avec le journal WAL, la base reste
    toujours cohérente ; seule une coupure de courant peut faire perdre les toutes dernières
    écritures de l'analyse, qui sont recalculées à la prochaine analyse (elle reprend où
    elle en était). Les actions sur les fichiers (quarantaine, Corbeille, rangement) gardent
    ``synchronous=FULL``."""
    conn.execute("PRAGMA synchronous = NORMAL")
    try:
        yield conn
    finally:
        conn.execute("PRAGMA synchronous = FULL")


@contextmanager
def file_action_writes(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """2.7.4 : pendant une mise à la Corbeille de nombreux fichiers, ``synchronous=NORMAL``
    puis **une seule** écriture forcée à la fin (``wal_checkpoint(FULL)``) au lieu de
    plusieurs par fichier. Sur un disque dur, chaque écriture forcée coûte 10 à 30 ms : c'est
    ce qui rendait la Corbeille lente. Chaque fiche reste enregistrée (journal WAL) même si
    l'application est fermée brutalement ; seule une coupure de courant pendant l'opération
    peut faire perdre les dernières fiches, et les fichiers restent alors dans la Corbeille
    du système (« Remettre » du Finder). Imbricable : seul le niveau extérieur termine."""
    previous = int(conn.execute("PRAGMA synchronous").fetchone()[0])
    if previous <= 1:  # déjà rapide (analyse ou niveau extérieur)
        yield conn
        return
    conn.execute("PRAGMA synchronous = NORMAL")
    try:
        yield conn
    finally:
        conn.execute(f"PRAGMA synchronous = {previous}")
        if not conn.in_transaction:
            conn.execute("PRAGMA wal_checkpoint(FULL)")


def integrity_ok(conn: sqlite3.Connection, *, quick: bool = False) -> bool:
    """Contrôle d'intégrité. ``quick`` : structure de chaque page vérifiée (« quick_check »),
    sans recouper chaque index avec sa table — plusieurs fois plus rapide sur une grande base
    (vérification d'une sauvegarde, copie page à page faite par SQLite lui-même)."""
    row = conn.execute("PRAGMA quick_check" if quick else "PRAGMA integrity_check").fetchone()
    return row is not None and row[0] == "ok"


def user_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("PRAGMA user_version").fetchone()
    return int(row[0]) if row else 0


def database_version(conn: sqlite3.Connection) -> tuple[int, str, int, int]:
    """Change dès que la base change, par cette connexion ou par une autre (tâche de fond) :
    sert à ne pas recalculer ni réafficher ce qui n'a pas bougé."""
    name = str(conn.execute("PRAGMA database_list").fetchone()[2])
    changed_elsewhere = int(conn.execute("PRAGMA data_version").fetchone()[0])
    return id(conn), name, changed_elsewhere, conn.total_changes
