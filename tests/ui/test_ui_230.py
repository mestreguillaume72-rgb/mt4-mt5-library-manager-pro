"""2.3 — Doublons : bilan clair, « Tout nettoyer » les copies en trop, dossiers en double."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from mtlm.ui.window import MainWindow
from tests.integration.test_folder_dups import build
from tests.integration.test_trash import FakeTrash
from tests.ui.conftest import FakeDialogs
from tests.ui.test_ui import click, wait_idle
from tests.ui.test_ui_140 import analysed

OLD = os.path.join("Old", "Gold")


def test_dossiers_en_double_puis_tout_nettoyer(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analysed(window, qtbot, dialogs, lib)
    window.app.ctx.trash = FakeTrash(tmp_path / "Corbeille")
    window.navigate("doublons")
    page: Any = window.pages["doublons"]
    page.refresh()
    assert "copie(s) en trop" in page.summary.text()
    # Dossiers en double : recherche, puis le dossier gardé change.
    click(window, qtbot, "doublons.chercher_dossiers")
    wait_idle(window, qtbot)
    assert page.folder_groups.rowCount() == 1
    assert "2 dossier(s) en trop" in page.folder_summary.text()
    page.folder_groups.selectRow(0)
    roles = [page.folder_copies.item(r, 1).text() for r in range(page.folder_copies.rowCount())]
    assert roles.count("GARDÉ (reste en place)") == 1 and len(roles) == 3
    old = next(
        r
        for r in range(page.folder_copies.rowCount())
        if page.folder_copies.item(r, 0).text().endswith(OLD)
    )
    page.folder_copies.selectRow(old)
    click(window, qtbot, "doublons.garder_dossier")
    assert page.folder_groups.item(0, 6).text().endswith(OLD)
    # Corbeille : refus, puis accepté.
    dialogs.confirm_answer = False
    click(window, qtbot, "doublons.nettoyer_dossiers")
    assert (lib / "Robots" / "Gold").exists()
    dialogs.confirm_answer = True
    click(window, qtbot, "doublons.nettoyer_dossiers")
    wait_idle(window, qtbot)
    assert dialogs.infos, (dialogs.errors, window.app.last_message)
    assert "2 dossier(s) mis à la Corbeille" in dialogs.infos[-1][1]
    assert (lib / "Archive" / "Old" / "Gold" / "Gold.mq4").exists()  # le dossier gardé
    assert not (lib / "Robots" / "Gold").exists()
    assert not (lib / "Telechargements" / "Gold copie").exists()
    assert page.folder_groups.rowCount() == 0
    # Tout nettoyer : les copies en trop qui restent (le robot identique dans « Autre »).
    click(window, qtbot, "doublons.nettoyer_tout")
    wait_idle(window, qtbot)
    assert "mise(s) à la Corbeille" in dialogs.infos[-1][1]
    assert len(list(lib.rglob("Gold.mq4"))) == 1
    click(window, qtbot, "doublons.nettoyer_tout")
    assert "Aucune copie en trop" in dialogs.infos[-1][1]
