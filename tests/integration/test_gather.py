"""2.5 — Explorer : rassembler dans un nouveau dossier en choisissant jusqu'où remonter
(fichier seul, son dossier, le dossier au-dessus…), déplacer (annulable) ou copier."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from mtlm.app.context import AppContext, open_app
from mtlm.app.gather import GatherService
from mtlm.app.moves import MoveError, MoveService
from mtlm.app.scan import ScanService
from mtlm.core.clock import FixedClock
from mtlm.core.paths import AppPaths
from tests.integration.test_moves import ROBOT
from tests.integration.test_quarantine_organize import analyse


@pytest.fixture
def ctx(paths: AppPaths, clock: FixedClock) -> Iterator[AppContext]:
    with open_app(paths, clock) as context:
        yield context


def build(lib: Path) -> None:
    gold = lib / "Robot nouveau" / "Gold Scalper"
    (gold / "Presets").mkdir(parents=True)
    (gold / "Gold Scalper.mq4").write_text(ROBOT, encoding="utf-8")
    (gold / "Gold Scalper.ex4").write_bytes(b"\x00ex4\x00" * 40)
    (gold / "Presets" / "Gold_H1.set").write_text("Lots=0.1\n", encoding="utf-8")
    (lib / "Robot nouveau" / "Autre.mq4").write_text(ROBOT + "//autre\n", encoding="utf-8")
    (lib / "Tri").mkdir()


def ids(ctx: AppContext) -> dict[str, int]:
    return {r[1]: int(r[0]) for r in ctx.conn.execute("SELECT id, rel_path FROM file_record")}


def service(ctx: AppContext) -> GatherService:
    return GatherService(ctx.conn, ctx.clock, ctx.journal, None)


def test_niveaux_proposes(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    levels = service(ctx).levels(ids(ctx)["Robot nouveau/Gold Scalper/Gold Scalper.ex4"])
    assert [(lv.rel, lv.is_folder, lv.files) for lv in levels] == [
        ("Robot nouveau/Gold Scalper/Gold Scalper.ex4", False, 1),
        ("Robot nouveau/Gold Scalper", True, 3),
        ("Robot nouveau", True, 4),
    ]


def test_deplacer_tout_le_dossier_puis_annuler(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    before = ids(ctx)
    gather = service(ctx)
    ex4 = before["Robot nouveau/Gold Scalper/Gold Scalper.ex4"]
    file_only, gold_folder, _top = gather.levels(ex4)
    # le fichier ET son dossier choisis : le dossier entier suffit
    plan = gather.plan([file_only, gold_folder], str(lib / "Tri"), "FTMO", "move")
    assert [u.rel for u in plan.units] == ["Robot nouveau/Gold Scalper"]
    assert sorted(i.to_rel for i in plan.movable) == [
        "Tri/FTMO/Gold Scalper/Gold Scalper.ex4",
        "Tri/FTMO/Gold Scalper/Gold Scalper.mq4",
        "Tri/FTMO/Gold Scalper/Presets/Gold_H1.set",
    ]
    result = gather.execute(plan)
    assert result.done == 3 and not result.failed
    assert (lib / "Tri" / "FTMO" / "Gold Scalper" / "Presets" / "Gold_H1.set").exists()
    assert not (lib / "Robot nouveau" / "Gold Scalper").exists()  # vidé : retiré
    assert (lib / "Robot nouveau" / "Autre.mq4").exists()  # pas choisi : ne bouge pas
    after = ids(ctx)
    assert after["Tri/FTMO/Gold Scalper/Gold Scalper.ex4"] == ex4  # même numéro
    source = ctx.conn.execute("SELECT id FROM source_root").fetchone()[0]
    ScanService(ctx.conn, ctx.clock, ctx.journal).scan(source)
    assert (
        ctx.conn.execute("SELECT count(*) FROM file_record WHERE presence = 'missing'").fetchone()[
            0
        ]
        == 0
    )
    # annuler : tout revient, le dossier créé (vide) disparaît
    moves = MoveService(ctx.conn, ctx.clock, ctx.journal, None)
    assert moves.last_batch() is None  # ce n'est pas un rangement de SET
    batch = moves.last_batch("gather")
    assert batch == result.batch_id
    undone = moves.undo(batch or 0)
    assert undone.moved == 3 and not undone.failed
    assert (lib / "Robot nouveau" / "Gold Scalper" / "Presets" / "Gold_H1.set").exists()
    assert not (lib / "Tri" / "FTMO").exists()
    assert ids(ctx)["Robot nouveau/Gold Scalper/Gold Scalper.ex4"] == ex4


def test_fichier_seul_et_dossier_au_dessus(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    gather = service(ctx)
    file_only, _gold, top = gather.levels(ids(ctx)["Robot nouveau/Gold Scalper/Gold Scalper.ex4"])
    plan = gather.plan([file_only], str(lib / "Tri"), "Seul", "move")
    assert [i.to_rel for i in plan.movable] == ["Tri/Seul/Gold Scalper.ex4"]
    plan = gather.plan([top], str(lib / "Tri"), "Tout", "move")
    assert len(plan.movable) == 4
    assert "Tri/Tout/Robot nouveau/Autre.mq4" in [i.to_rel for i in plan.movable]
    with pytest.raises(MoveError, match="intérieur"):
        gather.plan([top], str(lib / "Robot nouveau"), "Dedans", "move")


def test_hors_bibliotheque_copier_seulement(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    gather = service(ctx)
    _f, gold, _t = gather.levels(ids(ctx)["Robot nouveau/Gold Scalper/Gold Scalper.ex4"])
    outside = tmp_path / "Bureau"
    outside.mkdir()
    with pytest.raises(MoveError, match="bibliothèques"):
        gather.plan([gold], str(outside), "FTMO", "move")
    plan = gather.plan([gold], str(outside), "FTMO", "copy")
    result = gather.execute(plan)
    assert result.done == 3
    assert (outside / "FTMO" / "Gold Scalper" / "Gold Scalper.mq4").read_text() == ROBOT
    assert (lib / "Robot nouveau" / "Gold Scalper" / "Gold Scalper.mq4").exists()  # intact
    # deuxième copie au même endroit : rien n'est écrasé
    again = gather.plan([gold], str(outside), "FTMO", "copy")
    assert not again.movable and "écrasé" in (again.refused[0].problem or "")
