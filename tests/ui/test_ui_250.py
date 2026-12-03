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
    dialogs.levels.append(("1", False))
    dialogs.choices.append(["move"])
    dialogs.directories.append(lib / "Tri")
    dialogs.texts.append("FTMO")
    dialogs.confirm_answer = True
    click(window, qtbot, "explorateur.rassembler")
    offered = dialogs.level_offers[-1]
    assert offered[0][1].startswith("Le fichier seul") and offered[0][2] == ["Gold Scalper.ex4"]
    assert "Tout le dossier « Gold Scalper » (3 fichier(s)" in offered[1][1]
    # le contenu de chaque choix se consulte (sous-dossiers compris)
    assert "Gold Scalper/Presets/Gold_H1.set" in offered[1][2]
    assert "Tout le dossier « Robot nouveau »" in offered[2][1]
    assert "Robot nouveau/Autre.mq4" in offered[2][2]
    wait_idle(window, qtbot)
    assert "3 fichier(s) déplacé(s)" in dialogs.infos[-1][1]
    assert (lib / "Tri" / "FTMO" / "Gold Scalper" / "Gold Scalper.ex4").exists()
    assert not (lib / "Robot nouveau" / "Gold Scalper").exists()
    click(window, qtbot, "explorateur.annuler_rassemblement")
    assert "3 fichier(s) remis" in dialogs.infos[-1][1]
    assert (lib / "Robot nouveau" / "Gold Scalper" / "Gold Scalper.ex4").exists()
    click(window, qtbot, "explorateur.annuler_rassemblement")
    assert "Aucun rassemblement" in dialogs.infos[-1][1]
    # annulé au choix du niveau : rien ne bouge
    page.table.clearSelection()
    page.table.selectRow(0)
    click(window, qtbot, "explorateur.rassembler")
    assert (lib / "Robot nouveau" / "Gold Scalper" / "Gold Scalper.ex4").exists()
    # consulter : dossier du fichier, puis dossier au-dessus
    click(window, qtbot, "explorateur.dossier_du_fichier")
    assert "Robot nouveau/Gold Scalper" in page.counter.text()
    assert page.table.rowCount() == 3  # sous-dossier « Presets » compris
    click(window, qtbot, "explorateur.dossier_parent")
    assert page.table.rowCount() == 4
    click(window, qtbot, "explorateur.dossier_parent")
    assert page.table.rowCount() >= 4
    click(window, qtbot, "explorateur.dossier_parent")
    assert "déjà en haut" in window.app.last_message


def test_fenetre_du_choix_montre_le_contenu(qtbot: object, monkeypatch: Any) -> None:
    from PySide6.QtWidgets import QDialog, QListWidget, QTreeWidget

    from mtlm.ui.base import QtDialogs

    seen: dict[str, Any] = {}

    def fake_exec(dialog: QDialog) -> int:
        choices: Any = dialog.findChild(QListWidget)
        tree: Any = dialog.findChild(QTreeWidget)
        seen["first"] = tree.topLevelItem(0).text(0)
        choices.setCurrentRow(1)  # clic sur le dossier : son contenu s'affiche
        top: Any = tree.topLevelItem(0)
        seen["folder"] = top.text(0)
        seen["children"] = sorted(top.child(i).text(0) for i in range(top.childCount()))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", fake_exec)
    answer = QtDialogs().choose_level(
        None,  # type: ignore[arg-type]
        "Jusqu'où remonter ?",
        "Test",
        [
            ("0", "Le fichier seul", ["Gold.ex4"]),
            ("1", "Tout le dossier", ["Gold/Gold.ex4", "Gold/Presets/H1.set"]),
        ],
        "Faire pareil",
    )
    assert answer == ("1", False)
    assert seen["first"] == "📄 Gold.ex4"
    assert seen["folder"] == "📁 Gold"
    assert seen["children"] == ["📁 Presets", "📄 Gold.ex4"]
