"""2.2 — interface : relier un SET à un robot, le ranger avec lui (déplacement), annuler."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mtlm.ui.window import MainWindow
from tests.integration.test_moves import build
from tests.ui.conftest import FakeDialogs
from tests.ui.test_ui import click
from tests.ui.test_ui_140 import analysed


def test_relier_ranger_puis_annuler(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analysed(window, qtbot, dialogs, lib)
    window.navigate("sets")
    page: Any = window.pages["sets"]
    page.placement.setCurrentIndex(1)  # tous les SET
    page.refresh()
    page._select_set(
        window.app.ctx.conn.execute(
            "SELECT id FROM file_record WHERE rel_path = 'Vrac/Divers.set'"
        ).fetchone()[0]
    )
    # Relier : recherche « Autre », un seul robot coché.
    dialogs.texts.append("Autre")
    dialogs.choices.append(["*"])
    click(window, qtbot, "sets.relier")
    assert [label for _k, label in dialogs.offered[-1]] == ["Robots/Autre.mq4"]
    assert "Autre.mq4" in window.app.last_message
    # Ranger : deux choix cochés => refusé, rien ne bouge.
    dialogs.choices.append(["*"])
    click(window, qtbot, "sets.ranger")
    assert "un seul choix" in dialogs.infos[-1][1]
    assert (lib / "Vrac" / "Divers.set").exists()
    # Ranger dans le dossier du robot.
    dialogs.choices.append(["robot_folder"])
    dialogs.confirm_answer = True
    click(window, qtbot, "sets.ranger")
    assert "Vrac/Divers.set" in dialogs.confirms[-1]
    assert "1 fichier(s) déplacé(s)" in dialogs.infos[-1][1]
    assert (lib / "Robots" / "Divers.set").exists()
    assert not (lib / "Vrac" / "Divers.set").exists()
    # Annuler le rangement.
    click(window, qtbot, "sets.annuler_rangement")
    assert "1 fichier(s) remis" in dialogs.infos[-1][1]
    assert (lib / "Vrac" / "Divers.set").exists()
    click(window, qtbot, "sets.annuler_rangement")
    assert "Aucun rangement" in dialogs.infos[-1][1]
