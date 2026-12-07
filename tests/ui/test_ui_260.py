"""2.6 — très grande bibliothèque : longues listes remplies par paquets, écrans lourds lus en
arrière-plan (changer d'onglet ne fige plus la fenêtre) ; textes enregistrés en français
traduits à l'affichage."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from mtlm.core.i18n import set_language, tr_text
from mtlm.ui.base import FILL_NOW, fill_table, finish_fill, make_table, selected_values
from mtlm.ui.pages_analysis import detail_text
from mtlm.ui.window import MainWindow
from tests.integration.test_folder_dups import build
from tests.ui.conftest import FakeDialogs
from tests.ui.test_ui_140 import analysed


def _wait(condition: Any, seconds: float = 20.0) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "attente trop longue"
        QApplication.processEvents()
        time.sleep(0.01)


def test_longue_liste_remplie_par_paquets(qtbot: object) -> None:
    table = make_table(["N°", "Nom"], multi=True)
    rows = [(n, f"fichier {n}") for n in range(FILL_NOW * 5)]
    fill_table(table, rows)
    assert table.rowCount() == len(rows)  # le nombre est juste tout de suite
    first = table.item(0, 1)
    assert first is not None and first.text() == "fichier 0"
    assert table.item(len(rows) - 1, 0) is None  # le reste arrive ensuite
    _wait(lambda: table.item(len(rows) - 1, 0) is not None)
    last = table.item(len(rows) - 1, 1)
    assert last is not None and last.text() == f"fichier {len(rows) - 1}"
    # la sélection suit l'élément, même placé dans un paquet rempli plus tard
    table.clearSelection()
    table.selectRow(len(rows) - 2)
    fill_table(table, list(reversed(rows)))
    _wait(lambda: getattr(table, "_mtlm_fill", None) is None)
    assert selected_values(table) == [str(len(rows) - 2)]


def test_lecture_de_la_selection_termine_le_remplissage(qtbot: object) -> None:
    table = make_table(["N°", "Nom"], multi=True)
    rows = [(n, f"f{n}") for n in range(FILL_NOW * 4)]
    fill_table(table, rows)
    table.selectAll()
    assert len(selected_values(table)) == len(rows)  # aucune ligne oubliée
    fill_table(table, rows[:10])  # un nouveau remplissage remplace l'ancien
    finish_fill(table)
    assert table.rowCount() == 10


def test_ecrans_lourds_lus_en_arriere_plan(
    window: MainWindow,
    qtbot: object,
    dialogs: FakeDialogs,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lib = tmp_path / "lib"
    build(lib)
    analysed(window, qtbot, dialogs, lib)
    monkeypatch.delenv("MTLM_LECTURE_DIRECTE", raising=False)
    for key, table in (
        ("familles", "families"),
        ("doublons", "groups"),
        ("robots_isoles", "tools"),
        ("sources_mq", "sources"),
    ):
        page: Any = window.pages[key]
        fill_table(getattr(page, table), [])
        window.navigate(key)
        page.refresh()
        page.refresh()  # deux demandes : seule la dernière s'affiche
        shown = getattr(page, table)
        _wait(lambda shown=shown: shown.rowCount() > 0)
        window.app.wait_loads()
    board: Any = window.pages["tableau"]
    board.values["files"].setText("")
    window.navigate("tableau")
    board.refresh()
    _wait(lambda: board.values["files"].text() not in ("", "0"))
    window.app.wait_loads()
    assert not window.app.load_errors
    assert not window.app.loading()


def test_textes_enregistres_traduits_a_l_affichage() -> None:
    try:
        set_language("en")
        assert tr_text("même dossier") == "same folder"
        assert tr_text("pas un fichier ordinaire : non lu") == "not a regular file: not read"
        assert tr_text("entrée illisible : Bad CRC-32") == "unreadable entry: Bad CRC-32"
        assert tr_text("même arborescence « Robots »") == "same folder tree « Robots »"
        assert tr_text("même dossier ; créés ensemble") == "same folder; created together"
        assert tr_text("Gold.mq4") == "Gold.mq4"  # un nom n'est jamais traduit
        assert "in common: 3" in detail_text({"communs": 3, "exemples": ["Lots", "TP"]})
        set_language("fr")
        assert tr_text("même dossier") == "même dossier"
    finally:
        set_language("fr")
