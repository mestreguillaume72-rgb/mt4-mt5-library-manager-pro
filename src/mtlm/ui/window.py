"""Fenêtre principale : barre latérale (18 écrans), pile de pages, barre d'état, tâches."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QStackedWidget,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from mtlm import APP_NAME, __version__
from mtlm.app.context import AppContext, database_version
from mtlm.core.clock import Clock
from mtlm.core.control import TaskControl
from mtlm.core.i18n import tr
from mtlm.ui.base import ActionRegistry, Dialogs, Loader, TaskFunction, TaskRunner
from mtlm.ui.fx import Backdrop, HoloLogo, Reveal, Skyline
from mtlm.ui.theme import app_icon


class UiApp:
    """État partagé par les pages : contexte, dialogues, registre, exécution des tâches."""

    def __init__(self, ctx: AppContext, dialogs: Dialogs, clock: Clock | None = None) -> None:
        self.ctx = ctx
        self.dialogs = dialogs
        self.clock = clock
        self.window: MainWindow | None = None
        self.registry = ActionRegistry(self._show_error)
        self.runner: TaskRunner | None = None
        self.control: TaskControl | None = None
        self._listeners: list[Callable[[], None]] = []
        self.last_message = ""
        self._loads: dict[str, int] = {}
        self._loaders: set[Loader] = set()
        self.load_errors: list[str] = []

    # -- lecture des écrans en arrière-plan (2.6.0) -------------------------------------------
    #: « 1 » : lecture directe, sans fil séparé (tests, diagnostic).
    DIRECT_ENV = "MTLM_LECTURE_DIRECTE"

    def load(
        self,
        key: str,
        compute: Callable[[Any], Any],
        show: Callable[[Any], None],
    ) -> None:
        """``compute(conn)`` dans un fil séparé, puis ``show(résultat)`` dans l'interface.
        Seule la dernière lecture demandée pour ``key`` est affichée (un clic plus récent
        l'emporte sur un calcul plus ancien)."""
        number = self._loads.get(key, 0) + 1
        self._loads[key] = number
        if os.environ.get(self.DIRECT_ENV) == "1":
            show(compute(self.ctx.conn))
            return
        loader = Loader(self.ctx.paths.database, compute)
        self._loaders.add(loader)

        def done(result: Any) -> None:
            if self._loads.get(key) == number:
                show(result)

        def failed(message: str) -> None:
            self.load_errors.append(f"{key} : {message}")
            if self._loads.get(key) == number:
                self.status(tr("Lecture impossible : {v}", v=message))

        def finished() -> None:
            self._loaders.discard(loader)
            loader.deleteLater()

        loader.done.connect(done)
        loader.failed.connect(failed)
        loader.finished.connect(finished)
        loader.start()

    def loading(self) -> bool:
        return any(loader.isRunning() for loader in self._loaders)

    def wait_loads(self, timeout_ms: int = 30_000) -> None:
        for loader in list(self._loaders):
            loader.wait(timeout_ms)

    # -- erreurs et messages --------------------------------------------------------------------
    def _show_error(self, action: str, exc: Exception) -> None:
        if self.window is not None:
            self.dialogs.error(self.window, action, str(exc))

    def status(self, text: str) -> None:
        self.last_message = text
        if self.window is not None:
            self.window.statusBar().showMessage(text)

    def on_task_finished(self, callback: Callable[[], None]) -> None:
        self._listeners.append(callback)

    # -- tâches de fond -------------------------------------------------------------------------
    @property
    def busy(self) -> bool:
        return self.runner is not None and self.runner.isRunning()

    def run_task(
        self,
        title: str,
        function: TaskFunction,
        on_success: Callable[[Any], None],
        on_message: Callable[[str], None] | None = None,
    ) -> bool:
        if self.busy:
            if self.window is not None:
                self.dialogs.info(
                    self.window,
                    title,
                    tr(
                        "Une autre tâche est en cours : attendez sa fin, ou mettez-la en pause / "
                        "annulez-la (écran Analyse)."
                    ),
                )
            return False
        self.control = TaskControl()
        runner = TaskRunner(self.ctx.paths, self.clock, function, self.control)
        self.runner = runner

        def message(text: str) -> None:
            self.status(text)
            if on_message is not None:
                on_message(text)

        def done(result: Any) -> None:
            self.status(tr("{title} : terminé.", title=title))
            on_success(result)
            self._finished()

        def failed(text: str) -> None:
            self.status(tr("{title} : échec.", title=title))
            if self.window is not None:
                self.dialogs.error(self.window, title, text)
            self._finished()

        def cancelled() -> None:
            self.status(tr("{title} : annulé (état cohérent conservé).", title=title))
            self._finished()

        runner.message.connect(message)
        runner.succeeded.connect(done)
        runner.failed.connect(failed)
        runner.cancelled.connect(cancelled)
        self.status(f"{title}…")
        runner.start()
        return True

    def _finished(self) -> None:
        for callback in self._listeners:
            callback()

    def wait(self, timeout_ms: int = 600_000) -> None:
        if self.runner is not None:
            self.runner.wait(timeout_ms)


SECTIONS: list[tuple[str, list[str]]] = [
    ("COMMENCER", ["tableau", "sources", "analyse"]),
    ("RÉSULTATS", ["explorateur", "detail", "sets", "familles", "doublons", "archives", "risques"]),
    (
        "ACTIONS",
        [
            "quarantaine",
            "organisation",
            "sources_mq",
            "robots_isoles",
            "indicateurs_isoles",
            "rapports",
        ],
    ),
    ("RÉGLAGES", ["parametres", "aide"]),
]


class MainWindow(QMainWindow):
    #: Fenêtre qui remplace celle-ci après un changement de langue.
    rebuilt: Any = None

    def __init__(self, app: UiApp, page_factories: list[Callable[[UiApp], Any]]) -> None:
        super().__init__()
        self.app = app
        self._shown: dict[str, object] = {}  # page → version de la base affichée
        app.window = self
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1320, 840)
        self.setMinimumSize(1080, 700)
        self.pages: dict[str, Any] = {}
        self.stack = QStackedWidget()
        for factory in page_factories:
            page = factory(app)
            self.pages[page.key] = page
            self.stack.addWidget(page)
        self._apply_tips()
        self._place_counts()
        self.sidebar = QListWidget()
        self.sidebar.setObjectName("navigation")
        self.sidebar.setAccessibleName(tr("Navigation entre les écrans"))
        self.sidebar.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        placed: list[str] = []
        for section, keys in SECTIONS:
            header = QListWidgetItem(tr(section))
            header.setFlags(Qt.ItemFlag.NoItemFlags)
            self.sidebar.addItem(header)
            for key in keys:
                if key in self.pages:
                    self._add_nav(key)
                    placed.append(key)
        for key in self.pages:  # écrans non classés (sécurité) : ajoutés à la fin
            if key not in placed:
                self._add_nav(key)
        self.sidebar.currentItemChanged.connect(self._on_item)
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(262)
        left = QVBoxLayout(side)
        left.setContentsMargins(14, 22, 14, 16)
        brand_row = QHBoxLayout()
        logo = HoloLogo(app_icon(128).pixmap(96, 96))  # 2.1 : logo « hologramme »
        brand = QLabel(tr("MT4 MT5\nLibrary Manager PRO"))
        brand.setObjectName("brand")
        brand_row.addWidget(logo)
        brand_row.addWidget(brand, 1)
        left.addLayout(brand_row)
        safe = QLabel(tr("🔒 Rien n'est supprimé sans votre accord"))
        safe.setObjectName("brandSub")
        left.addWidget(safe)
        left.addSpacing(6)
        left.addWidget(self.sidebar, 1)
        left.addWidget(Skyline(height=130))
        version = QLabel(tr("Version {version}", version=__version__))
        version.setObjectName("brandSub")
        left.addWidget(version)
        container = QWidget()
        container.setObjectName("central")
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(side)
        content = Backdrop()
        content.setObjectName("content")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(36, 30, 36, 22)
        content_layout.addWidget(self.stack)
        self._reveal = Reveal(self.stack)  # 2.1 : transition entre deux écrans
        layout.addWidget(content, 1)
        self.setCentralWidget(container)
        self._menu()
        self.navigate(next(iter(self.pages)))
        app.on_task_finished(self.refresh_current)
        self.statusBar().showMessage(
            tr("Prêt. Rien n'est modifié dans vos dossiers sans votre confirmation.")
        )

    def _place_counts(self) -> None:
        """Sous chaque liste, son nombre d'éléments et le nombre sélectionné (1.6.0)."""
        for page in self.pages.values():
            for table in page.findChildren(QTableWidget):
                label = getattr(table, "count_label", None)
                parent = table.parentWidget()
                layout = parent.layout() if parent is not None else None
                if label is None or layout is None or label.parent() is not None:
                    continue
                index = layout.indexOf(table)
                if index >= 0 and isinstance(layout, QVBoxLayout):
                    layout.insertWidget(index + 1, label)

    def _apply_tips(self) -> None:
        """Bulles d'aide des zones (listes, filtres) ; celles des boutons sont posées par le
        registre d'actions."""
        from mtlm.ui.bulles import WIDGET_TIPS

        for (key, attribute), text in WIDGET_TIPS.items():
            widget = getattr(self.pages.get(key), attribute, None)
            if widget is not None:
                widget.setToolTip(tr(text))

    def _add_nav(self, key: str) -> None:
        page = self.pages[key]
        item = QListWidgetItem(f"{page.icon}   {tr(page.title)}")
        item.setData(Qt.ItemDataRole.UserRole, key)
        item.setToolTip(tr(page.subtitle or page.title))
        self.sidebar.addItem(item)

    def _row_of(self, key: str) -> int:
        for row in range(self.sidebar.count()):
            if self.sidebar.item(row).data(Qt.ItemDataRole.UserRole) == key:
                return row
        raise KeyError(key)

    def _on_item(self, current: QListWidgetItem | None, _previous: object = None) -> None:
        if current is None:
            return
        key = current.data(Qt.ItemDataRole.UserRole)
        if key is None:
            return
        changed = self.stack.currentWidget() is not self.pages[key]
        self.stack.setCurrentWidget(self.pages[key])
        if changed:
            self._reveal.play()
        # 1.9.4 : on ne recharge pas une page si rien n'a changé depuis son dernier affichage
        # (sur un grand disque, recharger chaque page à chaque clic figeait l'écran).
        if self._shown.get(key) != database_version(self.app.ctx.conn):
            self.refresh_current()

    def _menu(self) -> None:
        file_menu = self.menuBar().addMenu(tr("&Aller à"))
        for index, page in enumerate(self.pages.values()):
            action = QAction(tr(page.title), self)
            if index < 9:
                action.setShortcut(QKeySequence(tr("Ctrl+{v}", v=index + 1)))
            action.triggered.connect(lambda _c=False, k=page.key: self.navigate(k))
            file_menu.addAction(action)
        file_menu.addSeparator()
        quit_action = QAction("Quitter", self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

    def current_key(self) -> str:
        page = self.stack.currentWidget()
        return str(getattr(page, "key", ""))

    def navigate(self, key: str, **kwargs: Any) -> None:
        self.sidebar.setCurrentRow(self._row_of(key))
        page = self.pages[key]
        if kwargs and hasattr(page, "show_item"):
            page.show_item(**kwargs)

    def refresh_current(self) -> None:
        page = self.stack.currentWidget()
        refresh = getattr(page, "refresh", None)
        if callable(refresh):
            refresh()
            self._shown[str(getattr(page, "key", ""))] = database_version(self.app.ctx.conn)

    def closeEvent(self, event: Any) -> None:
        # 2.6.2 : fermer pendant l'analyse l'arrête avant les doublons ; on prévient d'abord.
        if (
            self.app.busy
            and getattr(self.app.dialogs, "ask_before_close", False)
            and not self.app.dialogs.confirm(
                self,
                tr("Tâche en cours"),
                tr(
                    "Une tâche est en cours (analyse, copie…). Si vous fermez maintenant, elle "
                    "s'arrête : les doublons et la suite des résultats ne seront pas calculés "
                    "(au prochain « Tout analyser », elle reprendra où elle en était).\n\n"
                    "Fermer quand même ?"
                ),
            )
        ):
            event.ignore()
            return
        if self.app.busy and self.app.control is not None:
            self.app.control.cancel()
            self.app.wait(30_000)
        self.app.wait_loads()
        super().closeEvent(event)
