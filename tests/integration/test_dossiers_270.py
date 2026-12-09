"""2.7.0 — dossiers en trop (chaque fichier existe ailleurs), dossiers vides, fichiers à risque
gardés après l'analyse, et doublons : toujours un exemplaire gardé."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from mtlm.app.context import AppContext, open_app
from mtlm.app.deletion import DeletionService
from mtlm.app.duplicates import DuplicateService
from mtlm.app.empty_dirs import EmptyFolderService
from mtlm.app.folder_dups import FolderDuplicateService
from mtlm.app.pipeline import STEPS, run_steps
from mtlm.app.redundant_dirs import RedundantFolderService
from mtlm.app.risk import RiskService
from mtlm.core.clock import FixedClock
from mtlm.core.control import TaskControl
from mtlm.core.paths import AppPaths
from tests.integration.test_folder_dups import pack
from tests.integration.test_quarantine_organize import analyse
from tests.integration.test_trash import FakeTrash


@pytest.fixture
def ctx(paths: AppPaths, clock: FixedClock) -> Iterator[AppContext]:
    with open_app(paths, clock) as context:
        yield context


def _files(folder: Path) -> list[str]:
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file())


def test_dossier_en_trop_meme_si_pas_identique_a_un_autre(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    pack(lib / "Robots" / "Gold")
    (lib / "Robots" / "Gold" / "Notice.pdf").write_bytes(b"%PDF notice")
    # Sous-ensemble du dossier complet : pas « en double », mais entièrement en trop.
    partial = lib / "Telechargements" / "Gold v1"
    partial.mkdir(parents=True)
    (partial / "Gold.ex4").write_bytes((lib / "Robots" / "Gold" / "Gold.ex4").read_bytes())
    (partial / "Gold.mq4").write_bytes((lib / "Robots" / "Gold" / "Gold.mq4").read_bytes())
    (partial / ".DS_Store").write_bytes(b"finder")
    # Un dossier avec un fichier unique n'est jamais proposé.
    mixed = lib / "Divers"
    mixed.mkdir()
    (mixed / "Gold.ex4").write_bytes((lib / "Robots" / "Gold" / "Gold.ex4").read_bytes())
    (mixed / "Unique.mq4").write_text("// seul exemplaire\n", encoding="utf-8")
    analyse(ctx, lib)
    assert FolderDuplicateService(ctx.conn, ctx.clock, ctx.journal).find() == []
    found = RedundantFolderService(ctx.conn).find()
    # le dossier « du dessus » quand il ne contient que ça
    assert [r.copy.rel_dir for r in found] == ["Telechargements"]
    assert found[0].copy.files == 2
    assert "Robots/Gold" in found[0].kept_example or "Divers" in found[0].kept_example
    trash = FakeTrash(tmp_path / "Corbeille")
    result = FolderDuplicateService(ctx.conn, ctx.clock, ctx.journal, trash).trash_copies(
        [found[0].copy]
    )
    assert result.folders == 1 and result.refused == []
    assert not partial.exists() and not (lib / "Telechargements").exists()
    assert (lib / "Robots" / "Gold" / "Gold.ex4").exists()
    assert (lib / "Divers" / "Unique.mq4").exists()


def test_deux_copies_l_une_de_l_autre_jamais_proposees_ensemble(
    tmp_path: Path, ctx: AppContext
) -> None:
    lib = tmp_path / "lib"
    pack(lib / "A" / "Gold")
    pack(lib / "B" / "Gold copie")
    analyse(ctx, lib)
    found = RedundantFolderService(ctx.conn).find()
    assert [r.copy.rel_dir for r in found] == ["B"]  # la copie, jamais les deux


def test_dossiers_vides(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    pack(lib / "Robots" / "Gold")
    (lib / "Vide" / "a" / "b").mkdir(parents=True)
    (lib / "Vide" / "a" / ".DS_Store").write_bytes(b"finder")
    (lib / "Robots" / "Gold" / "Images").mkdir()
    (lib / "Plein" / "sous").mkdir(parents=True)
    (lib / "Plein" / "sous" / "note.txt").write_text("x", encoding="utf-8")
    analyse(ctx, lib)
    found = EmptyFolderService(ctx.conn, ctx.clock, ctx.journal).find()
    assert sorted(f.rel_dir for f in found) == ["Robots/Gold/Images", "Vide"]
    vide = next(f for f in found if f.rel_dir == "Vide")
    assert vide.subfolders == 2
    trash = FakeTrash(tmp_path / "Corbeille")
    service = EmptyFolderService(ctx.conn, ctx.clock, ctx.journal, trash)
    (lib / "Robots" / "Gold" / "Images" / "nouveau.png").write_bytes(b"png")  # plus vide
    result = service.trash(found)
    assert result.folders == 1
    assert [why for _p, why in result.refused] == [
        "le dossier n'est plus vide : il est laissé en place"
    ]
    assert not (lib / "Vide").exists()
    assert (lib / "Robots" / "Gold" / "Images" / "nouveau.png").exists()
    assert (lib / "Plein" / "sous" / "note.txt").exists()
    assert EmptyFolderService(ctx.conn, ctx.clock, ctx.journal).find() == []


def test_risques_cherches_pendant_l_analyse_et_gardes(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    pack(lib / "Robots" / "Gold")
    (lib / "Robots" / "Gold" / "setup.exe").write_bytes(b"MZ" + b"\x00" * 64)
    (lib / "Robots" / "Gold" / "Net.mq4").write_text(
        '#import "wininet.dll"\nint InternetOpenW(string);\n#import\n', encoding="utf-8"
    )
    assert RiskService(ctx.conn).saved() == (None, [])
    analyse(ctx, lib)
    run_steps(ctx, [s.key for s in STEPS], TaskControl(), lambda _t: None)
    scanned_at, rows = RiskService(ctx.conn).saved()
    assert scanned_at is not None
    names = {r.rel_path: r.level for r in rows}
    assert names["Robots/Gold/setup.exe"] == "élevé"
    assert "Robots/Gold/Net.mq4" in names


def test_doublons_toujours_un_exemplaire_garde(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    pack(lib / "A" / "Gold")
    pack(lib / "B" / "Gold")
    analyse(ctx, lib)
    DuplicateService(ctx.conn, ctx.clock, ctx.journal).compute()
    trash = FakeTrash(tmp_path / "Corbeille")
    ids = [
        int(r[0])
        for r in ctx.conn.execute(
            "SELECT f.id FROM file_record f WHERE f.name = 'Gold.ex4' ORDER BY f.id"
        )
    ]
    deletion = DeletionService(ctx.conn, ctx.clock, ctx.journal, trash)
    result = deletion.trash(ids, "doublons")  # les deux exemplaires demandés
    assert result.trashed == 1
    assert [why for _f, why in result.refused] == [
        "exemplaire unique : aucune copie identique n'est conservée"
    ]
    assert sum(1 for p in lib.rglob("Gold.ex4")) == 1


def test_modeles_tpl_doublons_et_relies_aux_outils(tmp_path: Path, ctx: AppContext) -> None:
    """Les .tpl sont lus partout : doublons exacts, et reliés au robot et aux indicateurs
    qu'ils chargent (ex4 comme mq4)."""
    from mtlm.app.companions import CompanionService
    from tests.integration.test_dependencies import build

    lib = tmp_path / "lib"
    build(lib)
    copy = lib / "Copies" / "gold setup.tpl"
    copy.parent.mkdir()
    copy.write_bytes((lib / "Telechargements" / "gold setup.tpl").read_bytes())
    analyse(ctx, lib)
    CompanionService(ctx.conn, ctx.clock, ctx.journal).rebuild()
    DuplicateService(ctx.conn, ctx.clock, ctx.journal).compute()
    grouped = {
        str(r[0])
        for r in ctx.conn.execute(
            "SELECT f.rel_path FROM duplicate_member m JOIN file_record f ON f.id = m.file_id"
        )
    }
    assert {"Copies/gold setup.tpl", "Telechargements/gold setup.tpl"} <= grouped
    tools = {
        str(r[0]).rpartition("/")[2]
        for r in ctx.conn.execute(
            "SELECT t.rel_path FROM companion_link l JOIN file_record c"
            " ON c.id = l.companion_file_id JOIN file_record t ON t.id = l.tool_file_id"
            " WHERE c.rel_path = 'Copies/gold setup.tpl'"
        )
    }
    assert {"Gold Robot.mq4", "SuperTrend.mq4", "SuperTrend.ex4"} <= tools
