"""2.1 — plus d'or, plus de néon : chiffres qui défilent, logo hologramme, barre d'énergie,
transition entre écrans, spectacle au-dessus des tours. Tout reste juste et léger."""

from __future__ import annotations

import time

from PySide6.QtWidgets import QApplication, QLabel

from mtlm.ui import fx


def _run(seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)


def test_chiffre_qui_defile_garde_la_vraie_valeur(animated: object) -> None:
    win = animated
    label = win.pages["tableau"].values["files"]  # type: ignore[attr-defined]
    assert isinstance(label, fx.CountLabel)
    label.setText("0")
    label.setText("12 480")
    assert label.text() == "12 480"  # la valeur exacte, tout de suite
    _run(0.1)
    shown = QLabel.text(label)
    assert shown != "12 480" and shown.replace(" ", "").isdigit()  # en train de défiler
    _run(fx.COUNT_MS / 1000 + 0.3)
    assert QLabel.text(label) == "12 480"  # arrivé
    label.setText("—")  # pas un nombre : affiché tel quel
    assert QLabel.text(label) == "—"


def test_sans_animation_le_chiffre_est_immediat(animated: object) -> None:
    win = animated
    fx.set_animations(False)
    label = win.pages["tableau"].values["files"]  # type: ignore[attr-defined]
    label.setText("5")
    label.setText("900")
    assert QLabel.text(label) == "900"


def test_logo_barre_et_transition(animated: object) -> None:
    win = animated
    assert win.findChildren(fx.HoloLogo)  # type: ignore[attr-defined]
    bar = win.pages["analyse"].progress  # type: ignore[attr-defined]
    assert isinstance(bar, fx.EnergyBar)
    bar.setRange(0, 1)
    bar.setValue(0)
    assert not bar.wants_frame(0.0)  # au repos : aucun dessin
    bar.setRange(0, 0)
    assert bar.wants_frame(0.0)  # en attente : animée
    bar.setRange(0, 10)
    bar.setValue(4)
    assert bar.wants_frame(0.0)
    reveal = win._reveal  # type: ignore[attr-defined]
    win.navigate("analyse")  # type: ignore[attr-defined]
    assert reveal.isVisible()
    assert reveal.height() <= fx.Reveal.BAND  # bande fine : la page n'est pas redessinée
    _run(0.6)
    assert not reveal.isVisible()  # disparaît : aucun coût ensuite
    win.grab()  # type: ignore[attr-defined]


def test_spectacle_au_dessus_des_tours(animated: object) -> None:
    win = animated
    sky = win.findChildren(fx.Skyline)[0]  # type: ignore[attr-defined]
    animator = fx.Animator.get()
    for t in (0.5, 1.2, 2.0, 5.0, 23.5, 47.1):  # taxis, anneau de lumière, feu d'artifice
        animator.t = t
        sky.grab()
