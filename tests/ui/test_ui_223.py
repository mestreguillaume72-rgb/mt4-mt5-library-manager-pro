"""2.2.3 — Explorer : la recherche porte sur le NOM des fichiers ; les dossiers dont le nom
correspond sont listés à part, avec ce qu'ils contiennent."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mtlm.ui.window import MainWindow
from tests.integration.test_moves import ROBOT
from tests.ui.conftest import FakeDialogs
from tests.ui.test_ui import click
from tests.ui.test_ui_140 import analysed


def build(root: Path) -> None:
    (root / "FTMO" / "Presets").mkdir(parents=True)
    (root / "FTMO" / "Gold Robot.mq4").write_text(ROBOT, encoding="utf-8")
    (root / "FTMO" / "Presets" / "Gold.set").write_text("Lots=0.1\n", encoding="utf-8")
    (root / "Robots").mkdir()
    (root / "Robots" / "FTMO_Scalper.mq4").write_text(ROBOT + "//2\n", encoding="utf-8")
    (root / "Robots" / "Gold Robot.mq4").write_text(ROBOT + "//3\n", encoding="utf-8")
    (root / "Archives").mkdir()
    (root / "Archives" / "Défi ftmo.zip").write_bytes(b"PK\x05\x06" + bytes(18))


def names(table: Any, column: int) -> list[str]:
    return sorted(table.item(r, column).text() for r in range(table.rowCount()))


def test_recherche_par_nom_de_fichier_et_dossiers_a_part(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analysed(window, qtbot, dialogs, lib)
    window.navigate("explorateur")
    page: Any = window.pages["explorateur"]
    page.text.setText("ftmo")
    click(window, qtbot, "explorateur.rechercher")
    # Seuls les fichiers dont le NOM contient « ftmo » (accents ignorés) ; pas le robot Gold
    # rangé dans le dossier FTMO.
    assert names(page.table, 1) == ["Défi ftmo.zip", "FTMO_Scalper.mq4"]
    # Le dossier FTMO est listé à part, avec son contenu.
    assert page.folders.isVisible()
    assert names(page.folders, 0) == ["FTMO"]
    content = page.folders.item(0, 1).text()
    assert "1 robot(s)" in content and "1 SET" in content
    assert page.folders.item(0, 2).text() == "2"
    # Double-clic (bouton) : les fichiers de ce dossier.
    page.folders.selectRow(0)
    click(window, qtbot, "explorateur.ouvrir_dossier")
    assert names(page.table, 1) == ["Gold Robot.mq4", "Gold.set"]
    assert "FTMO" in page.counter.text()
    click(window, qtbot, "explorateur.tous_dossiers")
    assert names(page.table, 1) == ["Défi ftmo.zip", "FTMO_Scalper.mq4"]
