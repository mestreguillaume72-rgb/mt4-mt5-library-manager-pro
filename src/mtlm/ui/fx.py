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

from PySide6.QtCore import (
    QEasingCurve,
    QObject,
    QPointF,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QGraphicsDropShadowEffect,
    QLabel,
    QProgressBar,
    QWidget,
)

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
        if live:
            self._sky_show(p, t, w, base, towers[5])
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

    @staticmethod
    def _sky_show(
        p: QPainter, t: float, w: float, base: float, spire: tuple[float, float, float, Any]
    ) -> None:
        """2.1 : taxis volants, anneau de lumière qui monte la grande tour, feu d'artifice."""
        p.setPen(Qt.PenStyle.NoPen)
        # Taxis volants : petits points lumineux suivis d'une traînée, à deux altitudes.
        for lane, (speed, height, color) in enumerate(
            ((0.06, 0.30, NEON), (-0.045, 0.45, GOLD_LIGHT), (0.035, 0.18, QColor("#FF4D6D")))
        ):
            u = (t * speed + lane * 0.37) % 1.0
            x = u * (w + 40) - 20 if speed > 0 else w + 20 - u * (w + 40)
            y = base * height + math.sin(t * 0.8 + lane) * 2
            trail = QLinearGradient(x, y, x - 18 if speed > 0 else x + 18, y)
            head = QColor(color)
            head.setAlpha(200)
            tail = QColor(color)
            tail.setAlpha(0)
            trail.setColorAt(0.0, head)
            trail.setColorAt(1.0, tail)
            left = min(x, x - 18 if speed > 0 else x + 18)
            p.fillRect(QRectF(left, y - 0.6, 18, 1.2), trail)
            p.setBrush(QColor(255, 255, 255, 220))
            p.drawEllipse(QPointF(x, y), 1.1, 1.1)
        # Anneau de lumière qui monte le long de la grande tour, toutes les 6 s.
        spire_x, spire_w, spire_h, spire_path = spire
        rise = (t % 6.0) / 2.2
        if rise < 1.0:
            y = base - rise * spire_h
            band = QLinearGradient(0, y - 6, 0, y + 6)
            band.setColorAt(0.0, QColor(247, 220, 143, 0))
            band.setColorAt(0.5, QColor(247, 220, 143, int(200 * (1.0 - rise * 0.6))))
            band.setColorAt(1.0, QColor(247, 220, 143, 0))
            p.save()
            p.setClipPath(spire_path)
            p.fillRect(QRectF(spire_x, y - 6, spire_w, 12), band)
            p.restore()
        # Feu d'artifice doré, de temps en temps (toutes les 23 s, pendant 2,4 s).
        cycle, local = divmod(t, 23.0)
        if local < 2.4:
            rng = random.Random(int(cycle))  # noqa: S311 (décor)
            centre = QPointF(w * rng.uniform(0.2, 0.8), base * rng.uniform(0.15, 0.35))
            grow = min(1.0, local / 0.9)
            alpha = max(0.0, 1.0 - local / 2.4)
            colors = (GOLD_LIGHT, NEON, GOLD)
            for k in range(18):
                angle = k * math.tau / 18 + cycle
                reach = (10 + rng.uniform(0, 6)) * grow
                drop = local * local * 2.0  # les étincelles retombent
                spark = QPointF(
                    centre.x() + math.cos(angle) * reach,
                    centre.y() + math.sin(angle) * reach + drop,
                )
                color = QColor(colors[k % 3])
                color.setAlpha(int(230 * alpha))
                p.setBrush(color)
                p.drawEllipse(spark, 1.1, 1.1)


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


# --- 2.1 : plus d'or, plus de néon ------------------------------------------------------------
COUNT_MS = 650  # durée du défilement d'un chiffre


class CountLabel(QLabel):
    """Chiffre qui défile jusqu'à sa nouvelle valeur (« 0 → 12 480 »). :meth:`text` rend
    toujours la valeur finale ; seul l'affichage défile, pendant moins d'une seconde."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        self._final = text
        self._start = 0
        self._target = 0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(COUNT_MS)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.valueChanged.connect(self._show)

    def text(self) -> str:
        return self._final

    def setText(self, text: str) -> None:
        previous, self._final = self._final, text
        # Depuis « — » (pas encore de valeur), le chiffre part de 0 ; vers un texte qui
        # n'est pas un nombre, il est affiché tel quel.
        old = 0 if previous in ("", "—") else _as_number(previous)
        new = _as_number(text)
        self._anim.stop()
        if (
            old is None
            or new is None
            or old == new
            or not animations_enabled()
            or not self.isVisible()
        ):
            super().setText(text)
            return
        self._start, self._target = old, new
        self._anim.start()

    def _show(self, progress: Any) -> None:
        if float(progress) >= 1.0:
            super().setText(self._final)
            return
        value = round(self._start + (self._target - self._start) * float(progress))
        super().setText(f"{value:,}".replace(",", " "))


def _as_number(text: str) -> int | None:
    digits = text.replace(" ", "").replace(" ", "")
    return int(digits) if digits.isdigit() else None


class HoloLogo(QWidget):
    """Logo « hologramme » : l'icône, deux anneaux or et néon qui tournent, un point qui
    orbite. Très petit : ne coûte presque rien."""

    def __init__(self, pixmap: QPixmap, size: int = 48) -> None:
        super().__init__()
        self._pixmap = pixmap
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        Animator.get().register(self)

    def paintEvent(self, _event: Any) -> None:
        t = Animator.get().t if Animator.get().enabled else 0.6
        w = float(self.width())
        c = QPointF(w / 2, w / 2)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        halo = QRadialGradient(c, w / 2)
        halo.setColorAt(0.0, QColor(233, 196, 106, 60))
        halo.setColorAt(1.0, QColor(233, 196, 106, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, w / 2, w / 2)
        icon = w * 0.62
        p.drawPixmap(
            QRectF(c.x() - icon / 2, c.y() - icon / 2, icon, icon),
            self._pixmap,
            QRectF(self._pixmap.rect()),
        )
        ring = QRectF(2, 2, w - 4, w - 4)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(233, 196, 106, 210), 1.6))
        p.drawArc(ring, int(-t * 90 * 16) % 5760, 110 * 16)
        p.drawArc(ring, int(-t * 90 * 16 + 180 * 16) % 5760, 50 * 16)
        inner = QRectF(5.5, 5.5, w - 11, w - 11)
        p.setPen(QPen(QColor(46, 230, 255, 170), 1.0))
        p.drawArc(inner, int(t * 140 * 16) % 5760, 80 * 16)
        p.drawArc(inner, int(t * 140 * 16 + 180 * 16) % 5760, 30 * 16)
        angle = t * 1.7
        dot = QPointF(c.x() + math.cos(angle) * (w / 2 - 2), c.y() + math.sin(angle) * (w / 2 - 2))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(247, 220, 143, 240))
        p.drawEllipse(dot, 1.8, 1.8)
        p.end()


class EnergyBar(QProgressBar):
    """Barre de progression « énergie » : piste sombre, remplissage or → néon et une
    impulsion lumineuse qui la parcourt. En attente (sans total connu), un faisceau
    va et vient. Animée seulement quand elle est visible."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("energy")
        self.setTextVisible(False)
        self.setMinimumHeight(12)
        Animator.get().register(self)

    def wants_frame(self, _t: float) -> bool:
        """Animée seulement pendant un travail (en attente, ou entre le début et la fin)."""
        return self.maximum() == self.minimum() or self.minimum() < self.value() < self.maximum()

    def paintEvent(self, _event: Any) -> None:
        t = Animator.get().t if Animator.get().enabled else 0.0
        w, h = float(self.width()), float(self.height())
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(0.5, 0.5, w - 1, h - 1)
        radius = h / 2
        p.setPen(QPen(QColor(233, 196, 106, 70), 1.0))
        p.setBrush(QColor(10, 15, 28, 230))
        p.drawRoundedRect(track, radius, radius)
        clip = QPainterPath()
        clip.addRoundedRect(track, radius, radius)
        p.setClipPath(clip)
        p.setPen(Qt.PenStyle.NoPen)
        span = self.maximum() - self.minimum()
        if span > 0:
            done = (self.value() - self.minimum()) / span
            fill = QRectF(0, 0, w * max(0.0, min(1.0, done)), h)
            left, right = 0.0, max(1.0, fill.width())
        else:  # en attente : faisceau qui va et vient
            centre = (0.5 + 0.5 * math.sin(t * 1.8)) * w
            left, right = centre - w * 0.18, centre + w * 0.18
            fill = QRectF(left, 0, right - left, h)
        energy = QLinearGradient(left, 0, right, 0)
        energy.setColorAt(0.0, QColor(184, 134, 43, 230))
        energy.setColorAt(0.6, QColor(233, 196, 106, 240))
        energy.setColorAt(1.0, QColor(46, 230, 255, 240))
        p.setBrush(energy)
        p.drawRoundedRect(fill, radius, radius)
        if Animator.get().enabled and fill.width() > 4:
            x = fill.left() + ((t * 0.6) % 1.0) * fill.width()
            pulse = QLinearGradient(x - 40, 0, x + 40, 0)
            pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
            pulse.setColorAt(0.5, QColor(255, 250, 230, 170))
            pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(fill.intersected(QRectF(x - 40, 0, 80, h)), pulse)
        p.end()


class Reveal(QWidget):
    """Transition entre deux écrans (2.1) : une ligne néon balaie l'écran de haut en bas.

    2.2.2 : seule une **bande fine** (28 points) se déplace — l'ancien voile couvrait tout
    l'écran et obligeait à redessiner toute la page (tableaux compris) à chaque image : sur un
    écran 5K, chaque changement d'onglet ramait. Posée par-dessus la pile des écrans, elle ne
    capte pas la souris et disparaît à la fin (aucun coût ensuite)."""

    BAND = 28

    def __init__(self, over: QWidget, duration: int = 280) -> None:
        super().__init__(over)
        self._over = over
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._progress = 1.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(duration)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._step)
        self._anim.finished.connect(self.hide)
        self.hide()

    def play(self) -> None:
        if not animations_enabled() or not self._over.isVisible():
            return
        self._progress = 0.0
        self._place()
        self.raise_()
        self.show()
        self._anim.stop()
        self._anim.start()

    def _place(self) -> None:
        y = int(self._progress * self._over.height()) - self.BAND + 2
        self.setGeometry(0, y, self._over.width(), self.BAND)

    def _step(self, value: Any) -> None:
        self._progress = float(value)
        self._place()
        self.update()

    def paintEvent(self, _event: Any) -> None:
        w, h = float(self.width()), float(self.height())
        k = self._progress
        p = QPainter(self)
        band = QLinearGradient(0, 0, 0, h - 1.5)
        band.setColorAt(0.0, QColor(46, 230, 255, 0))
        band.setColorAt(1.0, QColor(46, 230, 255, int(110 * (1.0 - k))))
        p.fillRect(QRectF(0, 0, w, h - 1.5), band)
        line = QLinearGradient(0, 0, w, 0)
        line.setColorAt(0.0, QColor(233, 196, 106, 0))
        line.setColorAt(0.5, QColor(247, 220, 143, int(230 * (1.0 - k))))
        line.setColorAt(1.0, QColor(46, 230, 255, 0))
        p.fillRect(QRectF(0, h - 1.5, w, 1.5), line)
        p.end()
