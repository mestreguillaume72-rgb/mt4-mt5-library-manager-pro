"""2.7.4 — Corbeille plus rapide (disque dur externe) sans rien perdre en sécurité :
une seule lecture par fichier, un seul appel Corbeille par dossier, une seule écriture
forcée de la base par opération."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from mtlm.app.context import AppContext, open_app
from mtlm.core.clock import FixedClock
from mtlm.core.paths import AppPaths
from mtlm.hashing.sha256 import hash_file
from mtlm.store.database import analysis_writes, file_action_writes
from tests.integration.test_folder_dups import build, service
from tests.integration.test_quarantine_organize import analyse
from tests.integration.test_trash import FakeTrash


@pytest.fixture
def ctx(paths: AppPaths, clock: FixedClock) -> Iterator[AppContext]:
    with open_app(paths, clock) as context:
        yield context


def test_empreinte_et_comparaison_en_une_lecture(tmp_path: Path) -> None:
    a, same, other, longer = (tmp_path / n for n in ("a", "b", "c", "d"))
    a.write_bytes(b"x" * 300_000)
    same.write_bytes(b"x" * 300_000)
    other.write_bytes(b"x" * 299_999 + b"y")
    longer.write_bytes(b"x" * 300_001)
    plain = hash_file(bytes(a))
    assert plain.same_as_other is None
    assert hash_file(bytes(a), compare_to=bytes(same)).same_as_other is True
    assert hash_file(bytes(a), compare_to=bytes(other)).same_as_other is False
    assert hash_file(bytes(a), compare_to=bytes(longer)).same_as_other is False
    assert hash_file(bytes(a), compare_to=bytes(tmp_path / "absent")).same_as_other is False
    assert hash_file(bytes(a), compare_to=bytes(same)).sha256 == plain.sha256


def test_une_seule_ecriture_forcee_et_reglage_remis(tmp_path: Path) -> None:
    conn = sqlite3.connect(tmp_path / "b.db", isolation_level=None)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = FULL")

    def level() -> int:
        return int(conn.execute("PRAGMA synchronous").fetchone()[0])

    with file_action_writes(conn):
        assert level() == 1
        with file_action_writes(conn):  # imbriqué : ne termine pas trop tôt
            assert level() == 1
        assert level() == 1
    assert level() == 2
    with analysis_writes(conn), file_action_writes(conn):
        assert level() == 1
    assert level() == 2


def test_dossier_entier_en_un_seul_appel(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    trash = FakeTrash(tmp_path / "Corbeille")
    folders = service(ctx, trash)
    group = folders.find()[0]
    result = folders.trash_copies(group.extra)
    assert result.folders == 2 and result.files == 6 and not result.refused
    assert len(trash.calls) == 2  # un appel par dossier, pas un par fichier
    assert (lib / "Robots" / "Gold" / "Gold.ex4").exists()


def test_dossier_tout_ou_rien(tmp_path: Path, ctx: AppContext) -> None:
    """Un seul fichier modifié depuis l'analyse : le dossier entier reste en place."""
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    trash = FakeTrash(tmp_path / "Corbeille")
    folders = service(ctx, trash)
    copy = next(c for c in folders.find()[0].extra if c.path.endswith("Gold copie"))
    (lib / "Telechargements" / "Gold copie" / "Gold.ex4").write_bytes(b"\x01change\x00" * 30)
    result = folders.trash_copies([copy])
    assert result.folders == 0 and result.refused and trash.calls == []
    assert (lib / "Telechargements" / "Gold copie" / "Gold.mq4").exists()
