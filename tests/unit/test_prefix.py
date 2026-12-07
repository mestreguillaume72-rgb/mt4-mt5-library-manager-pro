"""2.6.1 — « fichiers sous ce dossier » par plage d'index : exactement les mêmes fichiers
que ``startswith``, quels que soient les caractères des noms."""

from __future__ import annotations

import sqlite3

from mtlm.app.prefix import bounds, under

NAMES = [
    "Gold/a.mq4",
    "Gold/sous/b.set",
    "Gold 2/c.mq4",
    "Gold-/d.mq4",
    "Gold0/e.mq4",
    "Gold./f.mq4",
    "Gold",
    "Golé/g.mq4",
    "Gold/é/😀.set",
    "Défi ftmo/Robot éà.mq5",
    "Défi ftmo2/x.mq5",
    "日本/ロボ.mq4",
    "日本語/z.mq4",
    "a/\U0010ffff/q",
]


def test_plage_egale_a_startswith() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE f(root_id INTEGER, rel_path TEXT)")
    conn.execute("CREATE INDEX i ON f(root_id, rel_path)")
    conn.executemany("INSERT INTO f VALUES (1, ?)", [(n,) for n in NAMES])
    conn.execute("INSERT INTO f VALUES (2, 'Gold/autre-source.mq4')")
    prefixes = {n[: i + 1] for n in NAMES for i, ch in enumerate(n) if ch == "/"}
    for prefix in prefixes:
        found = {
            r[0]
            for r in conn.execute(
                f"SELECT rel_path FROM f WHERE root_id = 1 AND {under()}", bounds(prefix)
            )
        }
        assert found == {n for n in NAMES if n.startswith(prefix)}, prefix
    plan = conn.execute(
        f"EXPLAIN QUERY PLAN SELECT rel_path FROM f WHERE root_id = 1 AND {under()}",
        bounds("Gold/"),
    ).fetchall()
    assert "USING" in str(plan) and "INDEX" in str(plan)  # lu dans l'index


def test_index_present_dans_la_base(tmp_path: object) -> None:
    from pathlib import Path

    from mtlm.app.context import open_app
    from mtlm.core.paths import default_paths

    home = Path(str(tmp_path)) / "home"
    with open_app(default_paths({"MTLM_HOME": str(home)})) as ctx:
        plan = ctx.conn.execute(
            "EXPLAIN QUERY PLAN SELECT name FROM file_record WHERE root_id = 1"
            f" AND {under()} AND presence = 'present'",
            bounds("Gold/"),
        ).fetchall()
        assert "idx_file_root_path" in str(plan)


def test_liste_d_identifiants_sans_limite() -> None:
    """2.6.1 : « too many SQL variables » au-delà de 16 000 sources ; une liste JSON n'a
    pas de limite et donne exactement ``IN (…)``."""
    from mtlm.app.sql import IDS, id_list

    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE t(id INTEGER PRIMARY KEY, v TEXT)")
    conn.executemany("INSERT INTO t VALUES (?, ?)", [(i, str(i)) for i in range(120_000)])
    wanted = list(range(0, 120_000, 2))  # 60 000 identifiants
    rows = conn.execute(f"SELECT id FROM t WHERE id IN {IDS} ORDER BY id", (id_list(wanted),))
    assert [r[0] for r in rows] == wanted
    assert (
        conn.execute(f"SELECT count(*) FROM t WHERE id IN {IDS}", (id_list([]),)).fetchone()[0] == 0
    )
