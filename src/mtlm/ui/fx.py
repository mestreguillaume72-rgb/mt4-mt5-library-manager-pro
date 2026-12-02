"""Effets « vivants » du thème Dubaï 2050 (2.0).

Tout est dessiné par l'application (aucune image externe) et reste léger pour un vieil
ordinateur :

* :class:`Backdrop` — fond de nuit avec halos or et cyan, dessiné une fois par taille ;
* :class:`Skyline` — ligne d'horizon de tours futuristes (imaginaires) au bas de la barre
  latérale, fenêtres qui scintillent et lumière qui balaie la nuit ;
* :class:`NeonLine` — fine ligne lumineuse sous le titre de chaque écran, un reflet y passe ;
* :func:`breathe` — reflet doré qui passe sur les boutons principaux toutes les quelques
  secondes (rien n'est redessiné entre deux passages).

Une seule horloge (environ 9 images par seconde) anime ce qui est **visible** ; rien
n'est animé quand la fenêtre est cachée ou quand les animations sont coupées dans les
Paramètres (« Animations »).
"""

from __future__ import annotations

import math
import random
from typing import Any

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QWidget

GOLD = QColor("#E9C46A")
GOLD_LIGHT = QColor("#F7DC8F")
NEON = QColor("#2EE6FF")
NIGHT = QColor("#04060C")

FRAME_MS = 110  # ≈ 9 images par seconde : vivant sans charger le processeur


class Animator(QObject):
    """Horloge unique : fait avancer le temps et redessine les effets visibles."""

    _instance: Animator | None = None

    def __init__(self) -> None:
        super().__init__()
        self.enabled = True
        self.t = 0.0
        self._widgets: list[Any] = []
        self._timer = QTimer(self)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._tick)

    @classmethod
    def get(cls) -> Animator:
        if cls._instance is None:
            cls._instance = Animator()
        return cls._instance

    def register(self, widget: Any) -> None:
        self._widgets.append(widget)
        widget.destroyed.connect(lambda *_a, w=widget: self._forget(w))
        self._sync()

    def _forget(self, widget: Any) -> None:
        self._widgets = [w for w in self._widgets if w is not widget]

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        self._sync()
        for widget in list(self._widgets):
            widget.update()

    def _sync(self) -> None:
        wanted = self.enabled and bool(self._widgets)
        if wanted and not self._timer.isActive():
            self._timer.start()
        elif not wanted and self._timer.isActive():
            self._timer.stop()

    def _tick(self) -> None:
        self.t += FRAME_MS / 1000.0
        for widget in list(self._widgets):
            try:
                wants = getattr(widget, "wants_frame", None)
                if widget.isVisible() and (wants is None or wants(self.t)):
                    widget.update()
            except RuntimeError:  # objet Qt déjà détruit
                self._forget(widget)


def animations_enabled() -> bool:
    return Animator.get().enabled


def set_animations(enabled: bool) -> None:
    Animator.get().set_enabled(enabled)


SHINE_EVERY = 7.0  # secondes entre deux reflets
SHINE_FOR = 1.1  # durée d'un reflet


class _Shine(QWidget):
    """Reflet lumineux posé sur un bouton (ne capte pas la souris)."""

    def __init__(self, button: QWidget) -> None:
        super().__init__(button)
        self._button = button
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._phase = random.random() * SHINE_EVERY  # noqa: S311 (décor)
        self._was_on = False
        button.installEventFilter(self)
        self.setGeometry(button.rect())
        Animator.get().register(self)

    def eventFilter(self, watched: Any, event: Any) -> bool:
        if event.type() == event.Type.Resize:
            self.setGeometry(watched.rect())
        return False

    def _progress(self, t: float) -> float | None:
        local = (t + self._phase) % SHINE_EVERY
        return local / SHINE_FOR if local < SHINE_FOR else None

    def wants_frame(self, t: float) -> bool:
        on = self._progress(t) is not None and self._button.isEnabled()
        frame = on or self._was_on  # une dernière image pour effacer le reflet
        self._was_on = on
        return frame

    def paintEvent(self, _event: Any) -> None:
        animator = Animator.get()
        progress = self._progress(animator.t) if animator.enabled else None
        if progress is None or not self._button.isEnabled():
            return
        w, h = float(self.width()), float(self.height())
        x = -0.3 * w + progress * 1.6 * w
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        shine = QLinearGradient(x - h, 0, x + h, h)
        shine.setColorAt(0.0, QColor(255, 255, 255, 0))
        shine.setColorAt(0.5, QColor(255, 252, 235, 150))
        shine.setColorAt(1.0, QColor(255, 255, 255, 0))
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), 14, 14)
        p.setClipPath(clip)
        p.fillRect(QRectF(0, 0, w, h), shine)
        p.end()


def breathe(button: QWidget) -> None:
    """Halo doré fixe autour d'un bouton principal et reflet qui le traverse de temps en
    temps (2.0). Le halo est dessiné une fois : il ne coûte rien entre deux reflets."""
    effect = QGraphicsDropShadowEffect(button)
    effect.setOffset(0, 0)
    color = QColor(GOLD)
    color.setAlpha(120)
    effect.setColor(color)
    effect.setBlurRadius(26)
    button.setGraphicsEffect(effect)
    _Shine(button)


# ---------------------------------------------------------------------------------------------
class Backdrop(QWidget):
    """Fond de la zone de contenu : nuit profonde, halo doré en haut à droite, halo cyan en
    bas à gauche, fine trame d'étoiles. Dessiné une fois par taille (aucun coût ensuite)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._cache: QPixmap | None = None

    def resizeEvent(self, event: Any) -> None:
        self._cache = None
        super().resizeEvent(event)

    def _render(self) -> QPixmap:
        w, h = max(1, self.width()), max(1, self.height())
        pixmap = QPixmap(w, h)
        pixmap.fill(NIGHT)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for cx, cy, radius, color, alpha in (
            (w * 0.92, -h * 0.05, max(w, h) * 0.55, GOLD, 34),
            (w * 0.05, h * 1.05, max(w, h) * 0.55, NEON, 22),
            (w * 0.55, h * 0.45, max(w, h) * 0.45, QColor("#3B2A7A"), 14),
        ):
            halo = QRadialGradient(cx, cy, radius)
            c = QColor(color)
            c.setAlpha(alpha)
            halo.setColorAt(0.0, c)
            c2 = QColor(color)
            c2.setAlpha(0)
            halo.setColorAt(1.0, c2)
            p.setBrush(halo)
            p.drawRect(0, 0, w, h)
        # Grille de perspective lumineuse au bas de l'écran (sol « 2050 »).
        horizon = h * 0.78
        grid = QPen(QColor(233, 196, 106, 18), 1.0)
        p.setPen(grid)
        vanish = QPointF(w * 0.55, horizon - h * 0.25)
        for k in range(-14, 15):
            p.drawLine(vanish, QPointF(w * 0.55 + k * w * 0.11, h))
        y, step = horizon, 6.0
        while y < h:
            p.drawLine(QPointF(0, y), QPointF(w, y))
            step *= 1.35
            y += step
        fade = QLinearGradient(0, horizon - h * 0.25, 0, horizon + 30)
        fade.setColorAt(0.0, NIGHT)
        c = QColor(NIGHT)
        c.setAlpha(0)
        fade.setColorAt(1.0, c)
        p.fillRect(QRectF(0, horizon - h * 0.25, w, h * 0.25 + 30), fade)
        p.setPen(Qt.PenStyle.NoPen)
        rng = random.Random(2050)  # noqa: S311 (décor)
        for _ in range(int(w * h / 9000)):
            star = QColor(255, 246, 224, rng.randint(18, 70))
            p.setBrush(star)
            size = rng.choice((1.0, 1.0, 1.4))
            p.drawEllipse(QPointF(rng.uniform(0, w), rng.uniform(0, h * 0.7)), size, size)
        p.end()
        return pixmap

    def paintEvent(self, _event: Any) -> None:
        if self._cache is None or self._cache.size() != self.size():
            self._cache = self._render()
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._cache)
        painter.end()


# ---------------------------------------------------------------------------------------------
#: Tours imaginaires : (position x 0–1, largeur 0–1, hauteur 0–1, forme).
_TOWERS = [
    (0.02, 0.07, 0.34, "bloc"),
    (0.10, 0.06, 0.48, "biseau"),
    (0.17, 0.08, 0.40, "bloc"),
    (0.26, 0.05, 0.62, "fleche"),
    (0.32, 0.09, 0.52, "voile"),
    (0.43, 0.06, 1.00, "aiguille"),  # la grande tour, au centre
    (0.51, 0.08, 0.58, "biseau"),
    (0.60, 0.05, 0.44, "bloc"),
    (0.66, 0.10, 0.70, "torsade"),
    (0.77, 0.06, 0.50, "fleche"),
    (0.84, 0.08, 0.38, "bloc"),
    (0.92, 0.07, 0.30, "biseau"),
]


def _tower_path(x: float, base: float, width: float, height: float, shape: str) -> QPainterPath:
    path = QPainterPath()
    top = base - height
    if shape == "aiguille":
        mid = x + width / 2
        path.moveTo(x, base)
        path.lineTo(x + width * 0.18, top + height * 0.55)
        path.lineTo(x + width * 0.32, top + height * 0.30)
        path.lineTo(x + width * 0.42, top + height * 0.12)
        path.lineTo(mid, top)
        path.lineTo(x + width * 0.58, top + height * 0.12)
        path.lineTo(x + width * 0.68, top + height * 0.30)
        path.lineTo(x + width * 0.82, top + height * 0.55)
        path.lineTo(x + width, base)
    elif shape == "voile":
        path.moveTo(x, base)
        path.lineTo(x, top + height * 0.05)
        path.quadTo(x + width * 1.1, top + height * 0.25, x + width, base)
    elif shape == "fleche":
        path.moveTo(x, base)
        path.lineTo(x, top + height * 0.18)
        path.lineTo(x + width / 2, top)
        path.lineTo(x + width, top + height * 0.18)
        path.lineTo(x + width, base)
    elif shape == "biseau":
        path.moveTo(x, base)
        path.lineTo(x, top + height * 0.12)
        path.lineTo(x + width, top)
        path.lineTo(x + width, base)
    elif shape == "torsade":
        path.moveTo(x, base)
        path.cubicTo(
            x - width * 0.1,
            top + height * 0.6,
            x + width * 0.3,
            top + height * 0.3,
            x + width * 0.45,
            top,
        )
        path.cubicTo(
            x + width * 0.7,
            top + height * 0.3,
            x + width * 1.1,
            top + height * 0.6,
            x + width,
            base,
        )
    else:
        path.addRect(QRectF(x, top, width, height))
    path.closeSubpath()
    return path


class Skyline(QWidget):
    """Ligne d'horizon futuriste au bas de la barre latérale (animée)."""

    def __init__(self, parent: QWidget | None = None, height: int = 110) -> None:
        super().__init__(parent)
        self.setFixedHeight(height)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        rng = random.Random(7)  # noqa: S311 (décor)
        self._windows: list[tuple[float, float, float]] = [
            (rng.random(), rng.random(), rng.random() * math.tau) for _ in range(140)
        ]
        Animator.get().register(self)

    def paintEvent(self, _event: Any) -> None:
        w, h = float(self.width()), float(self.height())
        t = Animator.get().t
        live = Animator.get().enabled
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        base = h * 0.80  # ligne d'eau : les tours s'y reflètent en dessous
        tall = base - 6
        # Lueur d'horizon derrière les tours.
        glow = QLinearGradient(0, base - h * 0.55, 0, base)
        glow.setColorAt(0.0, QColor(233, 196, 106, 0))
        glow.setColorAt(1.0, QColor(233, 196, 106, 55))
        p.fillRect(QRectF(0, base - h * 0.55, w, h * 0.55), glow)
        # Arrière-plan : tours lointaines, plus sombres et plus basses.
        p.setPen(Qt.PenStyle.NoPen)
        far = QColor(20, 28, 48, 200)
        for x, width, height, shape in _TOWERS:
            path = _tower_path((x + 0.035) * w, base, width * w * 0.8, height * tall * 0.55, shape)
            p.setBrush(far)
            p.drawPath(path)
        towers = []
        for x, width, height, shape in _TOWERS:
            path = _tower_path(x * w, base, width * w, height * tall, shape)
            towers.append((x * w, width * w, height * tall, path))
        body = QLinearGradient(0, base - tall, 0, base)
        body.setColorAt(0.0, QColor("#1B2642"))
        body.setColorAt(1.0, QColor("#060A14"))
        edge = QLinearGradient(0, base - tall, 0, base)
        edge.setColorAt(0.0, QColor(247, 220, 143, 230))
        edge.setColorAt(0.7, QColor(233, 196, 106, 60))
        edge.setColorAt(1.0, QColor(233, 196, 106, 0))
        outline = QPen(edge, 1.0)
        for _x, _width, _height, path in towers:
            p.setBrush(body)
            p.setPen(outline)
            p.drawPath(path)
        # Fenêtres qui scintillent (dans les tours).
        p.setPen(Qt.PenStyle.NoPen)
        for i, (u, v, phase) in enumerate(self._windows):
            tx, tw, th, path = towers[i % len(towers)]
            point = QPointF(tx + tw * (0.2 + 0.6 * u), base - th * (0.06 + 0.8 * v))
            if not path.contains(point):
                continue
            level = 0.5 + 0.5 * math.sin(t * 1.6 + phase) if live else 0.6
            color = QColor(NEON if i % 5 == 0 else GOLD_LIGHT)
            color.setAlpha(int(40 + 190 * level * level))
            p.setBrush(color)
            p.drawRect(QRectF(point.x(), point.y(), 1.5, 1.5))
        # Balise au sommet de la grande tour.
        spire_x, spire_w, spire_h, _path = towers[5]
        top = QPointF(spire_x + spire_w / 2, base - spire_h - 1)
        pulse = abs(math.sin(t * 2.0)) if live else 0.7
        halo = QRadialGradient(top, 7)
        halo.setColorAt(0.0, QColor(255, 77, 109, int(160 * pulse)))
        halo.setColorAt(1.0, QColor(255, 77, 109, 0))
        p.setBrush(halo)
        p.drawEllipse(top, 7, 7)
        p.setBrush(QColor(255, 120, 140, int(120 + 135 * pulse)))
        p.drawEllipse(top, 1.6, 1.6)
        # Faisceau lumineux qui balaie la nuit.
        if live:
            angle = math.sin(t * 0.35) * 0.9
            tip = QPointF(top.x() + math.sin(angle) * h * 2.2, top.y() - h * 1.6)
            beam = QLinearGradient(top, tip)
            beam.setColorAt(0.0, QColor(46, 230, 255, 90))
            beam.setColorAt(1.0, QColor(46, 230, 255, 0))
            p.setPen(QPen(beam, 2.0))
            p.drawLine(top, tip)
        # Reflet dans l'eau : les tours inversées, de plus en plus effacées, qui ondulent.
        p.save()
        p.setClipRect(QRectF(0, base, w, h - base))
        p.translate(0, 2 * base)
        p.scale(1, -1)
        p.setOpacity(0.45)
        for _x, _width, _height, path in towers:
            p.setBrush(body)
            p.setPen(outline)
            p.drawPath(path)
        p.restore()
        fade = QLinearGradient(0, base, 0, h)
        fade.setColorAt(0.0, QColor(3, 5, 10, 30))
        fade.setColorAt(1.0, QColor(3, 5, 10, 255))
        p.fillRect(QRectF(0, base, w, h - base), fade)
        p.setPen(QPen(QColor(233, 196, 106, 90), 1.0))
        for k in range(4):
            y = base + 4 + k * 5
            shift = math.sin(t * 1.2 + k) * 8 if live else 0
            p.drawLine(QPointF(w * 0.2 + shift, y), QPointF(w * 0.8 - shift, y))
        # Ligne d'eau dorée.
        water = QLinearGradient(0, 0, w, 0)
        water.setColorAt(0.0, QColor(233, 196, 106, 0))
        water.setColorAt(0.5, QColor(247, 220, 143, 200))
        water.setColorAt(1.0, QColor(233, 196, 106, 0))
        p.setPen(QPen(water, 1.0))
        p.drawLine(QPointF(0, base), QPointF(w, base))
        p.end()


class NeonLine(QWidget):
    """Fine ligne or → cyan sous un titre ; un reflet lumineux la parcourt."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(3)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        Animator.get().register(self)

    def paintEvent(self, _event: Any) -> None:
        w, h = float(self.width()), float(self.height())
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        line = QLinearGradient(0, 0, w, 0)
        line.setColorAt(0.0, QColor(233, 196, 106, 200))
        line.setColorAt(0.35, QColor(46, 230, 255, 120))
        line.setColorAt(1.0, QColor(46, 230, 255, 0))
        p.fillRect(QRectF(0, h / 2 - 0.5, w, 1.0), line)
        if Animator.get().enabled:
            x = (Animator.get().t * 0.18 % 1.3 - 0.15) * w
            shine = QLinearGradient(x - 60, 0, x + 60, 0)
            shine.setColorAt(0.0, QColor(255, 246, 224, 0))
            shine.setColorAt(0.5, QColor(255, 246, 224, 230))
            shine.setColorAt(1.0, QColor(255, 246, 224, 0))
            p.fillRect(QRectF(x - 60, 0, 120, h), shine)
        p.end()
