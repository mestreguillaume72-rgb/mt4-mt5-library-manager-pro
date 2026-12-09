"""2.7.3 — archives en double : identiques, même contenu, contenue dans une plus grande.
Une archive est toujours gardée ; jamais deux archives copies l'une de l'autre parties."""

from __future__ import annotations

import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from mtlm.app.archive_dups import ArchiveDuplicateService
from mtlm.app.context import AppContext, open_app
from mtlm.core.clock import FixedClock
from mtlm.core.paths import AppPaths
from tests.integration.test_quarantine_organize import analyse
from tests.integration.test_trash import FakeTrash

GOLD = b"\x00compiled gold robot" * 50
TREND = b"\x00compiled trend indicator" * 40
SET = b"Lots=0.1\nTP=40\n"


@pytest.fixture
def ctx(paths: AppPaths, clock: FixedClock) -> Iterator[AppContext]:
    with open_app(paths, clock) as context:
        yield context


def _zip(path: Path, files: dict[str, bytes], level: int = zipfile.ZIP_DEFLATED) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=level) as archive:
        for name, data in files.items():
            archive.writestr(name, data)


def _library(lib: Path) -> None:
    _zip(lib / "Gold.zip", {"Gold.ex4": GOLD, "Gold.set": SET})
    # octet pour octet la même archive, ailleurs
    (lib / "Telechargements").mkdir(parents=True)
    (lib / "Telechargements" / "Gold (1).zip").write_bytes((lib / "Gold.zip").read_bytes())
    # même contenu, archive refaite (sans compression, autres noms dedans)
    _zip(
        lib / "Vieux" / "Gold-copie.zip", {"x/Robot.ex4": GOLD, "x/p.set": SET}, zipfile.ZIP_STORED
    )
    # contenue dans une plus grande
    _zip(lib / "Pack" / "Tout.zip", {"Gold.ex4": GOLD, "Gold.set": SET, "Trend.ex4": TREND})
    # une archive avec un fichier unique n'est jamais proposée
    _zip(lib / "Autre.zip", {"Gold.ex4": GOLD, "Unique.mq4": b"// seul exemplaire\n"})


def test_trois_cas_distingues(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    _library(lib)
    analyse(ctx, lib)
    groups = ArchiveDuplicateService(ctx.conn, ctx.clock, ctx.journal).groups()
    found = {(g.kind, g.keeper.rel_path): sorted(c.rel_path for c in g.copies) for g in groups}
    assert found == {
        ("identique", "Gold.zip"): ["Telechargements/Gold (1).zip"],
        ("meme_contenu", "Gold.zip"): ["Vieux/Gold-copie.zip"],
        ("incluse", "Pack/Tout.zip"): ["Gold.zip"],
    }
    # jamais l'archive gardée d'un groupe parmi ses propres copies
    for group in groups:
        assert group.keeper.file_id not in {c.file_id for c in group.copies}
    assert all("Autre.zip" not in c.rel_path for g in groups for c in g.copies)


def test_corbeille_garde_toujours_une_archive(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    _library(lib)
    analyse(ctx, lib)
    service = ArchiveDuplicateService(ctx.conn, ctx.clock, ctx.journal)
    every = [c.file_id for g in service.groups() for c in g.copies]
    trash = FakeTrash(tmp_path / "Corbeille")
    result = service.trash(every, trash)
    assert result.trashed == 3, result.refused
    left = sorted(p.relative_to(lib).as_posix() for p in lib.rglob("*.zip"))
    assert left == ["Autre.zip", "Pack/Tout.zip"]
    # Tout.zip contient bien tout ce qui est parti
    with zipfile.ZipFile(lib / "Pack" / "Tout.zip") as archive:
        assert archive.read("Gold.ex4") == GOLD and archive.read("Gold.set") == SET


def test_archive_gardee_modifiee_rien_ne_part(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    _library(lib)
    analyse(ctx, lib)
    service = ArchiveDuplicateService(ctx.conn, ctx.clock, ctx.journal)
    inside = next(g for g in service.groups() if g.kind == "incluse")
    _zip(lib / "Pack" / "Tout.zip", {"Autre.txt": b"tout a change"})
    result = service.trash([c.file_id for c in inside.copies], FakeTrash(tmp_path / "C"))
    assert result.trashed == 0
    assert (lib / "Gold.zip").exists()
    # l'archive gardée elle-même n'est jamais proposée à la Corbeille
    refused = service.trash([inside.keeper.file_id], FakeTrash(tmp_path / "C2"))
    assert refused.trashed == 0 and refused.refused
