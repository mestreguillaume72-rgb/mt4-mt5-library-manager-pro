"""2.2.2 — la sélection suit les lignes ; doublons avec nom et type ; filtre par type."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mtlm.ui.base import fill_table, make_table, selected_values
from mtlm.ui.window import MainWindow
from tests.ui.conftest import FakeDialogs
from tests.ui.test_ui import build_library
from tests.ui.test_ui_140 import analysed


def test_la_selection_suit_la_ligne_et_non_sa_place(qtbot: object) -> None:
    table = make_table(["N°", "Nom"], multi=True)
    qtbot.addWidget(table)  # type: ignore[attr-defined]
    fill_table(table, [(1, "A"), (2, "B"), (3, "C")])
    table.selectRow(0)
    assert selected_values(table) == ["1"]
    fill_table(table, [(2, "B"), (1, "A")])  # nouvel ordre
    assert selected_values(table) == ["1"]
    fill_table(table, [(2, "B"), (3, "C")])  # la ligne choisie a disparu
    assert selected_values(table) == []  # rien d'autre n'est sélectionné à sa place


def test_doublons_nom_type_et_filtre(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    lib = tmp_path / "lib"
    build_library(lib)
    analysed(window, qtbot, dialogs, lib)
    window.navigate("doublons")
    page: Any = window.pages["doublons"]
    page.refresh()
    rows = [
        (page.groups.item(r, 1).text(), page.groups.item(r, 2).text())
        for r in range(page.groups.rowCount())
    ]
    assert ("Scalper.mq4", "robot") in rows
    page.group_kind.setCurrentIndex(page.group_kind.findData("set"))
    assert all(page.groups.item(r, 2).text() == "SET" for r in range(page.groups.rowCount()))
    page.group_kind.setCurrentIndex(page.group_kind.findData("ea"))
    assert page.groups.rowCount() >= 1
    assert all(page.groups.item(r, 2).text() == "robot" for r in range(page.groups.rowCount()))
