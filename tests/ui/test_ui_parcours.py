"""2.0 — re-test de chaque bug signalé, sur une vraie petite bibliothèque, comme l'utilisateur :
analyse complète, puis **chaque bouton de chaque écran** avec des lignes choisies et « oui » à
chaque question. Aucune « Erreur inattendue », base intacte, fichiers d'origine jamais
modifiés (seuls ceux mis à la Corbeille, sur demande, disparaissent)."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import zipfile
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QPushButton, QTableWidget

from mtlm.ui.main import PAGES
from mtlm.ui.window import MainWindow
from tests.integration.test_trash import FakeTrash
from tests.support.archives import make_bad_crc, make_encrypted
from tests.ui.conftest import FakeDialogs
from tests.ui.test_ui import click, wait_idle


def _robot(name: str, inputs: list[str], indicator: bool = False) -> str:
    lines = [f"//+--- {name} ---+", '#property copyright "Test"', "#property strict"]
    if indicator:
        lines.append("#property indicator_chart_window")
    lines += [f"input double {n} = 1.5;" for n in inputs]
    if indicator:
        lines.append("int OnCalculate(const int total, const int prev, const int begin,")
        lines.append("                const double &price[]) { return total; }")
    else:
        lines += ["int OnInit() { return 0; }", "void OnTick() { OrderSend(Symbol(), 0); }"]
    return "\n".join(lines) + "\n"


def build_realistic_library(root: Path) -> None:
    """Les situations des bugs signalés, en petit."""
    experts = root / "MQL4" / "Experts"
    indicators = root / "MQL4" / "Indicators"
    presets = root / "MQL4" / "Presets"
    for folder in (experts, indicators, presets, root / "Vrac", root / "Copies"):
        folder.mkdir(parents=True)
    gold = ["GoldLots", "GoldRisk", "GoldHour", "GoldStop", "Lots", "MagicNumber"]
    (experts / "GoldPro.mq4").write_text(_robot("GoldPro", gold), encoding="utf-8")
    (root / "Copies" / "GoldPro.mq4").write_text(_robot("GoldPro", gold), encoding="utf-8")
    (experts / "GoldPro.ex4").write_bytes(b"EX4" + bytes(range(200)))
    (indicators / "Trend.mq4").write_text(
        _robot("Trend", ["Period", "Shift"], indicator=True), encoding="utf-8"
    )
    # SET en vrac (bug « quasiment aucun SET en vrac relié ») et SET rangé.
    (root / "Vrac" / "reglage_or.set").write_text(
        "GoldLots=0.1\nGoldRisk=2\nGoldHour=9\nGoldStop=30\n", encoding="utf-8"
    )
    (presets / "GoldPro_EURUSD.set").write_text("GoldLots=0.2\nGoldRisk=1\n", encoding="utf-8")
    # Robot seulement compilé, avec ses SET rangés à côté (paramètres appris des SET).
    night = root / "Robots" / "NightScalper"
    night.mkdir(parents=True)
    (night / "NightScalper.ex4").write_bytes(b"EX4" + bytes(range(150, 256)))
    (night / "NightScalper_1.set").write_text("NsA=1\nNsB=2\nNsC=3\n", encoding="utf-8")
    (root / "Vrac" / "nuit.set").write_text("NsA=4\nNsB=5\nNsC=6\n", encoding="utf-8")
    # Archives : normale (robot dedans), protégée par mot de passe, abîmée.
    with zipfile.ZipFile(root / "Pack.zip", "w") as z:
        z.writestr("Pack/MQL4/Experts/Breakout.mq4", _robot("Breakout", ["BoLevel", "Lots"]))
        z.writestr("Pack/MQL4/Presets/Breakout.set", "BoLevel=3\nLots=0.1\n")
    make_encrypted(root / "Secret.zip")
    make_bad_crc(root / "Abime.zip")
    (root / "Lisez-moi.txt").write_text("notes", encoding="utf-8")


def _fingerprints(root: Path) -> dict[str, str]:
    result = {}
    for base, _dirs, files in os.walk(root):
        for name in files:
            path = Path(base) / name
            result[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def _select_some(page: Any) -> None:
    for table in page.findChildren(QTableWidget):
        if table.rowCount():
            table.selectRow(0)
            if table.rowCount() > 1:
                table.selectRow(1)


def _analysed(window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path) -> Path:
    lib = tmp_path / "Backup Plus"
    build_realistic_library(lib)
    window.app.ctx.trash = FakeTrash(tmp_path / "Corbeille")
    dialogs.directories.append(lib)
    click(window, qtbot, "tableau.ajouter")
    click(window, qtbot, "tableau.analyser")
    wait_idle(window, qtbot)
    return lib


def _errors(dialogs: FakeDialogs) -> list[tuple[str, str]]:
    return [e for e in dialogs.errors if "inattendue" in e[1] or "Traceback" in e[1]]


def _check_database_and_files(
    window: MainWindow, lib: Path, before: dict[str, str], tmp_path: Path
) -> None:
    check = sqlite3.connect(window.app.ctx.paths.database)
    try:
        assert check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert check.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        check.close()
    after = _fingerprints(lib)
    trash = tmp_path / "Corbeille"
    trashed = _fingerprints(trash) if trash.exists() else {}
    for relative, digest in before.items():
        if relative in after:
            assert after[relative] == digest, f"fichier d'origine modifié : {relative}"
        else:
            assert digest in trashed.values(), f"fichier disparu sans Corbeille : {relative}"


def test_bugs_signales_analyse(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    """Empreintes sans erreur, robot modifié, SET en vrac reliés, archives, remise à zéro."""
    lib = _analysed(window, qtbot, dialogs, tmp_path)
    conn = window.app.ctx.conn

    def hash_errors() -> int:
        return int(
            conn.execute("SELECT count(*) FROM file_record WHERE hash_state = 'error'").fetchone()[
                0
            ]
        )

    assert hash_errors() == 0
    states = {str(r[0]) for r in conn.execute("SELECT status FROM archive_scan")}
    assert {"ok", "encrypted"} <= states  # archive protégée par mot de passe détectée
    # Robot modifié après l'analyse (1.9.3) : relu, sans erreur.
    robot = lib / "MQL4" / "Experts" / "GoldPro.mq4"
    robot.write_text(
        _robot("GoldPro", ["GoldLots", "GoldRisk", "GoldHour", "GoldStop", "Lots", "Extra"]),
        encoding="utf-8",
    )
    click(window, qtbot, "tableau.analyser")
    wait_idle(window, qtbot)
    assert hash_errors() == 0
    names = {
        str(r[0])
        for r in conn.execute(
            "SELECT i.name FROM mql_input i JOIN file_record f ON f.content_id = i.content_id"
            " WHERE f.rel_path = 'MQL4/Experts/GoldPro.mq4'"
        )
    }
    assert "Extra" in names  # la nouvelle version est bien celle analysée
    # SET en vrac reliés à leur robot (avec code source, ou EX4 seul appris de ses SET).
    linked = {
        Path(str(r[0])).name
        for r in conn.execute(
            "SELECT f.rel_path FROM association a JOIN file_record f ON f.id = a.set_file_id"
        )
    }
    assert {"reglage_or.set", "nuit.set"} <= linked
    # « Recommencer l'analyse à zéro » puis nouvelle analyse complète.
    before = _fingerprints(lib)
    window.navigate("analyse")
    dialogs.answers = [True, False]  # oui : effacer ; non : ne pas relancer tout de suite
    click(window, qtbot, "analyse.zero")
    wait_idle(window, qtbot)
    assert conn.execute("SELECT count(*) FROM association").fetchone()[0] == 0
    click(window, qtbot, "analyse.tout")
    wait_idle(window, qtbot)
    assert {"reglage_or.set", "nuit.set"} <= {
        Path(str(r[0])).name
        for r in conn.execute(
            "SELECT f.rel_path FROM association a JOIN file_record f ON f.id = a.set_file_id"
        )
    }
    assert _errors(dialogs) == []
    _check_database_and_files(window, lib, before, tmp_path)


@pytest.mark.parametrize("key", [page.key for page in PAGES])
def test_chaque_bouton_de_l_ecran_avec_donnees(
    key: str, window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    """Bibliothèque neuve analysée, puis chaque bouton de l'écran, lignes choisies, « oui »."""
    lib = _analysed(window, qtbot, dialogs, tmp_path)
    before = _fingerprints(lib)
    for index in range(30):
        destination = tmp_path / f"Rangement{index}"
        destination.mkdir()
        dialogs.directories.append(destination)
        dialogs.save_paths.append(tmp_path / f"export{index}.csv")
        dialogs.texts.append(f"Groupe {index}")
        dialogs.choices.append(["*"])
    dialogs.confirm_answer = True
    registry = window.app.registry.specs
    page = window.pages[key]
    clicked = 0
    for action_id, spec in list(registry.items()):
        if not action_id.startswith(f"{key}.") or spec.handler is None:
            continue
        button = window.findChild(QPushButton, action_id)
        if button is None or not button.isEnabled():
            continue
        window.navigate(key)
        page.refresh()
        _select_some(page)
        calls = spec.calls
        click(window, qtbot, action_id)
        wait_idle(window, qtbot)
        assert spec.calls == calls + 1, action_id
        clicked += 1
    assert _errors(dialogs) == [], key
    _check_database_and_files(window, lib, before, tmp_path)
    # L'écran se ré-affiche sans erreur après toutes ses actions.
    window.navigate("tableau")
    window.navigate(key)
    page.refresh()
    assert _errors(dialogs) == []
    if key not in ("detail", "aide", "parametres"):
        assert clicked >= 1, key
