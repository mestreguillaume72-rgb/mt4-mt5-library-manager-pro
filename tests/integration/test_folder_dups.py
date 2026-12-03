"""2.3 — dossiers en double (tout le contenu identique) et nettoyage de toutes les copies en
trop : toujours une copie gardée, vérifiée, à la Corbeille, remise en place possible."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from mtlm.app.context import AppContext, open_app
from mtlm.app.deletion import DeletionService
from mtlm.app.duplicates import DuplicateService
from mtlm.app.folder_dups import FolderDuplicateService
from mtlm.core.clock import FixedClock
from mtlm.core.paths import AppPaths
from tests.integration.test_moves import ROBOT
from tests.integration.test_quarantine_organize import analyse
from tests.integration.test_trash import FakeTrash


@pytest.fixture
def ctx(paths: AppPaths, clock: FixedClock) -> Iterator[AppContext]:
    with open_app(paths, clock) as context:
        yield context


def pack(folder: Path, extra: str = "") -> None:
    (folder / "Presets").mkdir(parents=True)
    (folder / "Gold.mq4").write_text(ROBOT, encoding="utf-8")
    (folder / "Gold.ex4").write_bytes(b"\x00compile\x00" * 30)
    (folder / "Presets" / "Gold_H1.set").write_text("Lots=0.1\nTP=50\n" + extra, encoding="utf-8")


def build(lib: Path) -> None:
    pack(lib / "Robots" / "Gold")
    (lib / "Robots" / "Lisez-moi.txt").write_text("Mes robots\n", encoding="utf-8")
    pack(lib / "Telechargements" / "Gold copie")  # copie complète
    pack(lib / "Archive" / "Old" / "Gold")  # copie complète, plus profonde
    pack(lib / "Autre" / "Gold", extra="SL=20\n")  # un SET différent : pas un double
    (lib / "Telechargements" / "Gold copie" / ".DS_Store").write_bytes(b"finder")


def service(ctx: AppContext, trash: FakeTrash | None = None) -> FolderDuplicateService:
    return FolderDuplicateService(ctx.conn, ctx.clock, ctx.journal, trash)


def test_dossiers_identiques_trouves_et_seul_le_plus_haut(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    groups = service(ctx).find()
    assert len(groups) == 1  # les sous-dossiers « Presets » identiques ne sont pas listés
    group = groups[0]
    assert group.kept.rel_dir == "Robots/Gold"  # pas un dossier « copie » ni « old »
    assert sorted(c.rel_dir for c in group.extra) == [
        "Archive/Old/Gold",
        "Telechargements/Gold copie",
    ]
    assert group.files == 3  # le .DS_Store ne compte pas
    assert group.wasted == group.size * 2
    group.keep(group.extra[0].root_id, "Archive/Old/Gold")
    assert group.kept.rel_dir == "Archive/Old/Gold"


def test_dossier_avec_fichier_non_lu_jamais_propose(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    ctx.conn.execute(
        "UPDATE file_record SET hash_state = 'not_computed', content_id = NULL"
        " WHERE rel_path = 'Archive/Old/Gold/Gold.ex4'"
    )
    group = service(ctx).find()[0]
    assert "Archive/Old/Gold" not in [c.rel_dir for c in group.copies]


def test_dossiers_en_trop_a_la_corbeille_puis_remis(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    trash = FakeTrash(tmp_path / "Corbeille")
    folders = service(ctx, trash)
    group = folders.find()[0]
    result = folders.trash_copies(group.extra)
    assert result.folders == 2 and not result.refused
    assert result.files == 6
    assert not (lib / "Telechargements" / "Gold copie").exists()
    assert not (lib / "Archive" / "Old" / "Gold").exists()
    assert (lib / "Robots" / "Gold" / "Presets" / "Gold_H1.set").exists()  # gardé
    assert (lib / "Autre" / "Gold" / "Gold.mq4").exists()  # pas un double : intact
    assert service(ctx).find() == []
    # remise en place d'un fichier : son dossier retiré est recréé
    deletion = DeletionService(ctx.conn, ctx.clock, ctx.journal, trash)
    record = next(
        r for r in deletion.records() if r.original_path.endswith("Gold copie/Presets/Gold_H1.set")
    )
    deletion.put_back(record.id)
    restored = lib / "Telechargements" / "Gold copie" / "Presets" / "Gold_H1.set"
    assert restored.read_text(encoding="utf-8") == "Lots=0.1\nTP=50\n"


def test_dossier_refuse_si_fichier_inconnu_ou_change(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    trash = FakeTrash(tmp_path / "Corbeille")
    folders = service(ctx, trash)
    group = folders.find()[0]
    (lib / "Telechargements" / "Gold copie" / "Mon_reglage.set").write_text("x=1\n")
    (lib / "Archive" / "Old" / "Gold" / "Gold.ex4").unlink()
    result = folders.trash_copies(group.extra)
    assert result.folders == 0 and len(result.refused) == 2
    reasons = " ".join(why for _p, why in result.refused)
    assert "inconnu" in reasons and "changé" in reasons
    assert (lib / "Telechargements" / "Gold copie" / "Gold.mq4").exists()
    assert not trash.calls


def test_toutes_les_copies_en_trop_par_type(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    duplicates = DuplicateService(ctx.conn, ctx.clock, ctx.journal)
    every, protected = duplicates.surplus()
    sets, _ = duplicates.surplus("set")
    assert protected == 0
    assert len(sets) == 2  # 3 SET identiques : 1 gardé, 2 en trop
    assert len(every) > len(sets)
    trash = FakeTrash(tmp_path / "Corbeille")
    result = DeletionService(ctx.conn, ctx.clock, ctx.journal, trash).trash(
        [f for f, _s in every], "doublons"
    )
    assert result.trashed == len(every) and not result.refused
    assert duplicates.surplus() == ([], 0)
    # au moins un exemplaire de chaque contenu reste en place
    assert len(list(lib.rglob("Gold.mq4"))) == 1
    assert len(list(lib.rglob("Gold_H1.set"))) == 2  # deux contenus différents
    assert (lib / "Autre" / "Gold" / "Presets" / "Gold_H1.set").exists()
