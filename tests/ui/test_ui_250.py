"""2.5 — Explorer : rassembler dans un nouveau dossier, en choisissant jusqu'où remonter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mtlm.ui.window import MainWindow
from tests.integration.test_gather import build
from tests.ui.conftest import FakeDialogs
from tests.ui.test_ui import click, wait_idle
from tests.ui.test_ui_140 import analysed


def test_rassembler_le_dossier_au_dessus_puis_annuler(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analysed(window, qtbot, dialogs, lib)
    window.navigate("explorateur")
    page: Any = window.pages["explorateur"]
    click(window, qtbot, "explorateur.rassembler")
    assert "Cliquez d'abord" in dialogs.infos[-1][1]
    page.text.setText("gold scalper")
    page.ext.setText("ex4")
    click(window, qtbot, "explorateur.rechercher")
    assert page.table.rowCount() == 1
    page.table.selectRow(0)
    # niveau 1 = tout le dossier « Gold Scalper » ; puis où, quel nom, déplacer
    dialogs.choices += [["1"], ["move"]]
    dialogs.directories.append(lib / "Tri")
    dialogs.texts.append("FTMO")
    dialogs.confirm_answer = True
    click(window, qtbot, "explorateur.rassembler")
    offered = [label for _k, label in dialogs.offered[-2]]
    assert offered[0].startswith("Le fichier seul")
    assert "Tout le dossier « Gold Scalper » (3 fichier(s)" in offered[1]
    assert "Tout le dossier « Robot nouveau »" in offered[2]
    wait_idle(window, qtbot)
    assert "3 fichier(s) déplacé(s)" in dialogs.infos[-1][1]
    assert (lib / "Tri" / "FTMO" / "Gold Scalper" / "Gold Scalper.ex4").exists()
    assert not (lib / "Robot nouveau" / "Gold Scalper").exists()
    click(window, qtbot, "explorateur.annuler_rassemblement")
    assert "3 fichier(s) remis" in dialogs.infos[-1][1]
    assert (lib / "Robot nouveau" / "Gold Scalper" / "Gold Scalper.ex4").exists()
    click(window, qtbot, "explorateur.annuler_rassemblement")
    assert "Aucun rassemblement" in dialogs.infos[-1][1]
    # deux choix cochés : refusé, rien ne bouge
    page.table.clearSelection()
    page.table.selectRow(0)
    dialogs.choices.append(["0", "1"])
    click(window, qtbot, "explorateur.rassembler")
    assert "un seul choix" in dialogs.infos[-1][1]
