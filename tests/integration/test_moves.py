"""2.2 — relier un SET à un robot et le **déplacer** avec lui (dossier du robot ou nouveau
dossier au nom du robot), annulable, sans jamais écraser."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from mtlm.app.context import AppContext, open_app
from mtlm.app.moves import MoveError, MoveService
from mtlm.app.scan import ScanService
from mtlm.app.sets import AssociationService
from mtlm.core.clock import FixedClock
from mtlm.core.paths import AppPaths
from mtlm.transfer import move as move_module
from tests.integration.test_quarantine_organize import analyse
from tests.integration.test_trash import FakeTrash

ROBOT = (
    '#property version "1.0"\n#property strict\ninput double Lots = 0.1;\ninput int TP = 50;\n'
    "int OnInit(){return INIT_SUCCEEDED;}\nvoid OnTick(){}\n"
)


@pytest.fixture
def ctx(paths: AppPaths, clock: FixedClock) -> Iterator[AppContext]:
    with open_app(paths, clock) as context:
        yield context


def build(root: Path) -> None:
    robots = root / "Robots"
    robots.mkdir(parents=True)
    (robots / "Scalper.mq4").write_text(ROBOT, encoding="utf-8")
    (robots / "Scalper.ex4").write_bytes(b"\x00compile\x00" * 20)
    (robots / "Autre.mq4").write_text(ROBOT.replace("TP", "SL"), encoding="utf-8")
    vrac = root / "Vrac"
    vrac.mkdir()
    (vrac / "Scalper_EURUSD.set").write_text("Lots=0.2\nTP=40\n", encoding="utf-8")
    (vrac / "Divers.set").write_text("Couleur=3\n", encoding="utf-8")


def ids(ctx: AppContext) -> dict[str, int]:
    return {r[1]: int(r[0]) for r in ctx.conn.execute("SELECT id, rel_path FROM file_record")}


def service(ctx: AppContext, trash: FakeTrash | None = None) -> MoveService:
    return MoveService(ctx.conn, ctx.clock, ctx.journal, trash)


def link(ctx: AppContext, set_rel: str, robot_rel: str) -> None:
    known = ids(ctx)
    AssociationService(ctx.conn, ctx.clock, ctx.journal).link_manually(
        known[set_rel], known[robot_rel]
    )


def test_lien_manuel_cree_une_association_acceptee(tmp_path: Path, ctx: AppContext) -> None:
    build(tmp_path / "lib")
    analyse(ctx, tmp_path / "lib")
    known = ids(ctx)
    assoc = AssociationService(ctx.conn, ctx.clock, ctx.journal)
    row = assoc.link_manually(known["Vrac/Divers.set"], known["Robots/Autre.mq4"])
    assert row.user_decision == "accepted"
    assert row.robot_file_id == known["Robots/Autre.mq4"]
    assert any(kind == "lien_manuel" for kind, *_ in assoc.evidence(row.id))
    # deuxième lien sur une association déjà proposée : simple acceptation
    again = assoc.link_manually(known["Vrac/Divers.set"], known["Robots/Autre.mq4"])
    assert again.id == row.id
    # le recalcul garde le lien
    assoc.compute()
    kept = [a for a in assoc.find(set_file_id=known["Vrac/Divers.set"]) if a.id == row.id]
    assert kept and kept[0].user_decision == "accepted"
    assert service(ctx).accepted_robot(known["Vrac/Divers.set"]) == known["Robots/Autre.mq4"]


def test_ranger_dans_le_dossier_du_robot_puis_annuler(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    link(ctx, "Vrac/Scalper_EURUSD.set", "Robots/Scalper.mq4")
    known = ids(ctx)
    set_id = known["Vrac/Scalper_EURUSD.set"]
    moves = service(ctx)
    plan = moves.plan([set_id], known["Robots/Scalper.mq4"], "robot_folder")
    assert not plan.creates_folder
    assert [(i.from_rel, i.to_rel) for i in plan.movable] == [
        ("Vrac/Scalper_EURUSD.set", "Robots/Scalper_EURUSD.set")
    ]
    result = moves.execute(plan)
    assert result.moved == 1 and not result.failed
    assert not (lib / "Vrac" / "Scalper_EURUSD.set").exists()
    assert (lib / "Robots" / "Scalper_EURUSD.set").read_text() == "Lots=0.2\nTP=40\n"
    # même numéro dans l'index, nouvel emplacement ; l'association suit
    assert ids(ctx)["Robots/Scalper_EURUSD.set"] == set_id
    assert moves.accepted_robot(set_id) == known["Robots/Scalper.mq4"]
    placement = AssociationService(ctx.conn, ctx.clock, ctx.journal).placements()[set_id]
    assert placement == "avec_son_robot"
    # une nouvelle analyse retrouve le fichier à sa nouvelle place, sans doublon
    source = ctx.conn.execute("SELECT id FROM source_root").fetchone()[0]
    ScanService(ctx.conn, ctx.clock, ctx.journal).scan(source)
    assert ids(ctx)["Robots/Scalper_EURUSD.set"] == set_id
    missing = ctx.conn.execute(
        "SELECT count(*) FROM file_record WHERE presence = 'missing'"
    ).fetchone()[0]
    assert missing == 0
    # annuler : remis à sa place
    assert moves.last_batch() == result.batch_id
    undone = moves.undo(result.batch_id or 0)
    assert undone.moved == 1 and not undone.failed
    assert (lib / "Vrac" / "Scalper_EURUSD.set").exists()
    assert not (lib / "Robots" / "Scalper_EURUSD.set").exists()
    assert ids(ctx)["Vrac/Scalper_EURUSD.set"] == set_id
    assert moves.last_batch() is None


def test_nouveau_dossier_au_nom_du_robot(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    link(ctx, "Vrac/Scalper_EURUSD.set", "Robots/Scalper.mq4")
    known = ids(ctx)
    moves = service(ctx)
    plan = moves.plan([known["Vrac/Scalper_EURUSD.set"]], known["Robots/Scalper.mq4"], "new_folder")
    assert plan.creates_folder
    assert {(i.role, i.to_rel) for i in plan.movable} == {
        ("robot", "Robots/Scalper/Scalper.mq4"),
        ("compagnon", "Robots/Scalper/Scalper.ex4"),
        ("SET", "Robots/Scalper/Scalper_EURUSD.set"),
    }
    result = moves.execute(plan)
    assert result.moved == 3
    assert sorted(p.name for p in (lib / "Robots" / "Scalper").iterdir()) == [
        "Scalper.ex4",
        "Scalper.mq4",
        "Scalper_EURUSD.set",
    ]
    assert (lib / "Robots" / "Autre.mq4").exists()  # les autres robots ne bougent pas
    # le robot est déjà dans un dossier à son nom : on n'en recrée pas un dedans
    second = moves.plan([known["Vrac/Divers.set"]], known["Robots/Scalper.mq4"], "new_folder")
    assert not second.creates_folder
    assert [i.to_rel for i in second.items] == ["Robots/Scalper/Divers.set"]
    # annuler : tout revient, le dossier créé (vide) est retiré
    moves.undo(result.batch_id or 0)
    assert not (lib / "Robots" / "Scalper").exists()
    assert (lib / "Robots" / "Scalper.mq4").read_text(encoding="utf-8") == ROBOT
    assert (lib / "Vrac" / "Scalper_EURUSD.set").exists()


def test_jamais_d_ecrasement_ni_de_fichier_modifie(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    known = ids(ctx)
    (lib / "Robots" / "Divers.set").write_text("autre contenu\n", encoding="utf-8")
    moves = service(ctx)
    plan = moves.plan([known["Vrac/Divers.set"]], known["Robots/Scalper.mq4"], "robot_folder")
    assert not plan.movable
    assert "rien n'est écrasé" in (plan.refused[0].problem or "")
    with pytest.raises(MoveError):
        moves.execute(plan)
    assert (lib / "Robots" / "Divers.set").read_text(encoding="utf-8") == "autre contenu\n"
    assert (lib / "Vrac" / "Divers.set").read_text(encoding="utf-8") == "Couleur=3\n"
    # fichier modifié depuis l'analyse : refusé
    target = lib / "Vrac" / "Scalper_EURUSD.set"
    target.write_text("Lots=0.9\nTP=40\n", encoding="utf-8")
    os.utime(target, ns=(1, 1))
    plan = moves.plan(
        [known["Vrac/Scalper_EURUSD.set"]], known["Robots/Scalper.mq4"], "robot_folder"
    )
    assert "modifié" in (plan.refused[0].problem or "")


def test_autre_disque_copie_verifiee_puis_corbeille(
    tmp_path: Path, ctx: AppContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    known = ids(ctx)
    monkeypatch.setattr(move_module, "same_device", lambda _a, _b: False)
    trash = FakeTrash(tmp_path / "Corbeille")
    moves = service(ctx, trash)
    plan = moves.plan([known["Vrac/Divers.set"]], known["Robots/Autre.mq4"], "robot_folder")
    result = moves.execute(plan)
    assert result.moved == 1
    assert (lib / "Robots" / "Divers.set").read_text(encoding="utf-8") == "Couleur=3\n"
    assert not (lib / "Vrac" / "Divers.set").exists()
    assert len(trash.calls) == 1  # l'original est à la Corbeille, jamais supprimé
    method = ctx.conn.execute("SELECT method FROM move_entry").fetchone()[0]
    assert method == "copy_trash"
    # Corbeille indisponible : le déplacement vers un autre disque est refusé, rien ne bouge
    no_trash = service(ctx, None)
    plan = no_trash.plan(
        [known["Vrac/Scalper_EURUSD.set"]], known["Robots/Autre.mq4"], "robot_folder"
    )
    failed = no_trash.execute(plan)
    assert failed.moved == 0 and failed.failed
    assert (lib / "Vrac" / "Scalper_EURUSD.set").exists()
    assert not (lib / "Robots" / "Scalper_EURUSD.set").exists()


def test_analyse_a_zero_apres_un_rangement(tmp_path: Path, ctx: AppContext) -> None:
    """Un fichier rangé puis disparu n'empêche pas « Recommencer à zéro » (2.5.2)."""
    from mtlm.app.reset import ResetService

    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    link(ctx, "Vrac/Scalper_EURUSD.set", "Robots/Scalper.mq4")
    known = ids(ctx)
    moves = service(ctx)
    moves.execute(
        moves.plan([known["Vrac/Scalper_EURUSD.set"]], known["Robots/Scalper.mq4"], "robot_folder")
    )
    ctx.conn.execute("UPDATE file_record SET presence = 'missing'")
    summary = ResetService(ctx.conn, ctx.journal).reset()
    assert summary.files_forgotten >= 1
    assert ctx.conn.execute("SELECT count(*) FROM move_entry").fetchone()[0] == 1
