"""2.7.6 — un doublon = contenu identique (SHA-256) ; en mode prudent, une copie au nom
différent (« GoldFX fix » à côté de « GoldFX ») n'est jamais proposée ; tri par extension."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from mtlm.app.context import AppContext, open_app
from mtlm.app.duplicates import DuplicateService
from mtlm.app.redundant_dirs import RedundantFolderService
from mtlm.core.clock import FixedClock
from mtlm.core.paths import AppPaths
from tests.integration.test_quarantine_organize import analyse


@pytest.fixture
def ctx(paths: AppPaths, clock: FixedClock) -> Iterator[AppContext]:
    with open_app(paths, clock) as context:
        yield context


def build(lib: Path) -> None:
    compiled = b"\x00GoldFX\x00" * 40
    (lib / "GoldFX").mkdir(parents=True)
    (lib / "GoldFX" / "GoldFX.ex4").write_bytes(compiled)
    (lib / "GoldFX fix").mkdir()
    (lib / "GoldFX fix" / "GoldFX fix.ex4").write_bytes(compiled)  # renommé, même contenu
    (lib / "Copie").mkdir()
    (lib / "Copie" / "GoldFX.ex4").write_bytes(compiled)  # même nom, même contenu
    (lib / "Copie" / "Lib.dll").write_bytes(b"MZ-dll" * 50)
    (lib / "GoldFX" / "Lib.dll").write_bytes(b"MZ-dll" * 50)
    (lib / "GoldFX" / "Proche.ex4").write_bytes(compiled[:-1] + b"!")  # PAS un doublon


def test_nom_different_jamais_propose_en_mode_prudent(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    service = DuplicateService(ctx.conn, ctx.clock, ctx.journal)
    names = {int(i): str(n) for i, n in ctx.conn.execute("SELECT id, rel_path FROM file_record")}
    every, _ = service.surplus()
    careful, _ = service.surplus(same_name=True)
    assert sorted(names[f] for f, _s in every) == [
        "Copie/GoldFX.ex4",
        "Copie/Lib.dll",
        "GoldFX fix/GoldFX fix.ex4",
    ]
    assert sorted(names[f] for f, _s in careful) == ["Copie/GoldFX.ex4", "Copie/Lib.dll"]
    assert {names[f] for f in service.renamed_copies()} == {"GoldFX fix/GoldFX fix.ex4"}
    # un fichier presque identique n'est jamais un doublon
    assert all("Proche" not in names[f] for f, _s in every)


def test_tri_par_extension(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    service = DuplicateService(ctx.conn, ctx.clock, ctx.journal)
    assert service.ext_counts() == {"ex4": 1, "dll": 1}
    dll, _ = service.surplus(exts={"dll"})
    assert len(dll) == 1
    assert service.surplus(exts=set()) == ([], 0)
    assert [g.ext for g in service.groups(exts={"ex4"})] == ["ex4"]
    assert service.totals(exts={"dll"})[:2] == (1, 1)


def test_dossier_en_trop_seulement_si_meme_nom(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analyse(ctx, lib)
    careful = {r.copy.rel_dir for r in RedundantFolderService(ctx.conn).find()}
    loose = {r.copy.rel_dir for r in RedundantFolderService(ctx.conn, same_name=False).find()}
    assert "GoldFX fix" not in careful
    assert "GoldFX fix" in loose
