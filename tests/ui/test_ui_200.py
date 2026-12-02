"""2.0 — thème « Dubaï 2050 » : effets animés légers, réglage « Animations », boutons qui
passent à la ligne au lieu d'être coupés."""

from __future__ import annotations

from pathlib import Path

import pytest

from mtlm.app.settings import SettingsService
from mtlm.core.clock import FixedClock
from mtlm.core.paths import AppPaths
from mtlm.ui import fx
from mtlm.ui.base import FlowLayout
from mtlm.ui.main import build_window
from tests.ui.conftest import FakeDialogs


@pytest.fixture
def animated(
    qtbot: object,
    paths: AppPaths,
    clock: FixedClock,
    dialogs: FakeDialogs,
    monkeypatch: pytest.MonkeyPatch,
) -> object:
    monkeypatch.setenv("MTLM_ANIMATIONS", "1")
    win = build_window(paths, dialogs, clock)
    qtbot.addWidget(win)  # type: ignore[attr-defined]
    win.show()
    yield win
    win.app.wait()
    win.app.ctx.close()
    fx.set_animations(False)


def test_effets_dessines_et_animes(animated: object, qtbot: object) -> None:
    win = animated
    sky = win.findChildren(fx.Skyline)  # type: ignore[attr-defined]
    lines = win.findChildren(fx.NeonLine)  # type: ignore[attr-defined]
    assert len(sky) == 1
    assert len(lines) == len(win.pages)  # type: ignore[attr-defined]
    assert win.findChildren(fx.Backdrop)  # type: ignore[attr-defined]
    start = fx.Animator.get().t
    qtbot.wait(400)  # type: ignore[attr-defined]
    assert fx.Animator.get().t > start  # l'horloge avance
    image = win.grab()  # type: ignore[attr-defined]
    assert not image.isNull()


def test_reglage_animations_enregistre_et_applique(animated: object, qtbot: object) -> None:
    win = animated
    page = win.pages["parametres"]  # type: ignore[attr-defined]
    assert page.animations.isChecked()
    page.animations.setChecked(False)
    assert not fx.animations_enabled()
    assert not fx.Animator.get()._timer.isActive()
    conn = win.app.ctx.conn  # type: ignore[attr-defined]
    assert SettingsService(conn, win.app.ctx.journal).animations() is False  # type: ignore[attr-defined]
    page.animations.setChecked(True)
    assert fx.animations_enabled()
    assert SettingsService(conn, win.app.ctx.journal).animations() is True  # type: ignore[attr-defined]


def test_animations_coupees_par_defaut_en_test(window: object) -> None:
    assert not fx.animations_enabled()


def test_boutons_passent_a_la_ligne(window: object, qtbot: object) -> None:
    win = window
    win.resize(1080, 700)  # type: ignore[attr-defined]
    win.navigate("sets")  # type: ignore[attr-defined]
    qtbot.wait(50)  # type: ignore[attr-defined]
    page = win.pages["sets"]  # type: ignore[attr-defined]
    rows = [item for item in page.findChildren(FlowLayout)]
    assert rows
    for row in rows:
        for index in range(row.count()):
            widget = row.itemAt(index).widget()
            if widget is not None and widget.isVisible():
                assert widget.width() >= widget.sizeHint().width()  # jamais écrasé


def test_icone_et_theme_sans_erreur(tmp_path: Path) -> None:
    from mtlm.ui.theme import PRO, icon_pixmap, stylesheet

    assert not icon_pixmap(64).isNull()
    sheet = stylesheet(PRO)
    assert "text-transform" not in sheet  # propriété inconnue de Qt
    assert PRO.accent.upper() == "#E9C46A"


def test_aide_a_jour_et_traduite() -> None:
    from mtlm.core.i18n import set_language
    from mtlm.ui.pages_actions import help_html

    french = help_html()
    assert "Mes dossiers" in french and "RAR, 7z" in french
    assert "Seules les archives ZIP" not in french  # ancien texte faux
    try:
        set_language("en")
        english = help_html()
        assert "Where to start?" in english and "Analyze everything" in english
        set_language("es")
        assert "¿Por dónde empezar?" in help_html()
    finally:
        set_language("fr")
