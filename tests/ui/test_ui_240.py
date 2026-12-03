"""2.4 — Familles : voir le prix sur le Market MQL5 (navigateur, sur clic), indiquer le prix,
valeur du stock dans Familles et sur le tableau de bord."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mtlm.ui.window import MainWindow
from tests.integration.test_folder_dups import build
from tests.ui.conftest import FakeDialogs
from tests.ui.test_ui import click
from tests.ui.test_ui_140 import analysed


def test_prix_et_valeur_du_stock(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analysed(window, qtbot, dialogs, lib)
    assert not dialogs.urls  # l'analyse n'ouvre jamais internet
    window.navigate("familles")
    page: Any = window.pages["familles"]
    page.refresh()
    click(window, qtbot, "familles.prix")
    assert "une seule famille" in dialogs.infos[-1][1]
    row = next(
        r for r in range(page.families.rowCount()) if "Gold" in page.families.item(r, 1).text()
    )
    page.families.selectRow(row)
    click(window, qtbot, "familles.prix_market")
    assert dialogs.urls and "mql5.com" in dialogs.urls[-1] and "Gold" in dialogs.urls[-1]
    dialogs.texts.append("249,50 €")
    click(window, qtbot, "familles.prix")
    assert page.families.item(row, 7).text() == "249,50 €"
    assert "249,50 €" in page.stock.text() and "1 famille(s) avec un prix" in page.stock.text()
    window.navigate("tableau")
    board: Any = window.pages["tableau"]
    board.refresh()
    assert board.values["stock_value"].text() == "249,50 €"
    window.navigate("familles")
    page.families.selectRow(row)
    click(window, qtbot, "familles.retirer_prix")
    assert "—" in page.stock.text()
