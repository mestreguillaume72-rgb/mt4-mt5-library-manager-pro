"""2.1 — l'analyse complète sur plusieurs cœurs donne exactement la même base que sur un
seul (empreintes, reconnaissance, associations, familles, doublons)."""

from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pytest

from mtlm.app.context import open_app
from mtlm.app.pipeline import STEPS, run_steps
from mtlm.app.sources import SourceService
from mtlm.core import parallel
from mtlm.core.clock import FixedClock
from mtlm.core.control import TaskControl
from mtlm.core.paths import default_paths
from tests.synthetic.generate import generate_corpus

QUERIES = {
    "empreintes": "SELECT f.rel_path, f.hash_state, hex(c.sha256) FROM file_record f"
    " LEFT JOIN content c ON c.id = f.content_id",
    "analyse": "SELECT f.rel_path, a.detected_type, a.platform, a.certainty, a.basis_json,"
    " a.warnings_json FROM file_analysis a JOIN file_record f ON f.id = a.file_id",
    "meta": "SELECT hex(c.sha256), m.line_count, m.normalized_sha256, m.minhash,"
    " m.warnings_json, m.program_type FROM mql_source_meta m JOIN content c ON c.id = m.content_id",
    "parametres": "SELECT hex(c.sha256), i.ordinal, i.name, i.mql_type, i.default_raw"
    " FROM mql_input i JOIN content c ON c.id = i.content_id",
    "associations": "SELECT s.rel_path, r.rel_path, a.score, a.level FROM association a"
    " JOIN file_record s ON s.id = a.set_file_id JOIN file_record r ON r.id = a.robot_file_id",
    "preuves": "SELECT s.rel_path, r.rel_path, e.kind, e.value, e.polarity, e.detail_json"
    " FROM association_evidence e JOIN association a ON a.id = e.association_id"
    " JOIN file_record s ON s.id = a.set_file_id JOIN file_record r ON r.id = a.robot_file_id",
    "familles": "SELECT f.rel_path, m.relation, m.estimated_version FROM family_member m"
    " JOIN file_record f ON f.id = m.file_id",
    "similarites": "SELECT a.rel_path, b.rel_path, p.kind, p.score FROM similarity_pair p"
    " JOIN file_record a ON a.id = p.file_a JOIN file_record b ON b.id = p.file_b",
}


def _analyse(lib: Path, home: Path) -> dict[str, Counter[tuple[object, ...]]]:
    paths = default_paths({"MTLM_HOME": str(home)})
    with open_app(paths, FixedClock(datetime(2026, 11, 10, 12, 0, 0, tzinfo=UTC))) as ctx:
        SourceService(ctx.conn, ctx.clock, ctx.journal, paths).add(lib)
        run_steps(ctx, [s.key for s in STEPS], TaskControl(), lambda _m: None)
    conn = sqlite3.connect(paths.database)
    try:
        return {k: Counter(tuple(r) for r in conn.execute(q)) for k, q in QUERIES.items()}
    finally:
        conn.close()


def test_analyse_parallele_identique(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lib = tmp_path / "lib"
    generate_corpus(lib, seed=11, n_files=1500)
    monkeypatch.setenv(parallel.ENV_PROCESSES, "1")
    single = _analyse(lib, tmp_path / "un")
    monkeypatch.setenv(parallel.ENV_PROCESSES, "3")
    several = _analyse(lib, tmp_path / "plusieurs")
    for key in QUERIES:
        assert several[key] == single[key], key
    assert sum(single["empreintes"].values()) == 1500
    assert sum(single["meta"].values()) > 4 * 64  # assez de sources pour plusieurs blocs
