"""2.0 — chaque action qui demande une sélection, essayée seule sur une bibliothèque neuve,
avec le résultat attendu."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from mtlm.ui.window import MainWindow
from tests.ui.conftest import FakeDialogs
from tests.ui.test_ui import click, wait_idle
from tests.ui.test_ui_parcours import _analysed, _errors, _select_some

#: action → texte attendu dans le dernier message (None : agit sans message).
ACTIONS: dict[str, str | None] = {
    "sets.corbeille": "mis à la Corbeille",
    "familles.corbeille": "mis à la Corbeille",
    "doublons.octets": "identique(s) octet par octet",
    "doublons.corbeille_groupe": "mis à la Corbeille",
    # Leur contenu n'existe nulle part ailleurs : la Corbeille refuse (sécurité).
    "archives.corbeille": "contient des fichiers absents du disque",
    "sources_mq.isoler": "copié(s) et vérifié(s)",
    "robots_isoles.isoler": "copié(s) et vérifié(s)",
    "indicateurs_isoles.isoler": "copié(s) et vérifié(s)",
}


def _run(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path, action: str
) -> Any:
    _analysed(window, qtbot, dialogs, tmp_path)
    destination = tmp_path / "Rangement"
    destination.mkdir()
    dialogs.directories.append(destination)
    dialogs.choices.append(["*"])
    dialogs.confirm_answer = True
    key = action.split(".")[0]
    window.navigate(key)
    page = window.pages[key]
    page.refresh()
    _select_some(page)
    click(window, qtbot, action)
    wait_idle(window, qtbot)
    return page


@pytest.mark.parametrize("action_id", list(ACTIONS))
def test_action_seule(
    action_id: str, window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    _run(window, qtbot, dialogs, tmp_path, action_id)
    assert _errors(dialogs) == []
    expected = ACTIONS[action_id]
    assert expected is not None
    assert dialogs.infos, action_id
    assert expected in dialogs.infos[-1][1], dialogs.infos[-1][1]


@pytest.mark.parametrize(
    ("action_id", "decision"), [("sets.accepter", "accepted"), ("sets.rejeter", "rejected")]
)
def test_decisions_enregistrees(
    action_id: str,
    decision: str,
    window: MainWindow,
    qtbot: object,
    dialogs: FakeDialogs,
    tmp_path: Path,
) -> None:
    _run(window, qtbot, dialogs, tmp_path, action_id)
    count = window.app.ctx.conn.execute(
        "SELECT count(*) FROM association WHERE user_decision = ?", (decision,)
    ).fetchone()[0]
    assert count >= 1
    assert _errors(dialogs) == []


def test_comparer_deux_set_choisis(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    _analysed(window, qtbot, dialogs, tmp_path)
    window.navigate("sets")
    page: Any = window.pages["sets"]
    page.placement.setCurrentIndex(0)  # tous les SET
    page.refresh()
    assert page.sets.rowCount() >= 2
    page.sets.clearSelection()
    page.sets.selectRow(0)
    from PySide6.QtCore import QItemSelectionModel

    model = page.sets.model()
    page.sets.selectionModel().select(
        model.index(1, 0),
        QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
    )
    click(window, qtbot, "sets.comparer")
    text = page.evidence.toPlainText()
    assert "A = SET n°" in text and "identique(s) sur" in text
    page.sets.clearSelection()
    click(window, qtbot, "sets.comparer")
    assert "Cliquez sur deux SET" in dialogs.infos[-1][1]
