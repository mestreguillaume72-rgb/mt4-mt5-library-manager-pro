"""Point d'entrée de l'application graphique : ``mtlm-gui`` (et l'application macOS .app)."""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QApplication

from mtlm import APP_NAME, __version__
from mtlm.app.context import migration_pending, open_app, prepare_database
from mtlm.app.pipeline import STEPS
from mtlm.core.clock import Clock
from mtlm.core.errors import MtlmError
from mtlm.core.i18n import tr, tr_text
from mtlm.core.paths import AppPaths, default_paths
from mtlm.ui.base import Dialogs, QtDialogs
from mtlm.ui.pages_actions import (
    HelpPage,
    OrganizePage,
    QuarantinePage,
    ReportsPage,
    SettingsPage,
    SourcesMqPage,
)
from mtlm.ui.pages_analysis import (
    ArchivesPage,
    DuplicatesPage,
    FamiliesPage,
    RiskPage,
    SetsPage,
)
from mtlm.ui.pages_isolated import IndicatorsPage, RobotsPage
from mtlm.ui.pages_main import AnalysisPage, DashboardPage, DetailPage, ExplorerPage, SourcesPage
from mtlm.ui.theme import apply_theme
from mtlm.ui.window import MainWindow, UiApp

#: Les 13 écrans exigés par la spécification (F11) + « Sources MQ4/MQ5 » (1.4.0)
#: + « Robots isolés » et « Indicateurs isolés » (1.6.0).
PAGES = [
    DashboardPage,
    SourcesPage,
    AnalysisPage,
    ExplorerPage,
    DetailPage,
    SetsPage,
    FamiliesPage,
    DuplicatesPage,
    ArchivesPage,
    RiskPage,
    QuarantinePage,
    OrganizePage,
    SourcesMqPage,
    RobotsPage,
    IndicatorsPage,
    ReportsPage,
    SettingsPage,
    HelpPage,
]


def build_window(
    paths: AppPaths, dialogs: Dialogs | None = None, clock: Clock | None = None
) -> MainWindow:
    ctx = open_app(paths, clock)
    from mtlm.app.settings import SettingsService
    from mtlm.core.i18n import best_language, set_language

    # MTLM_LANGUE : langue imposée (tests, diagnostic) ; sinon le choix de l'utilisateur.
    chosen = os.environ.get("MTLM_LANGUE") or SettingsService(ctx.conn, ctx.journal).language()
    if chosen is None:  # premier lancement : la langue de l'ordinateur
        from PySide6.QtCore import QLocale

        chosen = best_language(QLocale.system().name())
    set_language(chosen)
    from mtlm.ui.fx import set_animations

    # MTLM_ANIMATIONS=0 : animations coupées (tests, diagnostic) ; sinon le réglage.
    forced = os.environ.get("MTLM_ANIMATIONS")
    set_animations(
        forced != "0" if forced is not None else SettingsService(ctx.conn, ctx.journal).animations()
    )
    app = UiApp(ctx, dialogs or QtDialogs(), clock)
    return MainWindow(app, list(PAGES))


def rebuild_window(old: MainWindow) -> MainWindow:
    """Reconstruit toute la fenêtre dans la langue choisie (mêmes données, même écran)."""
    current = old.current_key()
    app = UiApp(old.app.ctx, old.app.dialogs, old.app.clock)
    window = MainWindow(app, list(PAGES))
    window.setGeometry(old.geometry())
    visible = old.isVisible()
    old.hide()
    old.deleteLater()  # la base reste ouverte : la nouvelle fenêtre l'utilise
    if visible:
        window.show()
    if current in window.pages:
        window.navigate(current)
    _ALIVE[:] = [window]
    return window


#: Fenêtre ouverte (gardée en vie après une reconstruction).
_ALIVE: list[MainWindow] = []


class AutoDialogs:
    """Dialogues automatiques de l'auto-diagnostic : aucune intervention humaine."""

    def __init__(self, source: Path) -> None:
        self.source = source
        self.errors: list[str] = []

    def choose_directory(self, parent: object, title: str) -> Path | None:
        return self.source

    def save_file(self, parent: object, title: str, suggestion: str) -> Path | None:
        return None

    def confirm(self, parent: object, title: str, text: str) -> bool:
        return False  # l'auto-diagnostic ne confirme jamais d'opération d'écriture

    def info(self, parent: object, title: str, text: str) -> None:
        return None

    def error(self, parent: object, title: str, text: str) -> None:
        self.errors.append(f"{title} : {text}")

    def ask_text(self, parent: object, title: str, text: str, default: str = "") -> str | None:
        return None  # l'auto-diagnostic ne saisit rien

    def open_url(self, url: str) -> None:
        return None  # l'auto-diagnostic n'ouvre jamais le navigateur

    def choose_level(
        self,
        parent: object,
        title: str,
        text: str,
        options: list[tuple[str, str, list[str]]],
        same_label: str | None = None,
    ) -> tuple[str, bool] | None:
        return None  # l'auto-diagnostic ne déplace rien

    def choose_items(
        self, parent: object, title: str, text: str, items: list[tuple[str, str]]
    ) -> list[str] | None:
        return []  # l'auto-diagnostic ne valide jamais de lien


def autotest(source: Path, report: Path | None = None) -> int:
    """Auto-diagnostic de l'application installée (sans écran possible) : ouvre tous les écrans,
    ajoute ``source`` (lecture seule), lance toute l'analyse et vérifie les résultats. Les
    données de l'application sont placées dans un dossier temporaire supprimé à la fin."""
    import tempfile
    import time

    qt_app = QApplication.instance() or QApplication([])
    apply_theme(qt_app)  # type: ignore[arg-type]
    from mtlm.app.context import close_logs

    # Windows : un fichier ouvert (journal) ne peut pas être effacé ; le journal est fermé
    # avant le nettoyage, et un reste éventuel n'interrompt jamais l'auto-diagnostic.
    with tempfile.TemporaryDirectory(prefix="mtlm-autotest-", ignore_cleanup_errors=True) as home:
        dialogs = AutoDialogs(source)
        window = build_window(default_paths({"MTLM_HOME": home}), dialogs)
        window.show()
        pages = list(window.pages)

        def trace(text: str) -> None:
            if report is not None:  # suivi pas à pas : utile si l'auto-diagnostic se bloque
                with report.open("a", encoding="utf-8") as handle:
                    handle.write(f"[{time.strftime('%H:%M:%S')}] {text}\n")

        trace(tr("écrans ouverts ; ajout de la source"))
        window.pages["sources"].add()
        trace(tr("sources : {v} ; analyse lancée", v=window.pages["sources"].table.rowCount()))
        window.pages["analyse"].start_all()
        deadline = time.monotonic() + 20 * 60
        last = ""
        while window.app.busy:
            qt_app.processEvents()
            window.app.wait(50)
            message = window.app.last_message or ""
            if message != last:
                last = message
                trace(message)
            if time.monotonic() > deadline:
                dialogs.errors.append(tr("analyse trop longue (plus de 20 minutes) : arrêtée"))
                if window.app.control is not None:
                    window.app.control.cancel()
                break
        qt_app.processEvents()
        for key in pages:
            window.navigate(key)
            qt_app.processEvents()
        window.app.wait_loads()  # 2.6.0 : écrans lus en arrière-plan
        qt_app.processEvents()
        dialogs.errors.extend(window.app.load_errors)
        files = int(window.pages["tableau"].values["files"].text().replace(" ", "") or 0)
        log = window.pages["analyse"].log.toPlainText()
        window.app.ctx.close()
        close_logs()
    from mtlm.core.parallel import process_count, self_test

    trace(tr("calcul sur plusieurs cœurs : vérification"))
    problem = self_test()  # 2.1 : les processus de calcul démarrent dans l'application
    if problem is not None:
        dialogs.errors.append(problem)
    log += "\n" + tr("Calcul parallèle : {count} processus", count=process_count())
    ok = (
        len(pages) == len(PAGES)
        and files > 0
        and not dialogs.errors
        and log.count("✔") == len(STEPS)
    )
    lines = [
        tr(
            "Auto-diagnostic : {v} — {v2} écran(s), {files} fichier(s) analysé(s) dans {source}",
            v="RÉUSSI" if ok else "ÉCHEC",
            v2=len(pages),
            files=files,
            source=source,
        ),
        log,
        *(tr("Erreur : {error}", error=error) for error in dialogs.errors),
    ]
    text = "\n".join(lines)
    # Application fenêtrée de Windows : pas de console, le rapport va dans un fichier.
    if report is not None:
        with report.open("a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    if sys.stdout is not None:
        print(text)
    return 0 if ok else 1


def update_database_with_progress(qt_app: Any, paths: AppPaths) -> None:
    """Mise à jour de la base après une nouvelle version (2.2.1) : une fenêtre l'annonce
    pendant la sauvegarde de sécurité, au lieu d'une icône qui rebondit sans rien montrer."""
    import threading
    import time

    from PySide6.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget

    panel = QWidget()
    panel.setWindowTitle(APP_NAME)
    layout = QVBoxLayout(panel)
    label = QLabel(
        tr(
            "Mise à jour de votre bibliothèque pour la version {v}.\n\n"
            "Une sauvegarde de sécurité de la base est faite d'abord : sur une très grande "
            "bibliothèque, cela peut prendre plusieurs minutes. Ne fermez pas l'application.",
            v=__version__,
        )
    )
    label.setWordWrap(True)
    layout.addWidget(label)
    bar = QProgressBar()
    bar.setRange(0, 0)  # en cours, durée inconnue
    layout.addWidget(bar)
    elapsed = QLabel("")
    layout.addWidget(elapsed)
    panel.resize(520, 180)
    panel.show()
    errors: list[BaseException] = []

    def work() -> None:
        try:
            prepare_database(paths)
        except BaseException as exc:  # rendu au fil principal
            errors.append(exc)

    worker = threading.Thread(target=work, name="mise-a-jour-base", daemon=True)
    start = time.monotonic()
    worker.start()
    while worker.is_alive():
        qt_app.processEvents()
        seconds = int(time.monotonic() - start)
        elapsed.setText(tr("Temps écoulé : {m} min {s:02d} s", m=seconds // 60, s=seconds % 60))
        worker.join(0.05)
    panel.close()
    panel.deleteLater()
    if errors:
        raise errors[0]


def main(argv: Sequence[str] | None = None) -> int:
    args = list(argv if argv is not None else sys.argv)
    if "--autotest" in args:
        index = args.index("--autotest")
        target = Path(args[index + 1]) if len(args) > index + 1 else Path(sys.executable).parent
        report = None
        if "--rapport" in args and len(args) > args.index("--rapport") + 1:
            report = Path(args[args.index("--rapport") + 1])
        try:
            return autotest(target, report)
        except Exception as exc:  # jamais de fenêtre d'erreur bloquante : un rapport d'échec
            text = tr("Auto-diagnostic : ÉCHEC — {name} : {exc}", name=type(exc).__name__, exc=exc)
            if report is not None:
                with report.open("a", encoding="utf-8") as handle:
                    handle.write(text + "\n")
            if sys.stdout is not None:
                print(text)
            return 1
    qt_app = QApplication.instance() or QApplication(args)
    qt_app.setApplicationName(APP_NAME)
    apply_theme(qt_app)  # type: ignore[arg-type]
    qt_app.setApplicationVersion(__version__)
    paths = default_paths()
    try:
        if migration_pending(paths):
            update_database_with_progress(qt_app, paths)
        window = build_window(paths)
    except MtlmError as exc:
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.critical(None, APP_NAME, tr_text(f"Démarrage impossible : {exc}"))
        return 1
    ctx = window.app.ctx
    _ALIVE[:] = [window]
    window.show()
    code = qt_app.exec()
    ctx.close()
    return int(code)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
