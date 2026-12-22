"""2.6.2 — analyse inachevée signalée (jamais un tableau de bord « à zéro » sans
explication), doublons calculables à part, et changer de langue ne touche que la langue."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mtlm.core.i18n import language
from mtlm.ui.window import MainWindow
from tests.ui.conftest import FakeDialogs
from tests.ui.test_ui import build_library, click, wait_idle


def _analyse_sans_doublons(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, lib: Path
) -> None:
    dialogs.directories.append(lib)
    click(window, qtbot, "tableau.ajouter")
    page: Any = window.pages["analyse"]
    for key, check in page.checks.items():
        check.setChecked(key != "doublons")  # comme une analyse arrêtée avant la fin
    page.start_selected()
    wait_idle(window, qtbot)


def test_analyse_inachevee_puis_doublons_calcules(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    lib = tmp_path / "lib"
    build_library(lib)
    (lib / "Copies" / "Scalper.ex4").write_bytes(bytes(range(256)))
    _analyse_sans_doublons(window, qtbot, dialogs, lib)
    window.navigate("tableau")
    dash: Any = window.pages["tableau"]
    dash.refresh()
    assert "ne s'est pas terminée" in dash.summary.text()
    assert "inachevée" in dash.step_status[1].text()
    assert dash.values["files"].text() != "0"
    window.navigate("doublons")
    page: Any = window.pages["doublons"]
    page.refresh()
    assert page.groups.rowCount() == 0
    assert "Calculer les doublons maintenant" in page.summary.text()
    click(window, qtbot, "doublons.calculer")
    wait_idle(window, qtbot)
    page.refresh()
    assert page.groups.rowCount() == 2
    assert "groupe(s) de fichiers identiques" in page.summary.text()
    window.navigate("tableau")
    dash.refresh()
    assert "ne s'est pas terminée" not in dash.summary.text()
    assert dash.values["dup_groups"].text() == "2"


def test_langue_ne_touche_que_la_langue(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    lib = tmp_path / "lib"
    build_library(lib)
    dialogs.directories.append(lib)
    click(window, qtbot, "tableau.ajouter")
    click(window, qtbot, "tableau.analyser")
    wait_idle(window, qtbot)
    dash: Any = window.pages["tableau"]
    dash.refresh()
    before = {k: v.text() for k, v in dash.values.items()}
    window.navigate("parametres")
    settings: Any = window.pages["parametres"]
    settings.language.setCurrentIndex(settings.language.findData("en"))
    english: Any = window.rebuilt
    assert english is not None and language() == "en"
    english.app.wait_loads()
    english_dash: Any = english.pages["tableau"]
    english_dash.refresh()
    assert {k: v.text() for k, v in english_dash.values.items()} == before
    english.navigate("analyse")
    log = english.pages["analyse"].log.toPlainText()
    assert "Last analysis finished" in log  # pas un écran vide « jamais analysé »
    back: Any = english.pages["parametres"]
    back.language.setCurrentIndex(back.language.findData("fr"))
    assert language() == "fr"
    assert english.rebuilt.app.ctx is english.app.ctx  # même base, mêmes données


def test_langue_refusee_pendant_une_tache(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, monkeypatch: Any
) -> None:
    window.navigate("parametres")
    page: Any = window.pages["parametres"]
    monkeypatch.setattr(type(window.app), "busy", property(lambda _self: True))
    page.language.setCurrentIndex(page.language.findData("en"))
    assert window.rebuilt is None and language() == "fr"
    assert page.language.currentData() == "fr"
    assert any("Rien n'a été modifié" in text for _title, text in dialogs.infos)


def test_onglets_dossiers_en_trop_vides_et_risques(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    """2.7.0 : dossiers en trop et dossiers vides depuis l'écran Doublons ; fichiers à risque
    affichés dès l'ouverture après l'analyse."""
    from tests.integration.test_folder_dups import pack
    from tests.integration.test_trash import FakeTrash

    lib = tmp_path / "lib"
    pack(lib / "Robots" / "Gold")
    pack(lib / "Copies" / "Gold copie")
    (lib / "Robots" / "Gold" / "setup.exe").write_bytes(b"MZ" + b"\x00" * 64)
    (lib / "Vide" / "rien").mkdir(parents=True)
    dialogs.directories.append(lib)
    click(window, qtbot, "tableau.ajouter")
    click(window, qtbot, "tableau.analyser")
    wait_idle(window, qtbot)
    window.app.ctx.trash = FakeTrash(tmp_path / "Corbeille")
    window.navigate("risques")
    risks: Any = window.pages["risques"]
    risks.refresh()
    names = [risks.findings.item(r, 2).text() for r in range(risks.findings.rowCount())]
    assert "Robots/Gold/setup.exe" in names  # sans avoir cliqué sur « Rechercher »
    window.navigate("doublons")
    page: Any = window.pages["doublons"]
    click(window, qtbot, "doublons.chercher_en_trop")
    wait_idle(window, qtbot)
    assert [r.copy.rel_dir for r in page.redundant_results] == ["Copies"]
    click(window, qtbot, "doublons.tout_dossiers_en_trop")
    dialogs.confirm_answer = True
    click(window, qtbot, "doublons.corbeille_en_trop")
    wait_idle(window, qtbot)
    assert not (lib / "Copies").exists() and (lib / "Robots" / "Gold" / "Gold.ex4").exists()
    assert page.redundant_results == []
    click(window, qtbot, "doublons.chercher_vides")
    wait_idle(window, qtbot)
    assert [f.rel_dir for f in page.empty_results] == ["Vide"]
    click(window, qtbot, "doublons.tout_dossiers_vides")
    click(window, qtbot, "doublons.corbeille_vides")
    wait_idle(window, qtbot)
    assert not (lib / "Vide").exists()


def test_auto_diagnostic_reussi_avec_toutes_les_etapes(tmp_path: Path) -> None:
    """L'auto-diagnostic du .app (CI macOS) compte toutes les étapes de l'analyse : il
    échouait en 2.7.0 quand une étape a été ajoutée."""
    from mtlm.ui.main import autotest

    lib = tmp_path / "lib"
    build_library(lib)
    report = tmp_path / "rapport.txt"
    assert autotest(lib, report) == 0
    assert report.exists()


def test_bouton_dossiers_vides_et_selection_partout(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    """2.7.1 : accès direct aux dossiers vides depuis le tableau de bord (recherche
    automatique), « Tout sélectionner » dans Dossiers en double et Similaires."""
    lib = tmp_path / "lib"
    build_library(lib)
    (lib / "Vide").mkdir()
    dialogs.directories.append(lib)
    click(window, qtbot, "tableau.ajouter")
    click(window, qtbot, "tableau.analyser")
    wait_idle(window, qtbot)
    click(window, qtbot, "tableau.dossiers_vides")
    wait_idle(window, qtbot)
    page: Any = window.pages["doublons"]
    assert window.current_key() == "doublons"
    assert page.tabs.currentIndex() == page.TAB_EMPTY
    assert [f.rel_dir for f in page.empty_results] == ["Vide"]  # cherché tout seul
    page.show_tab(page.TAB_REDUNDANT)
    wait_idle(window, qtbot)
    assert page.redundant_summary.text() != "Pas encore cherché."
    for action in ("doublons.tout_dossiers_doubles", "doublons.aucun_dossiers_doubles"):
        click(window, qtbot, action)
    page.similar.setRowCount(2)
    click(window, qtbot, "doublons.tout_similaires")
    assert len(page.similar.selectionModel().selectedRows()) == 2
    click(window, qtbot, "doublons.aucun_similaires")
    assert page.similar.selectionModel().selectedRows() == []


def test_robots_isoles_vides_expliques_puis_calcules(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    """2.7.2 : « Robots isolés » vide après une analyse interrompue avant les familles :
    explication + bouton « Calculer les robots maintenant ». Un EX4 rangé à la main dans
    « Mes Robots » est reconnu comme robot."""
    lib = tmp_path / "lib"
    build_library(lib)
    robot = lib / "Mes Robots" / "Gold Scalper"
    robot.mkdir(parents=True)
    (robot / "Gold.ex4").write_bytes(b"\x00compiled-gold" * 40)
    dialogs.directories.append(lib)
    click(window, qtbot, "tableau.ajouter")
    page: Any = window.pages["analyse"]
    for key, check in page.checks.items():
        check.setChecked(key not in ("familles", "doublons", "risques"))
    page.start_selected()
    wait_idle(window, qtbot)
    for key in ("robots_isoles", "indicateurs_isoles"):
        window.navigate(key)
        qtbot.waitUntil(lambda: not window.app.loading(), timeout=60_000)  # type: ignore[attr-defined]
        iso: Any = window.pages[key]
        assert iso.tools.rowCount() == 0
        assert "ne s'est pas terminée" in iso.summary.text()
    window.navigate("robots_isoles")
    click(window, qtbot, "robots_isoles.calculer")
    wait_idle(window, qtbot)
    qtbot.waitUntil(lambda: not window.app.loading(), timeout=60_000)  # type: ignore[attr-defined]
    iso = window.pages["robots_isoles"]
    names = {iso.tools.item(r, 1).text() for r in range(iso.tools.rowCount())}
    assert {"Scalper", "Gold"} <= names, names
    assert "ne s'est pas terminée" not in iso.summary.text()


def test_archives_en_double_onglet(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    """2.7.3 : onglet « Archives en double » (cherché tout seul à l'ouverture), sélection et
    Corbeille ; l'archive la plus complète reste."""
    from tests.integration.test_archives_doubles import _library
    from tests.integration.test_trash import FakeTrash

    lib = tmp_path / "lib"
    _library(lib)
    dialogs.directories.append(lib)
    click(window, qtbot, "tableau.ajouter")
    click(window, qtbot, "tableau.analyser")
    wait_idle(window, qtbot)
    window.app.ctx.trash = FakeTrash(tmp_path / "Corbeille")
    window.navigate("archives")
    page: Any = window.pages["archives"]
    page.show_tab(page.TAB_DUPS)
    wait_idle(window, qtbot)
    assert page.dup_table.rowCount() == 3
    assert "3 archive(s) en trop" in page.dup_summary.text()
    page.dup_kind.setCurrentIndex(page.dup_kind.findData("incluse"))
    assert page.dup_table.rowCount() == 1
    page.dup_kind.setCurrentIndex(0)
    click(window, qtbot, "archives.tout_archives_doubles")
    dialogs.confirm_answer = True
    click(window, qtbot, "archives.corbeille_doubles")
    wait_idle(window, qtbot)
    assert sorted(p.name for p in lib.rglob("*.zip")) == ["Autre.zip", "Tout.zip"]
    assert page.dup_table.rowCount() == 0


def test_filtre_types_de_fichiers_et_mode_prudent(
    window: MainWindow, qtbot: object, dialogs: FakeDialogs, tmp_path: Path
) -> None:
    """2.7.6 : « Types de fichiers » cache les autres types (jamais pris par « Tout
    sélectionner ») ; « Prudent » garde les copies au nom différent."""
    from mtlm.ui.base import selected_values
    from tests.integration.test_doublons_276 import build
    from tests.integration.test_trash import FakeTrash

    lib = tmp_path / "lib"
    build(lib)
    dialogs.directories.append(lib)
    click(window, qtbot, "tableau.ajouter")
    click(window, qtbot, "tableau.analyser")
    wait_idle(window, qtbot)
    window.app.ctx.trash = FakeTrash(tmp_path / "Corbeille")
    window.navigate("doublons")
    page: Any = window.pages["doublons"]
    page.refresh()
    wait_idle(window, qtbot)
    assert page.groups.rowCount() == 2
    assert page.group_exts.available() == ["ex4", "dll"]
    page.group_exts.set_checked({"dll"})
    wait_idle(window, qtbot)
    assert page.groups.rowCount() == 1
    click(window, qtbot, "doublons.tout_groupes")
    assert len(selected_values(page.groups)) == 1
    page.group_exts.set_checked(None)
    wait_idle(window, qtbot)
    assert page.same_name.isChecked()
    dialogs.confirm_answer = True
    click(window, qtbot, "doublons.nettoyer_tout")
    wait_idle(window, qtbot)
    assert (lib / "GoldFX fix" / "GoldFX fix.ex4").exists()  # nom différent : gardé
    assert not (lib / "Copie" / "GoldFX.ex4").exists()
    assert (lib / "GoldFX" / "GoldFX.ex4").exists()


def test_filtre_cache_les_lignes_de_la_liste(qtbot: object) -> None:
    from mtlm.ui.base import fill_table, make_table, selected_values
    from mtlm.ui.extfilter import ExtFilter

    table = make_table(["N°", "Fichier"], multi=True)
    ext = ExtFilter(table, 1)
    fill_table(table, [(1, "a/Robot.ex4"), (2, "b/Lib.DLL"), (3, "c/notes"), (4, "d/x.rar")])
    assert ext.available() == ["ex4", "dll", "rar", ""]
    ext.set_checked({"ex4", "rar"})
    table.selectAll()
    assert selected_values(table) == ["1", "4"]
    assert table.isRowHidden(1) and table.isRowHidden(2)
    ext.set_checked(None)
    assert not any(table.isRowHidden(r) for r in range(4))
