"""Thème visuel « Dubaï 2050 » (2.0) : nuit du désert, or et néon.

* fond nuit profonde ``#04060C`` éclairé de halos (or en haut, cyan en bas), cartes en
  « verre » légèrement plus claires, bordures fines dorées ;
* or (``#E9C46A`` → ``#B8862B``) pour les actions principales, cyan néon ``#2EE6FF`` pour
  l'information, menthe, ambre et rouge néon pour les statuts ;
* titres larges et aérés, intitulés de sections en capitales espacées ;
* animations légères (voir :mod:`mtlm.ui.fx`) : ligne d'horizon de tours aux fenêtres qui
  scintillent, bouton principal qui « respire », barre de progression lumineuse. Elles
  peuvent être coupées dans les Paramètres (vieil ordinateur).

Rôles de boutons : ``primary`` (action principale), ``big`` (action d'étape), ``danger``,
``ghost`` (action discrète). Tons de cartes : ``success``, ``warning``, ``danger``, ``info``.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPalette,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QWidget


@dataclass(frozen=True)
class Palette:
    background: str = "#04060C"
    sidebar: str = "#03050A"
    surface: str = "#0B1222"
    surface_raised: str = "#111B31"
    surface_alt: str = "#070C18"
    border: str = "#1A2338"
    border_strong: str = "#2A3654"
    title: str = "#FFF6E0"
    text: str = "#E6E9F2"
    muted: str = "#9AA3B8"
    faint: str = "#5D6680"
    accent: str = "#E9C46A"  # or
    accent_2: str = "#B8862B"  # or profond
    accent_hover: str = "#F7DC8F"
    accent_hover_2: str = "#D4A440"
    accent_soft: str = "#241B08"
    neon: str = "#2EE6FF"  # cyan néon
    neon_soft: str = "#06222B"
    success: str = "#2EE6A0"
    success_soft: str = "#062A20"
    warning: str = "#FFB547"
    warning_soft: str = "#2E2108"
    danger: str = "#FF4D6D"
    danger_soft: str = "#2E0C14"
    info: str = "#2EE6FF"
    info_soft: str = "#06222B"


PRO = Palette()

#: Couleur de chaque ton (liseré, lueur, badge).
TONES = {
    "success": (PRO.success, PRO.success_soft),
    "warning": (PRO.warning, PRO.warning_soft),
    "danger": (PRO.danger, PRO.danger_soft),
    "info": (PRO.neon, PRO.neon_soft),
    "neutral": (PRO.muted, PRO.surface_alt),
}

#: Polices « futuristes » présentes d'origine (Mac : Avenir Next ; Windows : Bahnschrift).
DISPLAY_FONTS = ["Avenir Next", "Bahnschrift", "Inter Display", "Segoe UI", "Helvetica Neue"]


def current_palette() -> Palette:
    return PRO


def _rgba(color: str, alpha: float) -> str:
    c = QColor(color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


def stylesheet(p: Palette) -> str:
    gold = (
        f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {p.accent_hover}, "
        f"stop:0.45 {p.accent}, stop:1 {p.accent_2})"
    )
    gold_hover = (
        f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #FFF0B8, stop:0.5 {p.accent_hover}, "
        f"stop:1 {p.accent_hover_2})"
    )
    glass = (
        f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {_rgba('#16213A', 0.92)}, "
        f"stop:1 {_rgba('#0A101E', 0.92)})"
    )
    gold_line = _rgba(p.accent, 0.22)
    display = ", ".join(f'"{f}"' for f in DISPLAY_FONTS)
    return f"""
* {{ outline: none; }}
QMainWindow, QWidget#central, QStackedWidget {{ background: {p.background}; }}
QWidget {{ color: {p.text}; font-size: 13px; background: transparent; }}
QToolTip {{ background: {p.surface_raised}; color: {p.text}; border: 1px solid {gold_line};
           border-radius: 8px; padding: 7px 10px; }}
QLabel#pageTitle {{ color: {p.title}; font-family: {display}; font-size: 30px;
                    font-weight: 600; letter-spacing: 1.5px; }}
QLabel#pageSubtitle {{ color: {p.muted}; font-size: 13px; letter-spacing: 0.2px; }}
QLabel#muted {{ color: {p.muted}; }}
QLabel#sectionTitle {{ color: {p.accent_hover}; font-family: {display}; font-size: 13px;
                       font-weight: 700; letter-spacing: 2px; }}

/* ---------- Barre latérale ---------- */
QWidget#sidebar {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #060A14,
                   stop:0.6 {p.sidebar}, stop:1 #0A0A10);
                   border-right: 1px solid {gold_line}; }}
QLabel#brand {{ color: {p.title}; font-family: {display}; font-size: 15px; font-weight: 700;
                letter-spacing: 1px; }}
QLabel#brandSub {{ color: {p.faint}; font-size: 11px; letter-spacing: 0.3px; }}
QListWidget#navigation {{ background: transparent; border: none; color: {p.muted};
                          font-size: 13px; }}
QListWidget#navigation::item {{ padding: 9px 12px; margin: 2px 4px; border-radius: 10px;
                                border-left: 3px solid transparent; }}
QListWidget#navigation::item:selected {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {_rgba(p.accent, 0.30)},
                                stop:0.65 {_rgba(p.accent, 0.05)}, stop:1 {_rgba(p.neon, 0.14)});
    color: {p.title}; border-left: 3px solid {p.accent}; }}
QListWidget#navigation::item:hover:!selected {{ background: {_rgba(p.neon, 0.06)};
                                                color: {p.text}; }}
QListWidget#navigation::item:disabled {{ color: {_rgba(p.accent, 0.65)}; font-size: 10px;
    font-weight: 700; padding: 18px 12px 6px 12px; letter-spacing: 3px;
    background: transparent; border: none; }}

/* ---------- Cartes en verre ---------- */
QFrame#card {{ background: {glass}; border: 1px solid {p.border}; border-radius: 18px;
               border-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                   stop:0 {_rgba(p.accent, 0.55)}, stop:0.45 {_rgba(p.border, 0.9)},
                   stop:1 {_rgba(p.neon, 0.35)}); }}
QFrame#card:hover {{ border-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                   stop:0 {p.accent}, stop:0.5 {_rgba(p.accent, 0.25)},
                   stop:1 {p.neon}); }}
QFrame#card[tone="success"] {{ border: 1px solid {_rgba(p.success, 0.40)};
                               border-top: 2px solid {p.success}; }}
QFrame#card[tone="warning"] {{ border: 1px solid {_rgba(p.warning, 0.40)};
                               border-top: 2px solid {p.warning}; }}
QFrame#card[tone="danger"] {{ border: 1px solid {_rgba(p.danger, 0.40)};
                              border-top: 2px solid {p.danger}; }}
QFrame#card[tone="info"] {{ border: 1px solid {_rgba(p.neon, 0.32)};
                            border-top: 2px solid {p.neon}; }}
QFrame#card[state="done"] {{ border: 1px solid {_rgba(p.success, 0.50)}; }}
QFrame#card[state="current"] {{ border: 1px solid {p.accent}; }}
QLabel#cardTitle {{ color: {p.muted}; font-size: 11px; font-weight: 700;
                    letter-spacing: 1.2px; }}
QLabel#cardValue {{ color: {p.accent}; font-family: {display}; font-size: 32px;
                    font-weight: 600; letter-spacing: 0.5px; }}
QLabel#cardText {{ color: {p.muted}; }}
QLabel#cardHint {{ color: {p.faint}; font-size: 11px; letter-spacing: 0.3px; }}
QLabel#stepNumber {{ background: {p.accent_soft}; color: {p.accent};
                     border: 1px solid {_rgba(p.accent, 0.55)}; border-radius: 17px;
                     font-family: {display}; font-weight: 700; font-size: 15px;
                     min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px; }}
QLabel#stepNumber[state="done"] {{ background: {p.success_soft}; color: {p.success};
                                   border-color: {_rgba(p.success, 0.55)}; }}
QLabel#badgeOk {{ color: {p.success}; font-weight: 600; }}
QLabel#badgeTodo {{ color: {p.muted}; font-weight: 600; }}
QFrame#banner {{ background: {_rgba(p.neon, 0.07)}; border: 1px solid {_rgba(p.neon, 0.28)};
                 border-radius: 14px; }}
QFrame#bannerSafe {{ background: {_rgba(p.success, 0.07)};
                     border: 1px solid {_rgba(p.success, 0.28)}; border-radius: 14px; }}
QFrame#bannerWarn {{ background: {_rgba(p.warning, 0.08)};
                     border: 1px solid {_rgba(p.warning, 0.30)}; border-radius: 14px; }}

/* ---------- Boutons ---------- */
QPushButton {{ background: {_rgba("#111B31", 0.85)}; color: {p.text};
               border: 1px solid {p.border_strong}; border-radius: 12px; padding: 9px 16px;
               font-weight: 600; letter-spacing: 0.3px; }}
QPushButton:hover {{ background: {p.surface_raised}; border-color: {p.neon};
                     color: {p.title}; }}
QPushButton:pressed {{ background: {p.neon_soft}; }}
QPushButton:focus {{ border-color: {p.accent}; }}
QPushButton:disabled {{ color: {p.faint}; background: {p.surface_alt};
                        border-color: {p.border}; }}
QPushButton[role="primary"], QPushButton[role="big"] {{ background: {gold}; color: #1A1206;
    border: 1px solid {_rgba("#FFF0B8", 0.55)}; }}
QPushButton[role="primary"]:hover, QPushButton[role="big"]:hover {{ background: {gold_hover};
                                                                     color: #120C02; }}
QPushButton[role="primary"]:pressed, QPushButton[role="big"]:pressed {{
    background: {p.accent_2}; }}
QPushButton[role="primary"]:disabled, QPushButton[role="big"]:disabled {{
    background: {p.surface_alt}; color: {p.faint}; border-color: {p.border}; }}
QPushButton[role="big"] {{ font-size: 14px; padding: 12px 22px; border-radius: 14px;
                           letter-spacing: 0.8px; }}
QPushButton[role="danger"] {{ background: transparent; color: {p.danger};
                              border: 1px solid {_rgba(p.danger, 0.55)}; }}
QPushButton[role="danger"]:hover {{ background: {p.danger_soft}; color: #FF9BAE;
                                    border-color: {p.danger}; }}
QPushButton[role="ghost"] {{ background: transparent; border: none; color: {p.neon};
                             padding: 6px 8px; }}
QPushButton[role="ghost"]:hover {{ color: {p.title}; background: {_rgba(p.neon, 0.10)}; }}

/* ---------- Champs ---------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {p.surface_alt};
    border: 1px solid {p.border_strong}; border-radius: 12px; padding: 8px 12px;
    color: {p.text}; selection-background-color: {p.accent}; selection-color: #1A1206; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {p.neon}; background: {p.surface}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox QAbstractItemView {{ background: {p.surface_raised}; border: 1px solid {gold_line};
    selection-background-color: {_rgba(p.accent, 0.22)}; color: {p.text}; padding: 4px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button,
QDoubleSpinBox::down-button {{ width: 0; border: none; }}
QCheckBox {{ spacing: 9px; color: {p.text}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px;
                        border: 1px solid {p.border_strong}; background: {p.surface_alt}; }}
QCheckBox::indicator:hover {{ border-color: {p.neon}; }}
QCheckBox::indicator:checked {{ background: {gold}; border-color: {p.accent}; }}
QPlainTextEdit, QTextBrowser {{ background: {glass}; border: 1px solid {p.border};
    border-radius: 16px; padding: 12px; color: {p.text};
    selection-background-color: {p.accent}; selection-color: #1A1206; }}
QGroupBox {{ background: {glass}; border: 1px solid {p.border}; border-radius: 18px;
             margin-top: 22px; padding: 16px; color: {p.text}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 16px; padding: 0 6px; color: {p.accent};
                    font-weight: 700; letter-spacing: 1.5px; }}

/* ---------- Tableaux ---------- */
QTableWidget {{ background: {_rgba("#0B1222", 0.94)};
    alternate-background-color: {_rgba("#FFFFFF", 0.018)};
    border: 1px solid {p.border}; border-radius: 16px; gridline-color: transparent;
    selection-background-color: {_rgba(p.accent, 0.20)}; selection-color: {p.title};
    color: {p.text}; }}
QTableWidget::item {{ padding: 6px 12px; border: none;
                      border-bottom: 1px solid {_rgba("#FFFFFF", 0.03)}; }}
QTableWidget::item:hover {{ background: {_rgba(p.neon, 0.05)}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {p.surface_alt}; color: {_rgba(p.accent, 0.80)};
    border: none; border-bottom: 1px solid {gold_line}; padding: 10px 12px;
    font-weight: 700; font-size: 10px; letter-spacing: 1.6px; }}
QHeaderView::section:first {{ border-top-left-radius: 16px; }}
QTableCornerButton::section {{ background: {p.surface_alt}; border: none; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; padding: 9px 18px; margin-right: 6px; color: {p.muted};
                border-bottom: 2px solid transparent; font-weight: 600; letter-spacing: 0.6px; }}
QTabBar::tab:selected {{ color: {p.title}; border-bottom: 2px solid {p.accent}; }}
QTabBar::tab:hover:!selected {{ color: {p.neon}; }}

QProgressBar {{ background: {p.surface_alt}; border: 1px solid {p.border}; border-radius: 5px;
                height: 8px; max-height: 8px; text-align: center; color: transparent; }}
QProgressBar#energy {{ border: none; background: transparent; height: 12px;
                       max-height: 12px; min-height: 12px; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                       stop:0 {p.accent_2}, stop:0.6 {p.accent}, stop:1 {p.neon});
                       border-radius: 4px; }}
QStatusBar {{ background: {p.sidebar}; color: {p.faint}; border-top: 1px solid {gold_line}; }}
QStatusBar QLabel {{ color: {p.faint}; }}
QMenuBar {{ background: {p.sidebar}; color: {p.muted}; }}
QMenuBar::item:selected {{ background: {p.surface}; color: {p.accent}; }}
QMenu {{ background: {p.surface_raised}; border: 1px solid {gold_line}; padding: 6px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {_rgba(p.accent, 0.18)}; color: {p.title}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {_rgba(p.accent, 0.25)}; border-radius: 4px;
                               min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {_rgba(p.accent, 0.55)}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 4px; }}
QScrollBar::handle:horizontal {{ background: {_rgba(p.accent, 0.25)}; border-radius: 4px;
                                 min-width: 32px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent; height: 0; width: 0; }}
QMessageBox, QFileDialog, QDialog {{ background: {p.surface}; }}
"""


def glow(widget: QWidget, tone: str | None, strength: int = 70) -> None:
    """Lueur douce autour d'une carte selon son ton (aucune si ``tone`` est vide)."""
    if not tone or tone == "neutral":
        effect = QGraphicsDropShadowEffect(widget)
        effect.setBlurRadius(24)
        effect.setOffset(0, 6)
        effect.setColor(QColor(0, 0, 0, 90))
        widget.setGraphicsEffect(effect)
        return
    color = QColor(TONES.get(tone, TONES["info"])[0])
    color.setAlpha(strength)
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(32)
    effect.setOffset(0, 0)
    effect.setColor(color)
    widget.setGraphicsEffect(effect)


def app_icon(size: int = 256) -> QIcon:
    """Icône de l'application dessinée (aucun fichier externe) : chandeliers + coche."""
    return QIcon(icon_pixmap(size))


def icon_pixmap(size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = float(size)
    gradient = QLinearGradient(0, 0, s, s)
    gradient.setColorAt(0.0, QColor("#1B2440"))
    gradient.setColorAt(1.0, QColor("#04060C"))
    painter.setBrush(gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    margin = s * 0.06
    painter.drawRoundedRect(
        QRectF(margin, margin, s - 2 * margin, s - 2 * margin), s * 0.22, s * 0.22
    )
    halo = QRadialGradient(s * 0.5, s * 0.15, s * 0.6)
    halo.setColorAt(0.0, QColor(233, 196, 106, 90))
    halo.setColorAt(1.0, QColor(233, 196, 106, 0))
    painter.setBrush(halo)
    painter.drawRoundedRect(
        QRectF(margin, margin, s - 2 * margin, s - 2 * margin), s * 0.22, s * 0.22
    )
    rim = painter.pen()
    rim.setColor(QColor(233, 196, 106, 170))
    rim.setWidthF(max(1.0, s * 0.012))
    painter.setPen(rim)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(
        QRectF(margin, margin, s - 2 * margin, s - 2 * margin), s * 0.22, s * 0.22
    )
    painter.setPen(Qt.PenStyle.NoPen)
    candles = [
        (0.27, 0.36, 0.62, 0.30, 0.72, "#F7DC8F"),
        (0.45, 0.30, 0.52, 0.22, 0.66, "#2EE6FF"),
        (0.63, 0.24, 0.44, 0.16, 0.56, "#E9C46A"),
    ]
    for x, top, bottom, wick_top, wick_bottom, color in candles:
        painter.setPen(QColor(color))
        pen = painter.pen()
        pen.setWidthF(s * 0.018)
        painter.setPen(pen)
        painter.drawLine(
            int(s * (x + 0.045)), int(s * wick_top), int(s * (x + 0.045)), int(s * wick_bottom)
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(
            QRectF(s * x, s * top, s * 0.09, s * (bottom - top)), s * 0.015, s * 0.015
        )
    painter.setBrush(QColor("#2EE6A0"))
    painter.drawEllipse(QRectF(s * 0.58, s * 0.58, s * 0.30, s * 0.30))
    pen = painter.pen()
    painter.setPen(QColor("#FFFFFF"))
    pen = painter.pen()
    pen.setWidthF(s * 0.035)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.drawLine(int(s * 0.655), int(s * 0.73), int(s * 0.715), int(s * 0.79))
    painter.drawLine(int(s * 0.715), int(s * 0.79), int(s * 0.815), int(s * 0.67))
    painter.end()
    return pixmap


def apply_theme(app: QApplication) -> Palette:
    """Applique le thème « Dubaï 2050 » (police, feuille de style, icône)."""
    palette = current_palette()
    font = QFont()
    font.setFamilies(
        ["Avenir Next", "Inter", "SF Pro Text", ".AppleSystemUIFont", "Segoe UI", "Arial"]
    )
    font.setPointSizeF(max(app.font().pointSizeF(), 12.5))
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(font)
    qt_palette = app.palette()
    for role, value in (
        (QPalette.ColorRole.Window, palette.background),
        (QPalette.ColorRole.Base, palette.surface_alt),
        (QPalette.ColorRole.Text, palette.text),
        (QPalette.ColorRole.WindowText, palette.text),
        (QPalette.ColorRole.PlaceholderText, palette.faint),
        (QPalette.ColorRole.Highlight, palette.accent),
        (QPalette.ColorRole.HighlightedText, "#1A1206"),
        (QPalette.ColorRole.Button, palette.surface),
        (QPalette.ColorRole.ButtonText, palette.text),
    ):
        qt_palette.setColor(role, QColor(value))
    app.setPalette(qt_palette)
    app.setStyleSheet(stylesheet(palette))
    app.setWindowIcon(app_icon())
    return palette
