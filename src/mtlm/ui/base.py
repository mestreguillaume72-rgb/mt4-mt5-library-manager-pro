"""Briques communes de l'interface : registre d'actions, dialogues, tâches de fond, tableaux."""

from __future__ import annotations

import logging
import traceback
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from PySide6.QtCore import (
    QItemSelectionModel,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHeaderView,
    QLabel,
    QLayout,
    QLayoutItem,
    QMessageBox,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from mtlm.app.context import AppContext, open_app
from mtlm.core.clock import Clock
from mtlm.core.control import Cancelled, TaskControl
from mtlm.core.errors import MtlmError
from mtlm.core.i18n import language, tr, tr_text
from mtlm.core.paths import AppPaths

log = logging.getLogger("mtlm.ui")


# ---- dialogues (remplaçables dans les tests) -----------------------------------------------
class Dialogs(Protocol):
    def choose_directory(self, parent: QWidget, title: str) -> Path | None: ...
    def save_file(self, parent: QWidget, title: str, suggestion: str) -> Path | None: ...
    def confirm(self, parent: QWidget, title: str, text: str) -> bool: ...
    def info(self, parent: QWidget, title: str, text: str) -> None: ...
    def error(self, parent: QWidget, title: str, text: str) -> None: ...
    def ask_text(self, parent: QWidget, title: str, text: str, default: str = "") -> str | None:
        """Texte saisi par l'utilisateur (nom d'un groupe…), ou ``None`` s'il annule."""
        ...

    def open_url(self, url: str) -> None:
        """Ouvre une page dans le navigateur de l'utilisateur (seulement sur son clic)."""
        ...

    def choose_level(
        self,
        parent: QWidget,
        title: str,
        text: str,
        options: list[tuple[str, str, list[str]]],
        same_label: str | None = None,
    ) -> tuple[str, bool] | None:
        """Un seul choix parmi ``(clé, libellé, contenu)`` ; un clic sur un choix montre son
        contenu (dossiers et sous-dossiers) pour vérifier avant de valider. Retourne la clé
        choisie et la case « faire pareil pour les suivants », ou ``None`` si annulé."""
        ...

    def choose_items(
        self, parent: QWidget, title: str, text: str, items: list[tuple[str, str]]
    ) -> list[str] | None:
        """Liste à cocher : (clé, libellé). Retourne les clés cochées, ou ``None`` si
        l'utilisateur annule. Rien n'est coché d'avance : chaque lien est validé par lui."""
        ...


class QtDialogs:
    #: Demander avant de fermer pendant une tâche (2.6.2) ; jamais en auto-diagnostic.
    ask_before_close = True

    def choose_level(
        self,
        parent: QWidget,
        title: str,
        text: str,
        options: list[tuple[str, str, list[str]]],
        same_label: str | None = None,
    ) -> tuple[str, bool] | None:
        from PySide6.QtWidgets import (
            QCheckBox,
            QDialog,
            QDialogButtonBox,
            QHBoxLayout,
            QListWidget,
            QTreeWidget,
            QTreeWidgetItem,
            QVBoxLayout,
        )

        dialog = QDialog(parent)
        dialog.setWindowTitle(title)
        dialog.resize(1100, 620)
        layout = QVBoxLayout(dialog)
        label = QLabel(text)
        label.setWordWrap(True)
        layout.addWidget(label)
        row = QHBoxLayout()
        choices = QListWidget()
        for _key, caption, _content in options:
            choices.addItem(caption)
        tree = QTreeWidget()
        tree.setHeaderLabels([tr("Contenu du choix (cliquez un choix à gauche)")])
        info = QLabel()
        info.setObjectName("cardHint")

        def show(index: int) -> None:
            tree.clear()
            if index < 0:
                return
            content = options[index][2]
            nodes: dict[str, QTreeWidgetItem] = {}
            for path in content:
                parts = path.split("/")
                parent_item: QTreeWidgetItem | None = None
                for depth in range(len(parts)):
                    key = "/".join(parts[: depth + 1])
                    node = nodes.get(key)
                    if node is None:
                        icon = "📄 " if depth == len(parts) - 1 else "📁 "
                        node = QTreeWidgetItem([icon + parts[depth]])
                        if parent_item is None:
                            tree.addTopLevelItem(node)
                        else:
                            parent_item.addChild(node)
                        nodes[key] = node
                    parent_item = node
            tree.expandToDepth(1)
            info.setText(tr("{v} fichier(s) dans ce choix.", v=len(content)))

        choices.currentRowChanged.connect(show)
        row.addWidget(choices, 2)
        right = QVBoxLayout()
        right.addWidget(tree, 1)
        right.addWidget(info)
        row.addLayout(right, 3)
        layout.addLayout(row, 1)
        same = QCheckBox(same_label or "")
        same.setVisible(bool(same_label))
        layout.addWidget(same)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        choices.setCurrentRow(0)
        if dialog.exec() != QDialog.DialogCode.Accepted or choices.currentRow() < 0:
            return None
        return options[choices.currentRow()][0], same.isChecked()

    def open_url(self, url: str) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl(url))

    def choose_directory(self, parent: QWidget, title: str) -> Path | None:
        chosen = QFileDialog.getExistingDirectory(parent, title)
        return Path(chosen) if chosen else None

    def save_file(self, parent: QWidget, title: str, suggestion: str) -> Path | None:
        chosen, _ = QFileDialog.getSaveFileName(
            parent, title, suggestion, tr("CSV (*.csv);;JSON (*.json);;JSONL (*.jsonl)")
        )
        return Path(chosen) if chosen else None

    def confirm(self, parent: QWidget, title: str, text: str) -> bool:
        answer = QMessageBox.question(
            parent,
            title,
            tr_text(text),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def info(self, parent: QWidget, title: str, text: str) -> None:
        QMessageBox.information(parent, title, tr_text(text))

    def error(self, parent: QWidget, title: str, text: str) -> None:
        QMessageBox.critical(parent, title, tr_text(text))

    def ask_text(self, parent: QWidget, title: str, text: str, default: str = "") -> str | None:
        from PySide6.QtWidgets import QInputDialog

        value, ok = QInputDialog.getText(parent, title, text, text=default)
        return value if ok else None

    def choose_items(
        self, parent: QWidget, title: str, text: str, items: list[tuple[str, str]]
    ) -> list[str] | None:
        from PySide6.QtWidgets import (
            QDialog,
            QDialogButtonBox,
            QHBoxLayout,
            QLabel,
            QListWidget,
            QListWidgetItem,
            QPushButton,
            QVBoxLayout,
        )

        dialog = QDialog(parent)
        dialog.setWindowTitle(title)
        dialog.resize(760, 520)
        layout = QVBoxLayout(dialog)
        label = QLabel(text)
        label.setWordWrap(True)
        layout.addWidget(label)
        listing = QListWidget()
        for key, caption in items:
            item = QListWidgetItem(caption)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            listing.addItem(item)
        listing.itemClicked.connect(
            lambda it: it.setCheckState(
                Qt.CheckState.Unchecked
                if it.checkState() == Qt.CheckState.Checked
                else Qt.CheckState.Checked
            )
        )
        layout.addWidget(listing, 1)
        row = QHBoxLayout()
        for caption, state in (
            (tr("Tout cocher"), Qt.CheckState.Checked),
            (tr("Tout décocher"), Qt.CheckState.Unchecked),
        ):
            button = QPushButton(caption)

            def set_all(_checked: bool = False, value: Qt.CheckState = state) -> None:
                for index in range(listing.count()):
                    listing.item(index).setCheckState(value)

            button.clicked.connect(set_all)
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Valider"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Annuler"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return [
            str(listing.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(listing.count())
            if listing.item(i).checkState() == Qt.CheckState.Checked
        ]


# ---- registre d'actions ---------------------------------------------------------------------
#: Rôle visuel des boutons : « primary » = action principale de l'écran, « danger » = action
#: à risque ou d'annulation, « ghost » = action secondaire discrète.
DEFAULT_ROLES = {
    "sources.ajouter": "primary",
    "analyse.tout": "primary",
    "analyse.lancer": "primary",
    "analyse.annuler": "danger",
    "explorateur.rechercher": "primary",
    "detail.afficher": "primary",
    "sets.accepter": "primary",
    "sets.rejeter": "danger",
    "familles.rechercher": "primary",
    "quarantaine.simuler": "primary",
    "quarantaine.executer": "primary",
    "quarantaine.annuler": "danger",
    "organisation.previsualiser": "primary",
    "organisation.executer": "primary",
    "rapports.exporter": "primary",
    "parametres.enregistrer": "primary",
    "aide.demarrer": "primary",
    "sources.retirer": "danger",
    "quarantaine.corbeille": "danger",
    "doublons.corbeille_groupe": "danger",
    "doublons.corbeille_fichier": "danger",
    "familles.corbeille": "danger",
    "familles.dossier": "primary",
    "sources_mq.isoler": "primary",
    "sources_mq.isoler_tout": "primary",
}


@dataclass
class ActionSpec:
    action_id: str
    label: str
    handler: Callable[[], None] | None
    reason_unavailable: str | None = None
    calls: int = 0
    tooltip: str = ""


class ActionRegistry:
    """Chaque bouton est créé ici : identifiant unique, libellé, gestionnaire réel. Un bouton
    sans fonctionnalité est **désactivé et marqué « non disponible »** avec la raison."""

    def __init__(self, on_error: Callable[[str, Exception], None]) -> None:
        self.specs: dict[str, ActionSpec] = {}
        self._on_error = on_error

    def button(
        self,
        action_id: str,
        label: str,
        handler: Callable[[], None],
        tooltip: str = "",
        role: str = "",
    ) -> QPushButton:
        if action_id in self.specs:
            raise ValueError(tr("Action en double : {action_id}", action_id=action_id))
        from mtlm.ui.bulles import ACTION_TIPS

        tip = (
            tr(ACTION_TIPS.get(action_id) or tooltip)
            if (ACTION_TIPS.get(action_id) or tooltip)
            else ""
        )
        spec = ActionSpec(action_id, label, handler, tooltip=tip)
        self.specs[action_id] = spec
        button = QPushButton(label)
        button.setObjectName(action_id)
        button.setAccessibleName(label)
        button.setToolTip(tip or label)
        if tip:
            button.setAccessibleDescription(tip)
        button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        role = role or DEFAULT_ROLES.get(action_id, "")
        if role:
            button.setProperty("role", role)
        if role == "big":
            from mtlm.ui.fx import breathe

            breathe(button)
        button.clicked.connect(lambda _checked=False: self.trigger(action_id))
        return button

    def unavailable(self, action_id: str, label: str, reason: str) -> QPushButton:
        spec = ActionSpec(action_id, label, None, reason)
        self.specs[action_id] = spec
        button = QPushButton(tr("{label} (non disponible)", label=label))
        button.setObjectName(action_id)
        button.setEnabled(False)
        button.setToolTip(tr("Non disponible : {reason}", reason=reason))
        button.setAccessibleName(tr("{label} (non disponible)", label=label))
        return button

    def trigger(self, action_id: str) -> None:
        spec = self.specs[action_id]
        if spec.handler is None:
            return
        spec.calls += 1
        try:
            spec.handler()
        except MtlmError as exc:
            self._on_error(spec.label, exc)
        except Exception as exc:  # erreur inattendue : affichée et journalisée, jamais muette
            log.error("Erreur inattendue dans « %s » :\n%s", spec.label, traceback.format_exc())
            self._on_error(spec.label, exc)


# ---- tâches de fond ---------------------------------------------------------------------------
TaskFunction = Callable[[AppContext, TaskControl, Callable[[str], None]], Any]


class TaskRunner(QThread):
    """Exécute une tâche longue dans un fil séparé, avec sa propre connexion à la base."""

    message = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        paths: AppPaths,
        clock: Clock | None,
        function: TaskFunction,
        control: TaskControl,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._paths = paths
        self._clock = clock
        self._function = function
        self.control = control

    def run(self) -> None:
        try:
            with open_app(self._paths, self._clock, recover=False) as ctx:
                result = self._function(ctx, self.control, self.message.emit)
        except Cancelled:
            self.cancelled.emit()
        except MtlmError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            log.error("Tâche en échec :\n%s", traceback.format_exc())
            self.failed.emit(tr("Erreur inattendue : {exc}", exc=exc))
        else:
            self.succeeded.emit(result)


class Loader(QThread):
    """Lit les données d'un écran dans un fil séparé (2.6.0), avec sa propre connexion en
    lecture seule : changer d'écran ne fige plus la fenêtre pendant les calculs sur une très
    grande bibliothèque. ``compute(conn)`` ne touche à aucun élément de l'interface."""

    done = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        database: Path,
        compute: Callable[[Any], Any],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._database = database
        self._compute = compute

    def run(self) -> None:
        from mtlm.app.context import read_connection

        try:
            conn = read_connection(self._database)
            try:
                result = self._compute(conn)
            finally:
                conn.close()
        except Exception as exc:
            log.error("Lecture d'écran en échec :\n%s", traceback.format_exc())
            self.failed.emit(str(exc))
        else:
            self.done.emit(result)


# ---- tableaux -----------------------------------------------------------------------------------
#: Mots-clés de statut → ton du badge (le premier ton qui correspond l'emporte).
BADGE_RULES: list[tuple[str, tuple[str, ...]]] = [
    (
        "danger",
        (
            "échec",
            "failed",
            "erreur",
            "error",
            "rejetée",
            "corrompue",
            "non admissible",
            "refus",
            # anglais, espagnol (1.9.0)
            "failure",
            "rejected",
            "corrupt",
            "not eligible",
            "refused",
            "fallo",
            "rechaz",
            "corrupt",
            "no admisible",
        ),
    ),
    (
        "warning",
        (
            "à vérifier",
            "a_verifier",
            "interrompue",
            "pause",
            "annulée",
            "cancelled",
            "moyenne",
            "conflict",
            "conflit",
            "admissible",
            "partial",
            "stale",
            "avec un autre robot",
            "avec un autre outil",
            "corbeille",
            "to check",
            "to review",
            "interrupted",
            "paused",
            "canceled",
            "medium",
            "eligible",
            "with another robot",
            "with another tool",
            "trash",
            "por verificar",
            "a revisar",
            "interrumpid",
            "pausa",
            "cancelad",
            "media",
            "conflicto",
            "admisible",
            "con otro robot",
            "con otra herramienta",
            "papelera",
        ),
    ),
    (
        "success",
        (
            "terminée",
            "completed",
            "forte",
            "acceptée",
            "verified",
            "vérifiée",
            "validated",
            "saine",
            "référence",
            "restored",
            "restaurée",
            "certain",
            "oui",
            "avec son robot",
            "avec son outil",
            "dossier metatrader prévu",
            "remis en place",
            "done",
            "finished",
            "strong",
            "accepted",
            "healthy",
            "reference",
            "yes",
            "with its robot",
            "with its tool",
            "metatrader folder",
            "put back",
            "terminad",
            "completad",
            "fuerte",
            "aceptad",
            "verificad",
            "referencia",
            "restaurad",
            "cierto",
            "sí",
            "con su robot",
            "con su herramienta",
            "carpeta de metatrader",
        ),
    ),
    (
        "info",
        (
            "en cours",
            "running",
            "copying",
            "simulated",
            "preview",
            "planned",
            "probable",
            "copie",
            "en vrac",
            "in progress",
            "copy",
            "loose",
            "en curso",
            "copia",
            "suelto",
        ),
    ),
]


def badge_tone(text: str) -> str:
    lowered = text.lower()
    for tone, words in BADGE_RULES:
        if any(word in lowered for word in words):
            return tone
    return "neutral"


class BadgeDelegate(QStyledItemDelegate):
    """Affiche la valeur d'une cellule de statut comme une pastille colorée arrondie."""

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        from mtlm.ui.theme import TONES

        text = str(index.data() or "")
        if not text:
            super().paint(painter, option, index)
            return
        painter.save()
        # Les annotations de PySide6 6.9 omettent state/rect/font (présents à l'exécution).
        opt: Any = option
        if opt.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(opt.rect, QColor(59, 130, 246, 46))
        color, soft = TONES[badge_tone(text)]
        font = QFont(opt.font)
        font.setPointSizeF(max(opt.font.pointSizeF() - 1.0, 9.0))
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        width = min(metrics.horizontalAdvance(text) + 20, opt.rect.width() - 12)
        height = metrics.height() + 6
        rect = QRectF(opt.rect.x() + 8, opt.rect.center().y() - height / 2 + 1, width, height)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        background = QColor(color)
        background.setAlpha(40)
        painter.setBrush(background)
        border = QColor(color)
        border.setAlpha(110)
        painter.setPen(border)
        painter.drawRoundedRect(rect, height / 2, height / 2)
        painter.setPen(QColor(color).lighter(115))
        elided = metrics.elidedText(text, Qt.TextElideMode.ElideRight, int(width - 14))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, elided)
        painter.restore()
        _ = soft

    def sizeHint(
        self,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> QSize:
        hint = super().sizeHint(option, index)
        return QSize(hint.width() + 24, max(hint.height(), 30))


def _plural(count: int, noun: str) -> str:
    if count < 2 or noun.endswith(("s", "x")):
        return noun
    return noun + "s"


def update_count(table: QTableWidget) -> None:
    """« 1 234 fichiers — 3 sélectionnés » sous la liste (1.6.0)."""
    label = getattr(table, "count_label", None)
    if label is None:
        return
    noun = str(getattr(table, "count_noun", "élément"))
    total = table.rowCount()
    hidden = int(getattr(table, "_mtlm_hidden", 0))
    text = f"{total - hidden:,} {tr(_plural(total - hidden, noun))}".replace(",", " ")
    if hidden:
        text += tr(" (sur {v}, filtre des types de fichiers)", v=f"{total:,}".replace(",", " "))
    chosen = len(visible_selected_rows(table))
    if chosen:
        text += f" — {chosen:,} {tr(_plural(chosen, 'sélectionné'))}".replace(",", " ")
    label.setText(text)


def make_table(
    headers: Sequence[str],
    badge_columns: Sequence[int] = (),
    *,
    multi: bool = False,
    noun: str = "élément",
) -> QTableWidget:
    """``multi`` : sélection de plusieurs lignes **au simple clic** (chaque clic ajoute ou
    retire la ligne, sans clavier) ; Cmd+A ou Ctrl+A sélectionne tout. ``noun`` : ce que compte la
    liste (« fichier », « groupe »…), affiché sous elle avec le nombre sélectionné."""
    table = QTableWidget(0, len(headers))
    count = QLabel()
    count.setObjectName("cardHint")
    count.setAccessibleName(tr("Nombre d'éléments de la liste"))
    table.count_label = count  # type: ignore[attr-defined]
    table.count_noun = noun  # type: ignore[attr-defined]
    table.itemSelectionChanged.connect(lambda: update_count(table))
    update_count(table)
    table.setHorizontalHeaderLabels([tr_text(h).upper() for h in headers])
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(
        QAbstractItemView.SelectionMode.MultiSelection
        if multi
        else QAbstractItemView.SelectionMode.SingleSelection
    )
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(40)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    table.horizontalHeader().setStretchLastSection(True)
    table.horizontalHeader().setDefaultAlignment(
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    )
    table.horizontalHeader().setHighlightSections(False)
    # 2.2.2 : largeur des colonnes calculée sur les 300 premières lignes (et non sur des
    # dizaines de milliers à chaque affichage).
    table.horizontalHeader().setResizeContentsPrecision(300)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setAlternatingRowColors(True)
    table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    delegate = BadgeDelegate(table)
    for column in badge_columns:
        table.setItemDelegateForColumn(column, delegate)
    table.setProperty("badge_delegate", delegate)
    return table


class FlowLayout(QLayout):
    """Rangée de boutons qui passe à la ligne quand la place manque (2.0) : un bouton n'est
    jamais écrasé ni son texte coupé (« cepter l'associati… »)."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 10) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self.setSpacing(spacing)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:  # type: ignore[override]
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._arrange(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._arrange(rect, apply=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _arrange(self, rect: QRect, *, apply: bool) -> int:
        x, y, line = rect.x(), rect.y(), 0
        gap = self.spacing()
        for item in self._items:
            if item.widget() is not None and not item.widget().isVisibleTo(self.parentWidget()):
                continue
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and line > 0:
                x, y, line = rect.x(), y + line + gap, 0
            if apply:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + gap
            line = max(line, hint.height())
        return y + line - rect.y()


#: 2.6.0 : lignes affichées tout de suite ; les suivantes arrivent par paquets, sans figer
#: l'écran (une liste de 200 000 lignes demandait plusieurs secondes d'un seul bloc).
FILL_NOW = 800
FILL_STEP = 2500


def fill_table(table: QTableWidget, rows: Sequence[Sequence[Any]]) -> None:
    """Remplit la liste. 2.2.2 : la sélection suit les **lignes** (valeur de la première
    colonne : n° de fichier, de groupe…), pas leur position. Avant, après une mise à jour
    (Corbeille, nouvel ordre), la ligne restait sélectionnée à la même place alors qu'elle
    montrait un autre élément.

    2.6.0 : une longue liste est remplie par paquets entre deux gestes de l'utilisateur ; le
    nombre de lignes est juste tout de suite, et toute lecture de la sélection (ou de toutes
    les lignes) termine d'abord le remplissage (:func:`finish_fill`)."""
    _drop_pending(table)
    model = table.selectionModel()
    before = {
        item.text()
        for index in (model.selectedRows() if model is not None else [])
        if (item := table.item(index.row(), 0)) is not None
    }
    blocked = table.blockSignals(True)
    try:
        table.clearSelection()
        table.setSortingEnabled(False)
        table.setRowCount(0)  # vider d'abord : bien plus rapide que remplacer case par case
        table.setRowCount(len(rows))
        _put_rows(table, rows, 0, min(len(rows), FILL_NOW))
    finally:
        table.blockSignals(blocked)
    table.resizeColumnsToContents()
    state = _FillState(list(rows), min(len(rows), FILL_NOW), before)
    if state.next < len(rows):
        table._mtlm_fill = state  # type: ignore[attr-defined]
        QTimer.singleShot(0, lambda: _fill_more(table, state))
    else:
        _finish(table, state)


@dataclass
class _FillState:
    rows: list[Sequence[Any]]
    next: int
    before: set[str]


def _cell_text(value: Any, column: int, translate: bool) -> str:
    """Texte d'une case. 2.6.0 : hors langue française, un texte enregistré en français
    (raison, avertissement…) est traduit ; jamais la 1re colonne (n°), ni un chemin."""
    if value is None:
        return ""
    text = str(value)
    if translate and column and isinstance(value, str) and "/" not in text and "\\" not in text:
        return tr_text(text)
    return text


def _put_rows(table: QTableWidget, rows: Sequence[Sequence[Any]], start: int, stop: int) -> None:
    edit = Qt.ItemDataRole.EditRole
    translate = language() != "fr"
    for r in range(start, stop):
        for c, value in enumerate(rows[r]):
            item = QTableWidgetItem(_cell_text(value, c, translate))
            if isinstance(value, int | float) and not isinstance(value, bool):
                item.setData(edit, value)
            table.setItem(r, c, item)


def _drop_pending(table: QTableWidget) -> None:
    if getattr(table, "_mtlm_fill", None) is not None:
        table._mtlm_fill = None  # type: ignore[attr-defined]


def _fill_more(table: QTableWidget, state: _FillState) -> None:
    try:
        if getattr(table, "_mtlm_fill", None) is not state:
            return  # liste remplie à nouveau entre-temps, ou déjà terminée
    except RuntimeError:  # liste détruite
        return
    stop = min(len(state.rows), state.next + FILL_STEP)
    blocked = table.blockSignals(True)
    try:
        _put_rows(table, state.rows, state.next, stop)
    finally:
        table.blockSignals(blocked)
    state.next = stop
    if stop < len(state.rows):
        QTimer.singleShot(0, lambda: _fill_more(table, state))
    else:
        table._mtlm_fill = None  # type: ignore[attr-defined]
        _finish(table, state)


def finish_fill(table: QTableWidget) -> None:
    """Termine tout de suite un remplissage en cours (avant de lire la sélection ou de
    parcourir toutes les lignes)."""
    state = getattr(table, "_mtlm_fill", None)
    if state is None:
        return
    table._mtlm_fill = None  # type: ignore[attr-defined]
    blocked = table.blockSignals(True)
    try:
        _put_rows(table, state.rows, state.next, len(state.rows))
    finally:
        table.blockSignals(blocked)
    state.next = len(state.rows)
    _finish(table, state)


def _finish(table: QTableWidget, state: _FillState) -> None:
    """Fin du remplissage : sélection d'avant remise sur les mêmes éléments."""
    ext_filter = getattr(table, "_mtlm_ext_filter", None)
    if ext_filter is not None:
        ext_filter.apply()  # 2.7.6 : filtre des types de fichiers
    model = table.selectionModel()
    if model is not None and model.selectedRows():
        update_count(table)  # choisi pendant le remplissage : on n'y touche pas
        return
    after: set[str] = set()
    if state.before and model is not None:
        flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
        blocked = table.blockSignals(True)
        try:
            for r, row in enumerate(state.rows):
                key = "" if not row or row[0] is None else str(row[0])
                if key in state.before:
                    model.select(table.model().index(r, 0), flags)
                    after.add(key)
                    if table.selectionMode() != QAbstractItemView.SelectionMode.MultiSelection:
                        break
        finally:
            table.blockSignals(blocked)
    update_count(table)
    if state.before != after:
        table.itemSelectionChanged.emit()


def _ready(table: QTableWidget, rows: Sequence[QModelIndex]) -> None:
    """Termine le remplissage seulement si une ligne choisie n'est pas encore remplie."""
    if getattr(table, "_mtlm_fill", None) is not None and any(
        table.item(index.row(), 0) is None for index in rows
    ):
        finish_fill(table)


def visible_selected_rows(table: QTableWidget) -> list[int]:
    """Lignes sélectionnées **et visibles** (2.7.6) : une ligne cachée par le filtre des types
    de fichiers n'est jamais prise, même après « Tout sélectionner »."""
    model = table.selectionModel()
    if model is None:
        return []
    return sorted(
        {index.row() for index in model.selectedRows() if not table.isRowHidden(index.row())}
    )


def selected_value(table: QTableWidget, column: int = 0) -> str | None:
    _ready(table, table.selectionModel().selectedRows())
    rows = visible_selected_rows(table)
    if not rows:
        return None
    item = table.item(rows[0], column)
    return item.text() if item is not None else None


def selected_values(table: QTableWidget, column: int = 0) -> list[str]:
    """Valeurs de la colonne pour toutes les lignes sélectionnées, dans l'ordre affiché."""
    _ready(table, table.selectionModel().selectedRows())
    rows = visible_selected_rows(table)
    values = []
    for row in rows:
        item = table.item(row, column)
        if item is not None and item.text():
            values.append(item.text())
    return values
