"""Écrans : tableau de bord, sources, analyse, explorateur, détail fichier."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from mtlm.app.deletion import DeletionService
from mtlm.app.gather import GatherService, Level
from mtlm.app.inventory import FOLDER_KINDS, FileFilter, InventoryService
from mtlm.app.jobs import JobStore
from mtlm.app.moves import MoveError, MoveService
from mtlm.app.organize import OrganizeService, Preview
from mtlm.app.pipeline import STEPS, run_steps
from mtlm.app.presenters import (
    JOB_KIND_LABELS,
    JOB_STATE_LABELS,
    TYPE_LABELS,
    file_detail_lines,
    human_size,
)
from mtlm.app.prices import PriceService
from mtlm.app.scan import ScanService
from mtlm.app.sets import AssociationService
from mtlm.app.sources import SourceService
from mtlm.core.i18n import N_, list_sep, tr, tr_text
from mtlm.ui.base import (
    FlowLayout,
    fill_table,
    make_table,
    selected_value,
    selected_values,
    visible_selected_rows,
)
from mtlm.ui.fx import CountLabel, EnergyBar, NeonLine
from mtlm.ui.theme import glow
from mtlm.ui.window import MainWindow, UiApp


class Page(QWidget):
    key = ""
    title = ""
    icon = "•"
    subtitle = ""

    def __init__(self, app: UiApp) -> None:
        super().__init__()
        self.app = app
        self.setObjectName(f"page-{self.key}")
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(14)
        heading = QLabel(tr(self.title))
        heading.setObjectName("pageTitle")
        self.layout_.addWidget(heading)
        self.layout_.addWidget(NeonLine())
        if self.subtitle:
            sub = QLabel(tr(self.subtitle))
            sub.setObjectName("pageSubtitle")
            sub.setWordWrap(True)
            self.layout_.addWidget(sub)
        self.layout_.addSpacing(4)

    @property
    def conn(self) -> Any:
        return self.app.ctx.conn

    @property
    def win(self) -> MainWindow:
        if self.app.window is None:
            raise RuntimeError(tr("fenêtre principale non initialisée"))
        return self.app.window

    def button_row(self, *buttons: QWidget) -> FlowLayout:
        """Boutons côte à côte ; ils passent à la ligne si la fenêtre est étroite."""
        row = FlowLayout()
        for button in buttons:
            row.addWidget(button)
        self.layout_.addLayout(row)
        return row

    def btn(
        self, action_id: str, label: str, handler: Any, tooltip: str = "", role: str = ""
    ) -> QPushButton:
        return self.app.registry.button(f"{self.key}.{action_id}", label, handler, tooltip, role)

    def select_buttons(self, name: str, table: Any) -> tuple[Any, Any, Any]:
        """« Tout sélectionner », « Tout désélectionner » et le compteur de la sélection."""
        counter = QLabel(tr("0 sélectionné(s)"))
        counter.setObjectName("cardHint")
        counter.setToolTip(
            tr("Nombre de lignes choisies. Un clic sur une ligne l'ajoute ou la retire.")
        )

        def update() -> None:
            count = len(visible_selected_rows(table))
            counter.setText(tr("{count} sélectionné(s)", count=count))

        table.itemSelectionChanged.connect(update)
        setattr(self, f"counter_{name}", counter)
        return (
            self.btn(f"tout_{name}", tr("Tout sélectionner"), table.selectAll),
            self.btn(f"aucun_{name}", tr("Tout désélectionner"), table.clearSelection),
            counter,
        )

    def banner(self, text: str, kind: str = "banner") -> QFrame:
        frame = QFrame()
        frame.setObjectName(kind)
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 10, 14, 10)
        label = QLabel(text)
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(label, 1)
        self.layout_.addWidget(frame)
        return frame

    def refresh(self) -> None:
        """Recharge l'écran depuis la base (aucune donnée fictive)."""

    # ---- actions partagées (1.3.0) ------------------------------------------------------------
    def trash_with_confirmation(
        self,
        file_ids: list[int],
        origin: str,
        intro: str,
        *,
        allow_unique: bool | None = None,
    ) -> None:
        """Corbeille après confirmation ; chaque fichier est revérifié avant.

        ``allow_unique`` : ``None`` (par défaut) = les fichiers qui seraient le **seul
        exemplaire** de leur contenu sont signalés et l'utilisateur décide (deuxième
        confirmation) ; ``False`` = jamais d'exemplaire unique ; ``True`` = accord déjà donné."""
        backend = self.app.ctx.trash
        if backend is None:
            self.app.dialogs.info(
                self.win,
                tr("Corbeille"),
                tr("La mise à la Corbeille n'est disponible que sur Mac et Windows."),
            )
            return
        if not file_ids:
            self.app.dialogs.info(
                self.win, tr("Corbeille"), tr("Aucun fichier à mettre à la Corbeille.")
            )
            return
        ctx = self.app.ctx
        unique: list[int] = []
        if allow_unique is None:
            unique = DeletionService(ctx.conn, ctx.clock, ctx.journal, backend).unique_among(
                list(file_ids)
            )
        safety = (
            tr("ATTENTION : exemplaire unique, aucune copie identique n'est conservée ailleurs.")
            if allow_unique
            else tr(
                "Avant chaque fichier, l'application vérifie qu'il n'a pas changé depuis "
                "l'analyse et qu'une copie identique est conservée (comparaison octet "
                "par octet)."
            )
        )
        if unique:
            names = [
                str(r[0])
                for r in ctx.conn.execute(
                    f"SELECT name FROM file_record WHERE id IN ({','.join('?' * len(unique[:5]))})",
                    unique[:5],
                )
            ]
            safety += (
                tr(
                    "\n\n⚠️ {v} fichier(s) sont le SEUL exemplaire de leur contenu (aucune "
                    "copie identique ne restera) : ",
                    v=len(unique),
                )
                + ", ".join(names)
                + (" …" if len(unique) > 5 else "")
                + tr(". Vous pourrez choisir de les supprimer aussi juste après.")
            )
        from mtlm.app.companions import CompanionService

        needed = CompanionService(ctx.conn, ctx.clock, ctx.journal).needed_by(list(file_ids))
        if needed:
            lines = [
                tr(
                    "• fichier n°{file_id} est utilisé par : {v}",
                    file_id=file_id,
                    v=", ".join(users[:3]),
                )
                + (" …" if len(users) > 3 else "")
                for file_id, users in list(needed.items())[:8]
            ]
            intro += tr(
                "\n\n⚠️ ATTENTION : des outils ont besoin de ces fichiers (indicateur "
                "appelé, DLL, bibliothèque ou include). Sans eux, ils risquent de ne "
                "plus fonctionner :\n"
            ) + "\n".join(lines)
        if not self.app.dialogs.confirm(
            self,
            tr("Mettre à la Corbeille"),
            tr(
                "{intro}\n\n{v} fichier(s) iront dans la Corbeille : récupérables tant "
                "qu'elle n'est pas vidée (bouton « Remettre en place » dans l'écran "
                "Quarantaine).\n\n{safety}\n\nContinuer ?",
                intro=intro,
                v=len(file_ids),
                safety=safety,
            ),
        ):
            self.app.status(tr("Rien n'a été mis à la Corbeille."))
            return
        ids = list(file_ids)
        accept_unique = bool(allow_unique)
        if unique:
            accept_unique = self.app.dialogs.confirm(
                self,
                tr("Exemplaires uniques"),
                tr(
                    "Supprimer AUSSI les {v} exemplaire(s) unique(s) ? Ils iront dans la "
                    "Corbeille (récupérables tant qu'elle n'est pas vidée), mais aucune "
                    "autre copie n'existe.\n\nOui : tout ce que vous avez choisi part à la "
                    "Corbeille.\nNon : seuls les fichiers qui ont une copie identique "
                    "ailleurs partent.",
                    v=len(unique),
                ),
            )
            if not accept_unique:
                left = set(unique)
                ids = [f for f in ids if f not in left]
                if not ids:
                    self.app.status(tr("Rien n'a été mis à la Corbeille."))
                    return

        def work(ctx: Any, _control: Any, _report: Any) -> Any:
            return DeletionService(ctx.conn, ctx.clock, ctx.journal, backend).trash(
                ids, origin, allow_unique=accept_unique
            )

        def done(result: Any) -> None:
            lines = [
                tr(
                    "{trashed} fichier(s) mis à la Corbeille ({v}).",
                    trashed=result.trashed,
                    v=human_size(result.trashed_bytes),
                )
            ]
            if result.refused:
                lines.append(tr("{v} fichier(s) laissé(s) en place :", v=len(result.refused)))
                lines += [
                    tr("• fichier n°{f} : {why}", f=f, why=why) for f, why in result.refused[:10]
                ]
            self.app.dialogs.info(self.win, tr("Corbeille"), "\n".join(lines))
            self.refresh()

        self.app.run_task(tr("Corbeille"), work, done)

    def trash_selected(self, table: Any, origin: str, what: str = N_("fichier(s)")) -> None:
        """Bouton « Mettre à la Corbeille » d'un écran : les lignes choisies (colonne N°)."""
        what = tr(what)
        chosen = [int(v) for v in selected_values(table) if v.isdigit()]
        if not chosen:
            self.app.dialogs.info(
                self.win,
                tr("Corbeille"),
                tr("Cliquez d'abord sur les {what} à mettre à la Corbeille.", what=what),
            )
            return
        names = [
            str(r[0])
            for r in self.conn.execute(
                f"SELECT rel_path FROM file_record WHERE id IN ({','.join('?' * len(chosen[:5]))})",
                chosen[:5],
            )
        ]
        intro = tr("{v} {what} choisi(s) : ", v=len(chosen), what=what) + ", ".join(names)
        if len(chosen) > 5:
            intro += " …"
        self.trash_with_confirmation(chosen, origin, intro)

    def propose_folder(
        self,
        title: str,
        explanation: str,
        make_preview: Callable[[OrganizeService, Path], Preview],
    ) -> None:
        """Proposition de dossier : aperçu, puis copie vérifiée seulement si vous validez."""
        chosen = self.app.dialogs.choose_directory(
            self,
            tr("{title} : où créer le dossier ? (en dehors de vos bibliothèques)", title=title),
        )
        if chosen is None:
            return
        ctx = self.app.ctx
        service = OrganizeService(ctx.conn, ctx.clock, ctx.journal, ctx.paths)
        preview = make_preview(service, chosen)
        shown = service.items(preview.plan_id, limit=15)
        skipped = (
            tr(
                "\n{excluded_duplicates} copie(s) identique(s) non recopiée(s).",
                excluded_duplicates=preview.excluded_duplicates,
            )
            if preview.excluded_duplicates
            else ""
        )
        listing = "\n".join(f"   {target}" for _f, target, _s, _c in shown)
        more = "\n   …" if preview.items > len(shown) else ""
        if not self.app.dialogs.confirm(
            self,
            title,
            tr(
                "PROPOSITION — rien n'est encore copié.\n\n{explanation}\n\nNouveau dossier "
                ": {destination}\n{items} fichier(s), {v}.{skipped}\n\nAperçu "
                ":\n{listing}{more}\n\nValider et copier ? (copie vérifiée ; vos originaux "
                "ne bougent pas)",
                explanation=explanation,
                destination=preview.destination,
                items=preview.items,
                v=human_size(preview.total_bytes),
                skipped=skipped,
                listing=listing,
                more=more,
            ),
        ):
            self.app.status(tr("Proposition non validée : rien n'a été copié."))
            return
        plan_id, token, destination = preview.plan_id, preview.token, preview.destination

        def work(ctx: Any, control: Any, _report: Any) -> Any:
            return OrganizeService(ctx.conn, ctx.clock, ctx.journal, ctx.paths).execute(
                plan_id, token, control=control
            )

        def done(result: Any) -> None:
            text = tr(
                "{verified} fichier(s) copié(s) et vérifié(s) dans\n{destination}",
                verified=result.verified,
                destination=destination,
            )
            if result.stopped_reason:
                text += tr("\n\nArrêt : {stopped_reason}", stopped_reason=result.stopped_reason)
            self.app.dialogs.info(self.win, title, text)
            self.refresh()

        self.app.run_task(title, work, done)


class ClickCard(QFrame):
    """Carte entièrement cliquable (en plus de son bouton, pour le clavier)."""

    def __init__(self, on_click: Any = None) -> None:
        super().__init__()
        self._on_click = on_click
        if on_click is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event: Any) -> None:
        if self._on_click is not None and event.button() == Qt.MouseButton.LeftButton:
            self._on_click()
        super().mouseReleaseEvent(event)


def card(on_click: Any = None) -> QFrame:
    frame = ClickCard(on_click)
    frame.setObjectName("card")
    glow(frame, None)
    return frame


def restyle(widget: QWidget) -> None:
    """Réapplique la feuille de style après un changement de propriété (état d'une carte)."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ")


# ---------------------------------------------------------------------------------------------
class DashboardPage(Page):
    key, title, icon = "tableau", "Accueil", "🏠"
    subtitle = (
        "Rangez et analysez votre bibliothèque MetaTrader en 3 étapes — sans jamais "
        "toucher à vos fichiers d'origine."
    )

    def __init__(self, app: UiApp) -> None:
        super().__init__(app)
        self.empty = QLabel()
        self.empty.setObjectName("muted")
        self.empty.setWordWrap(True)
        # --- les 3 étapes ---------------------------------------------------------------
        steps = QHBoxLayout()
        steps.setSpacing(14)
        self.step_cards: list[QFrame] = []
        self.step_numbers: list[QLabel] = []
        self.step_status: list[QLabel] = []
        definitions = [
            (
                "1",
                tr("Ma bibliothèque"),
                tr(
                    "Choisissez le dossier qui contient vos robots, indicateurs et SET. Il "
                    "est seulement lu."
                ),
                self.btn(
                    "ajouter",
                    tr("📁  Choisir un dossier…"),
                    self.add_source,
                    tr("Ajouter un dossier à analyser (lecture seule)."),
                    role="big",
                ),
            ),
            (
                "2",
                tr("Analyser"),
                tr(
                    "Inventaire, empreintes, reconnaissance des robots, SET, familles et "
                    "doublons — automatiquement."
                ),
                self.btn(
                    "analyser",
                    tr("▶  Tout analyser"),
                    self.analyse_all,
                    tr("Lance toutes les étapes d'analyse."),
                    role="big",
                ),
            ),
            (
                "3",
                tr("Résultats"),
                tr(
                    "Vérifiez les associations robot ↔ SET, les doublons, puis rangez votre "
                    "bibliothèque."
                ),
                self.btn(
                    "resultats",
                    tr("✨  Voir les résultats"),
                    self.open_results,
                    tr("Ouvre les associations robot ↔ SET."),
                    role="big",
                ),
            ),
        ]
        for number, title, text, button in definitions:
            frame = card()
            box = QVBoxLayout(frame)
            box.setContentsMargins(18, 16, 18, 16)
            box.setSpacing(8)
            top = QHBoxLayout()
            circle = QLabel(number)
            circle.setObjectName("stepNumber")
            circle.setAlignment(Qt.AlignmentFlag.AlignCenter)
            heading = QLabel(title)
            heading.setObjectName("sectionTitle")
            top.addWidget(circle)
            top.addWidget(heading, 1)
            box.addLayout(top)
            desc = QLabel(text)
            desc.setObjectName("cardText")
            desc.setWordWrap(True)
            box.addWidget(desc, 1)
            status = QLabel("")
            box.addWidget(status)
            box.addWidget(button)
            steps.addWidget(frame, 1)
            self.step_cards.append(frame)
            self.step_numbers.append(circle)
            self.step_status.append(status)
        self.layout_.addLayout(steps)
        # --- progression de l'analyse en cours -------------------------------------------
        self.progress_card = card()
        progress_box = QVBoxLayout(self.progress_card)
        progress_box.setContentsMargins(18, 12, 18, 12)
        self.progress_text = QLabel("")
        self.progress = EnergyBar()
        self.progress.setRange(0, 0)
        progress_row = QHBoxLayout()
        progress_row.addWidget(self.progress, 1)
        progress_row.addWidget(self.btn("pause", tr("⏸  Pause"), self.toggle_pause, role="ghost"))
        progress_row.addWidget(self.btn("annuler", tr("Annuler"), self.cancel, role="danger"))
        progress_box.addWidget(self.progress_text)
        progress_box.addLayout(progress_row)
        self.progress_card.setVisible(False)
        self.layout_.addWidget(self.progress_card)
        # --- résumé en phrases + chiffres clés --------------------------------------------
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        self.layout_.addWidget(self.summary)
        self.layout_.addWidget(self.empty)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.values: dict[str, QLabel] = {}
        tiles = [
            ("robots", tr("🤖  Robots, indicateurs, scripts"), "sets", tr("Voir")),
            ("sets", tr("🧾  Fichiers SET"), "sets", tr("Voir")),
            ("assoc_strong", tr("✅  SET reliés avec certitude"), "sets", tr("Voir")),
            ("assoc_check", tr("🟠  SET en vrac à relier"), "sets", tr("Vérifier")),
            ("dup_groups", tr("👯  Groupes de doublons exacts"), "doublons", tr("Voir")),
            (
                "reclaim",
                tr("♻️  Copies en trop (quarantaine possible)"),
                "quarantaine",
                tr("Traiter"),
            ),
            ("families", tr("🧬  Familles de robots"), "familles", tr("Voir")),
            ("files", tr("📄  Fichiers analysés"), "explorateur", tr("Explorer")),
        ]
        self.tiles: dict[str, QFrame] = {}
        self.hints: dict[str, QLabel] = {}
        for i, (key, label, target, action) in enumerate(tiles):
            frame = card(lambda t=target: self.win.navigate(t))
            box = QVBoxLayout(frame)
            box.setContentsMargins(22, 18, 22, 16)
            box.setSpacing(6)
            caption = QLabel(label)
            caption.setObjectName("cardTitle")
            value = CountLabel("—")  # 2.1 : le chiffre défile jusqu'à sa valeur
            value.setObjectName("cardValue")
            value.setAccessibleName(label)
            go = self.btn(
                f"voir_{key}", f"{action} →", lambda t=target: self.win.navigate(t), role="ghost"
            )
            row = QHBoxLayout()
            row.addWidget(value, 1)
            row.addWidget(go)
            hint = QLabel("")
            hint.setObjectName("cardHint")
            box.addWidget(caption)
            box.addLayout(row)
            box.addWidget(hint)
            grid.addWidget(frame, i // 4, i % 4)
            self.values[key] = value
            self.tiles[key] = frame
            self.hints[key] = hint
        self.layout_.addLayout(grid)
        # Valeurs secondaires (lues par les tests et le résumé).
        for key in (
            "sources",
            "size",
            "missing",
            "hashed",
            "hash_todo",
            "in_archives",
            "in_archives_tools",
            "protected",
            "assoc_ok",
            "orphans",
            "quarantined",
            "stock_value",
        ):
            self.values[key] = QLabel("—")
        self.layout_.addStretch(1)
        self.button_row(
            self.btn(
                "dossiers_vides",
                tr("🧹  Dossiers vides et dossiers en trop"),
                self.open_folder_cleanup,
            ),
            self.btn("actualiser", tr("Actualiser"), self.refresh, role="ghost"),
        )
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(400)

    # -- actions --------------------------------------------------------------------------------
    def add_source(self) -> None:
        self.win.pages["sources"].add()
        self.refresh()

    def analyse_all(self) -> None:
        self.win.pages["analyse"].start_all()
        self._tick()

    def open_folder_cleanup(self) -> None:
        """2.7.1 : accès direct à la recherche des dossiers vides (écran Doublons)."""
        self.win.navigate("doublons")
        page: Any = self.win.pages["doublons"]
        page.show_tab(page.TAB_EMPTY)

    def open_results(self) -> None:
        self.win.navigate("sets")

    def toggle_pause(self) -> None:
        control = self.app.control
        if not self.app.busy or control is None:
            return
        if control.paused:
            control.resume()
        else:
            control.pause()
        self._tick()

    def cancel(self) -> None:
        if self.app.busy and self.app.control is not None:
            self.app.control.cancel()

    def _tick(self) -> None:
        busy = self.app.busy
        self.progress_card.setVisible(busy)
        if busy:
            paused = self.app.control is not None and self.app.control.paused
            text = (
                tr("En pause — cliquez sur « Pause » pour reprendre.")
                if paused
                else (self.app.last_message or tr("Analyse en cours…"))
            )
            self.progress_text.setText(f"⏳  {text}")

    def _apply_tones(self, values: dict[str, Any], analysed: bool) -> None:
        """Ton de chaque carte KPI selon les données réelles : vert = en ordre,
        ambre = action recommandée, bleu = information."""
        attention = {
            "assoc_check": tr("à vérifier"),
            "dup_groups": tr("doublons exacts"),
            "reclaim": tr("copies en trop"),
        }
        for key, frame in self.tiles.items():
            if not analysed:
                tone, hint = "", ""
            elif key in attention:
                busy = int(values[key]) > 0
                tone = "warning" if busy else "success"
                hint = tr("Action recommandée") if busy else tr("Tout est en ordre")
            elif key == "assoc_strong":
                tone, hint = ("success", tr("Reliés avec preuves")) if values[key] else ("", "")
            else:
                tone, hint = "info", ""
            frame.setProperty("tone", tone)
            self.hints[key].setText(hint)
            restyle(frame)
            glow(frame, tone or None, 55)

    def refresh(self) -> None:
        """2.6.0 : chiffres lus en arrière-plan (au démarrage et après chaque analyse, la
        fenêtre reste utilisable sur une très grande bibliothèque)."""
        ctx = self.app.ctx
        self.app.load("tableau", lambda conn: _dashboard_data(conn, ctx), self._show)

    def _show(self, data: dict[str, Any]) -> None:
        values, stock, analysed = data["values"], data["stock"], data["analysed"]
        for key, value in values.items():
            self.values[key].setText(fmt(value) if isinstance(value, int) else str(value))
        self._apply_tones(values, analysed > 0)
        self.values["stock_value"].setText(stock.text)
        self._show_rest(data)

    def _show_rest(self, data: dict[str, Any]) -> None:
        stats, sources, analysed = data["stats"], data["sources"], data["analysed"]
        values, stock = data["values"], data["stock"]
        self.hints["families"].setText(
            tr(
                "Valeur du stock : {value} ({priced} avec prix)",
                value=stock.text,
                priced=fmt(stock.priced),
            )
            if stock.priced
            else tr("Prix : à indiquer dans Familles")
        )
        if values["in_archives"]:
            self.hints["files"].setText(tr("+ {v} dans les archives", v=fmt(values["in_archives"])))
        # États des 3 étapes.
        done = [sources > 0, analysed > 0, values["assoc_ok"] > 0 or values["quarantined"] > 0]
        texts = [
            tr("✓  {sources} dossier(s) ajouté(s)", sources=sources) if sources else tr("À faire"),
            tr("✓  {v} fichier(s) analysé(s)", v=fmt(stats.files))
            if analysed
            else (
                tr("⚠  Analyse inachevée : relancez « Tout analyser »")
                if data["incomplete"]
                else (tr("Prêt à lancer") if sources else tr("Ajoutez d'abord un dossier"))
            ),
            tr("✓  Résultats consultés")
            if done[2]
            else (tr("Prêt") if analysed else tr("Après l'analyse")),
        ]
        current = next((i for i, d in enumerate(done) if not d), None)
        for i, frame in enumerate(self.step_cards):
            state = "done" if done[i] else ("current" if i == current else "")
            frame.setProperty("state", state)
            self.step_numbers[i].setProperty("state", "done" if done[i] else "")
            self.step_numbers[i].setText("✓" if done[i] else str(i + 1))
            self.step_status[i].setText(texts[i])
            self.step_status[i].setObjectName("badgeOk" if done[i] else "badgeTodo")
            for widget in (frame, self.step_numbers[i], self.step_status[i]):
                restyle(widget)
            glow(frame, "success" if done[i] else ("info" if i == current else None), 60)
        if sources == 0:
            self.empty.setText(
                tr(
                    "Aucune source n'est encore ajoutée. Commencez par l'étape 1 : rien ne "
                    "sera modifié dans vos dossiers."
                )
            )
            self.summary.setText("")
        else:
            self.empty.setText(
                tr("Toutes les valeurs proviennent de l'analyse réelle de vos dossiers.")
            )
            if analysed:
                self.summary.setText(
                    tr(
                        "<b>Votre bibliothèque</b> : {v} fichiers ({v2})",
                        v=fmt(stats.files),
                        v2=values["size"],
                    )
                    + self._archives_sentence(values)
                    + tr(
                        ", dont <b>{v}</b> robots, indicateurs ou scripts et <b>{v2}</b> SET. "
                        "<b>{v3}</b> SET en vrac ou mal rangé(s) attendent que vous validiez "
                        "leur robot ; <b>{v4}</b> copie(s) en trop peuvent être mises en "
                        "quarantaine.",
                        v=fmt(int(values["robots"])),
                        v2=fmt(int(values["sets"])),
                        v3=fmt(int(values["assoc_check"])),
                        v4=fmt(int(values["reclaim"])),
                    )
                    + self._placement_sentence(data["set_counts"], data["linked_counts"])
                )
            elif data["incomplete"]:
                self.summary.setText(incomplete_text())
            else:
                self.summary.setText(tr("Étape suivante : cliquez sur <b>« Tout analyser »</b>."))
        self._tick()

    @staticmethod
    def _archives_sentence(values: dict[str, Any]) -> str:
        inside = int(values["in_archives"])
        text = ""
        if inside:
            text = tr(
                " + <b>{v}</b> fichier(s) lu(s) dans les archives (dont {v2} robots, "
                "indicateurs ou SET)",
                v=fmt(inside),
                v2=fmt(int(values["in_archives_tools"])),
            )
        protected = int(values.get("protected", 0))
        if protected:
            text += list_sep() + tr(
                "🔒 <b>{v}</b> archive(s) protégée(s) par mot de passe", v=fmt(protected)
            )
        return text

    @staticmethod
    def _placement_sentence(counts: dict[str, int], linked: dict[str, int]) -> str:
        text = ""
        if sum(counts.values()):
            text += tr(
                "<br><b>SET</b> : <b>{v}</b> rangé(s) avec leur robot, <b>{v2}</b> en "
                "vrac dont le robot a été retrouvé, <b>{v3}</b> dans le dossier Presets "
                "de MetaTrader, <b>{v4}</b> rangé(s) avec un autre robot (peut-être mal "
                "rangés), <b>{v5}</b> sans robot trouvé.",
                v=fmt(counts["avec_son_robot"]),
                v2=fmt(counts["en_vrac"]),
                v3=fmt(counts["dossier_standard"]),
                v4=fmt(counts["avec_autre_robot"]),
                v5=fmt(counts["orphelins"]),
            )
        if sum(linked.values()):
            text += tr(
                "<br><b>Images, sons, documents, modèles, DLL</b> : <b>{v}</b> rangé(s) "
                "avec leur outil, <b>{v2}</b> en vrac dont l'outil a été retrouvé, "
                "<b>{v3}</b> dans le dossier MetaTrader prévu, <b>{v4}</b> rangé(s) avec "
                "un autre outil, <b>{v5}</b> sans outil trouvé.",
                v=fmt(linked["avec_son_robot"]),
                v2=fmt(linked["en_vrac"]),
                v3=fmt(linked["dossier_standard"]),
                v4=fmt(linked["avec_autre_robot"]),
                v5=fmt(linked["sans_outil"]),
            )
        return text


def incomplete_text() -> str:
    return tr(
        "<b>L'analyse ne s'est pas terminée</b> (application fermée ou analyse annulée en "
        "cours de route) : les doublons et une partie des résultats ne sont pas encore "
        "calculés. Cliquez sur <b>« Tout analyser »</b> : elle reprend où elle en était, "
        "sans tout relire, et laissez-la aller jusqu'à la fin."
    )


def _dashboard_data(conn: Any, ctx: Any) -> dict[str, Any]:
    """Tous les chiffres du tableau de bord (lus hors de l'interface)."""
    from mtlm.app.companions import CompanionService

    def count(sql: str) -> int:
        return int(conn.execute(sql).fetchone()[0] or 0)

    stats = InventoryService(conn).stats()
    sources = count("SELECT count(*) FROM source_root WHERE status <> 'removed'")
    analysed = count("SELECT count(*) FROM job WHERE kind = 'duplicates' AND state = 'completed'")
    values: dict[str, Any] = {
        "sources": sources,
        "files": stats.files,
        "size": human_size(stats.total_bytes),
        "missing": stats.missing,
        "hashed": stats.by_hash_state.get("validated", 0),
        "hash_todo": sum(v for k, v in stats.by_hash_state.items() if k != "validated"),
        "robots": count(
            "SELECT count(*) FROM file_analysis WHERE detected_type IN"
            " ('ea', 'indicator', 'script')"
        ),
        "sets": count("SELECT count(*) FROM set_file"),
        "assoc_strong": count(
            "SELECT count(DISTINCT set_file_id) FROM association"
            " WHERE level = 'forte' AND user_decision <> 'rejected'"
            " OR user_decision = 'accepted'"
        ),
        "assoc_check": AssociationService(conn, ctx.clock, ctx.journal).to_review_count(),
        "assoc_ok": count("SELECT count(*) FROM association WHERE user_decision = 'accepted'"),
        "orphans": count(
            "SELECT count(*) FROM set_file sf WHERE NOT EXISTS (SELECT 1"
            " FROM association a WHERE a.set_file_id = sf.file_id)"
        ),
        "families": count("SELECT count(*) FROM file_family"),
        "dup_groups": count("SELECT count(*) FROM duplicate_group"),
        "reclaim": count(
            "SELECT count(*) FROM duplicate_member WHERE admissible_for_quarantine = 1"
        ),
        "quarantined": count("SELECT count(*) FROM file_record WHERE in_quarantine = 1"),
        "protected": count(
            "SELECT count(*) FROM archive_scan a JOIN file_record f ON f.id = a.file_id"
            " WHERE f.presence = 'present' AND (a.status = 'encrypted' OR EXISTS"
            " (SELECT 1 FROM archive_entry e WHERE e.archive_file_id = a.file_id"
            "  AND (e.status = 'encrypted' OR e.is_encrypted = 1)))"
        ),
        "in_archives": count(
            "SELECT count(*) FROM archive_entry e JOIN file_record f"
            " ON f.id = e.archive_file_id WHERE f.presence = 'present' AND e.is_dir = 0"
        ),
        "in_archives_tools": count(
            "SELECT count(*) FROM archive_entry e JOIN file_record f"
            " ON f.id = e.archive_file_id WHERE f.presence = 'present' AND e.is_dir = 0"
            " AND (lower(e.inner_path) LIKE '%.mq4' OR lower(e.inner_path) LIKE '%.mq5'"
            " OR lower(e.inner_path) LIKE '%.ex4' OR lower(e.inner_path) LIKE '%.ex5'"
            " OR lower(e.inner_path) LIKE '%.set')"
        ),
    }
    return {
        "stats": stats,
        "sources": sources,
        "analysed": analysed,
        # 2.6.2 : fichiers déjà inventoriés mais analyse jamais allée jusqu'aux doublons
        # (fermeture de l'application ou annulation en cours de route).
        "incomplete": analysed == 0 and stats.files > 0,
        "values": values,
        "stock": PriceService(conn, ctx.clock, ctx.journal).stock_value(),
        "set_counts": AssociationService(conn, ctx.clock, ctx.journal).placement_counts(),
        "linked_counts": CompanionService(conn, ctx.clock, ctx.journal).placement_counts(),
    }


# ---------------------------------------------------------------------------------------------
class SourcesPage(Page):
    key, title, icon = "sources", "Mes dossiers", "📁"
    subtitle = (
        "Les dossiers de votre bibliothèque MetaTrader. L'analyse les lit seulement : "
        "rien n'y est écrit, renommé ni déplacé."
    )

    def __init__(self, app: UiApp) -> None:
        super().__init__(app)
        self.banner(
            tr(
                "Les dossiers sources sont lus en <b>lecture seule</b> : l'application "
                "n'y écrit, ne renomme et ne déplace rien. Seule exception, à votre "
                "demande et après confirmation : les fichiers que <b>vous</b> choisissez "
                "de mettre à la <b>Corbeille</b> (récupérables)."
            ),
            "bannerSafe",
        )
        self.table = make_table(
            ["N°", tr("Nom"), tr("Chemin"), tr("État"), tr("Dernier inventaire")],
            badge_columns=(3,),
            noun="dossier",
        )
        self.layout_.addWidget(self.table, 1)
        self.button_row(
            self.btn("ajouter", tr("Ajouter un dossier…"), self.add),
            self.btn("metatrader", tr("Ajouter les dossiers MetaTrader trouvés…"), self.add_found),
            self.btn("inventorier", tr("Inventorier la source choisie"), self.scan_selected),
            self.btn(
                "retirer",
                tr("Retirer la source choisie"),
                self.remove,
                tr("Retire la source de l'application ; aucun fichier n'est supprimé."),
            ),
            self.btn("actualiser", tr("Actualiser"), self.refresh),
        )

    def _service(self) -> SourceService:
        ctx = self.app.ctx
        return SourceService(ctx.conn, ctx.clock, ctx.journal, ctx.paths)

    def refresh(self) -> None:
        fill_table(
            self.table,
            [
                (
                    s.id,
                    s.display_name,
                    s.path,
                    s.status,
                    tr("tâche {last_scan_job_id}", last_scan_job_id=s.last_scan_job_id)
                    if s.last_scan_job_id
                    else "jamais",
                )
                for s in self._service().list()
            ],
        )

    def add(self) -> None:
        folder = self.app.dialogs.choose_directory(self, tr("Choisir un dossier à analyser"))
        if folder is None:
            return
        source = self._service().add(folder)
        self.app.status(tr("Source n° {id} ajoutée : {path}", id=source.id, path=source.path))
        self.refresh()

    def add_found(self) -> None:
        """Dossiers MQL4/MQL5 de MetaTrader trouvés sur l'ordinateur : l'utilisateur coche ceux
        à ajouter."""
        from mtlm.app.mtfolders import metatrader_folders
        from mtlm.core.errors import MtlmError

        known = {str(r.path) for r in self._service().list()}
        found = [p for p in metatrader_folders() if str(p) not in known]
        if not found:
            self.app.dialogs.info(
                self.win,
                tr("Dossiers MetaTrader"),
                tr(
                    "Aucun nouveau dossier MetaTrader (MQL4 ou MQL5) trouvé à l'emplacement "
                    "habituel sur cet ordinateur. Utilisez « Ajouter un dossier… »."
                ),
            )
            return
        picked = self.app.dialogs.choose_items(
            self,
            tr("Dossiers MetaTrader trouvés"),
            tr(
                "Ces dossiers de MetaTrader ont été trouvés sur cet ordinateur. Cochez "
                "ceux à ajouter (rien n'y sera modifié)."
            ),
            [(str(p), str(p)) for p in found],
        )
        added, refused = 0, []
        for folder in picked or []:
            try:
                self._service().add(Path(folder))
                added += 1
            except MtlmError as exc:
                refused.append(str(exc))
        if refused:
            self.app.dialogs.info(self.win, tr("Dossiers MetaTrader"), "\n".join(refused[:5]))
        self.app.status(tr("{added} dossier(s) MetaTrader ajouté(s).", added=added))
        self.refresh()

    def _selected(self) -> int | None:
        value = selected_value(self.table)
        if value is None:
            self.app.dialogs.info(self.win, tr("Sources"), tr("Sélectionnez d'abord une source."))
            return None
        return int(value)

    def remove(self) -> None:
        source_id = self._selected()
        if source_id is None:
            return
        if self.app.dialogs.confirm(
            self,
            tr("Retirer la source"),
            tr(
                "Retirer cette source de l'application ?\nAucun fichier ne sera supprimé "
                "ni modifié."
            ),
        ):
            self._service().remove(source_id)
            self.refresh()

    def scan_selected(self) -> None:
        source_id = self._selected()
        if source_id is None:
            return

        def work(ctx: Any, control: Any, report: Any) -> str:
            summary = ScanService(ctx.conn, ctx.clock, ctx.journal).scan(
                source_id,
                control=control,
                progress=lambda s: report(tr("Inventaire : {seen} fichier(s)…", seen=s.seen)),
            )
            return tr(
                "{seen} vus, {new} nouveaux, {errors} erreur(s)",
                seen=summary.seen,
                new=summary.new,
                errors=summary.errors,
            )

        self.app.run_task(
            tr("Inventaire"), work, lambda r: self.app.status(tr("Inventaire : {r}", r=r))
        )


# ---------------------------------------------------------------------------------------------
class AnalysisPage(Page):
    key, title, icon = "analyse", "Analyse", "🔎"
    subtitle = (
        "Lancez l'analyse complète ou certaines étapes. Vous pouvez mettre en pause, "
        "reprendre ou annuler à tout moment sans risque."
    )

    def __init__(self, app: UiApp) -> None:
        super().__init__(app)
        box = QGroupBox(tr("Étapes (chacune ne refait que ce qui a changé)"))
        steps_layout = QVBoxLayout(box)
        self.checks: dict[str, QCheckBox] = {}
        for step in STEPS:
            check = QCheckBox(tr(step.label))
            check.setChecked(True)
            check.setObjectName(f"analyse.etape.{step.key}")
            steps_layout.addWidget(check)
            self.checks[step.key] = check
        self.decompress = QCheckBox(
            tr("Décompresser les archives (ZIP, RAR, 7z…) et mettre l'archive à la Corbeille")
        )
        self.decompress.setObjectName("analyse.decompresser")
        self.decompress.setChecked(self._decompress_setting())
        self.decompress.toggled.connect(self._on_decompress)
        steps_layout.addWidget(self.decompress)
        self.layout_.addWidget(box)
        self.button_row(
            self.btn("lancer", tr("Lancer les étapes cochées"), self.start_selected),
            self.btn("tout", tr("Tout analyser"), self.start_all),
            self.btn("pause", tr("Pause"), self.pause),
            self.btn("reprendre", tr("Reprendre"), self.resume),
            self.btn(
                "annuler",
                tr("Annuler"),
                self.cancel,
                tr("Arrête à un point sûr : aucun état incohérent."),
            ),
        )
        self.progress = EnergyBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.current = QLabel(tr("Aucune analyse en cours."))
        self.layout_.addWidget(self.progress)
        self.layout_.addWidget(self.current)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setObjectName("analyse.journal")
        self.layout_.addWidget(self.log, 1)
        self.jobs = make_table(
            [tr("Tâche"), tr("Type"), tr("État"), tr("Traités"), tr("Erreurs"), tr("Créée le")],
            badge_columns=(2,),
            noun=tr("tâche"),
        )
        self.layout_.addWidget(self.jobs, 1)
        self.button_row(
            self.btn("erreurs", tr("Voir les erreurs de la tâche choisie"), self.show_errors),
            self.btn("zero", tr("Recommencer l'analyse à zéro…"), self.reset_all),
        )

    def _decompress_setting(self) -> bool:
        from mtlm.app.settings import SettingsService

        return bool(SettingsService(self.conn, self.app.ctx.journal).get("archives.decompresser"))

    def _on_decompress(self, checked: bool) -> None:
        from mtlm.app.settings import SettingsService

        if checked and not self.app.dialogs.confirm(
            self,
            tr("Décompresser les archives"),
            tr(
                "À chaque analyse, chaque archive lue sans problème (ZIP, RAR, 7z, TAR, "
                "GZ…) sera décompressée dans un nouveau dossier à son nom, à côté "
                "d'elle. Chaque fichier extrait est vérifié par son empreinte ; "
                "l'archive part ensuite à la Corbeille du Mac (récupérable), seulement "
                "si tout est vérifié. Les archives protégées par mot de passe, abîmées "
                "ou piégées ne sont jamais touchées.\n\nActiver ?"
            ),
        ):
            self.decompress.blockSignals(True)
            self.decompress.setChecked(False)
            self.decompress.blockSignals(False)
            return
        SettingsService(self.conn, self.app.ctx.journal).set(
            "archives.decompresser", 1 if checked else 0
        )
        self.app.status(
            tr("Les archives seront décompressées à la prochaine analyse.")
            if checked
            else tr("Les archives seront seulement lues, sans rien extraire.")
        )

    def refresh(self) -> None:
        self.decompress.blockSignals(True)
        self.decompress.setChecked(self._decompress_setting())
        self.decompress.blockSignals(False)
        jobs = JobStore(self.conn, self.app.ctx.clock).recent(30)
        fill_table(
            self.jobs,
            [
                (
                    j.id,
                    tr(JOB_KIND_LABELS.get(j.kind, j.kind)),
                    tr(JOB_STATE_LABELS.get(j.state, j.state)),
                    j.progress_done,
                    j.errors_count,
                    j.created_at,
                )
                for j in jobs
            ],
        )
        if not self.app.busy:
            self.progress.setRange(0, 1)
            self.progress.setValue(0)
            if not self.log.toPlainText():
                self.show_last_analysis()

    def show_last_analysis(self) -> None:
        """Journal vide (application rouverte, langue changée) : rappel de la dernière
        analyse, dans la langue actuelle. Les résultats, eux, sont toujours dans la base."""
        row = self.conn.execute(
            "SELECT max(finished_at) FROM job WHERE state = 'completed'"
            " AND kind IN ('scan', 'hash', 'duplicates')"
        ).fetchone()
        if row is None or row[0] is None:
            return
        files = self.conn.execute(
            "SELECT count(*) FROM file_record WHERE presence = 'present'"
        ).fetchone()[0]
        when = str(row[0])[:16].replace("T", " ")
        self.log.setPlainText(
            tr(
                "Dernière analyse terminée le {when} (UTC) : {files} fichier(s). Les "
                "résultats sont conservés : Tableau de bord, Robots et SET, Familles, "
                "Doublons… Relancez l'analyse seulement si vos fichiers ont changé.",
                when=when,
                files=f"{int(files):,}".replace(",", " "),
            )
        )
        self.current.setText(tr("Analyse terminée."))

    def reset_all(self) -> None:
        """Efface les résultats d'analyse (jamais les fichiers), puis propose de relancer."""
        if self.app.busy:
            self.app.dialogs.info(
                self.win,
                tr("Recommencer à zéro"),
                tr("Une tâche est en cours : attendez qu'elle finisse."),
            )
            return
        if not self.app.dialogs.confirm(
            self,
            tr("Recommencer l'analyse à zéro"),
            tr(
                "Les résultats de l'analyse précédente seront effacés : empreintes, "
                "archives lues, robots et indicateurs reconnus, SET et vos décisions "
                "d'association, familles, doublons.\n\nRIEN n'est touché sur le disque. "
                "Restent conservés : vos dossiers ajoutés, les paramètres, le journal, "
                "la quarantaine, la Corbeille (« Remettre en place » reste possible) et "
                "les dossiers créés.\n\nEffacer les résultats ?"
            ),
        ):
            self.app.status(tr("Rien n'a été effacé."))
            return
        from mtlm.app.reset import ResetService

        summary = ResetService(self.conn, self.app.ctx.journal).reset()
        self.log.appendPlainText(
            tr(
                "Résultats d'analyse effacés ({reread} fichier(s) à relire, {forgotten} "
                "fichier(s) disparu(s) oublié(s)).",
                reread=summary.files_to_reread,
                forgotten=summary.files_forgotten,
            )
        )
        self.refresh()
        if self.app.dialogs.confirm(
            self,
            tr("Recommencer l'analyse à zéro"),
            tr("Les résultats sont effacés. Lancer « Tout analyser » maintenant ?"),
        ):
            self.start_all()

    def start_all(self) -> None:
        for check in self.checks.values():
            check.setChecked(True)
        self.start_selected()

    def start_selected(self) -> None:
        keys = [k for k, c in self.checks.items() if c.isChecked()]
        if not keys:
            self.app.dialogs.info(self.win, tr("Analyse"), tr("Cochez au moins une étape."))
            return

        def work(ctx: Any, control: Any, report: Any) -> list[tuple[str, str]]:
            return run_steps(ctx, keys, control, report)

        def done(results: list[tuple[str, str]]) -> None:
            for label, summary in results:
                self.log.appendPlainText(tr("✔ {label} : {summary}", label=label, summary=summary))
            self.current.setText(tr("Analyse terminée."))

        if self.app.run_task(tr("Analyse"), work, done, self.current.setText):
            self.progress.setRange(0, 0)  # indéterminé pendant le travail
            labels = [tr(step.label) for step in STEPS if step.key in keys]
            self.log.appendPlainText(tr("▶ Étapes lancées : {v}", v=", ".join(labels)))

    def pause(self) -> None:
        if self.app.busy and self.app.control is not None:
            self.app.control.pause()
            self.current.setText(tr("En pause — cliquez sur « Reprendre »."))
        else:
            self.current.setText(tr("Aucune tâche en cours."))

    def resume(self) -> None:
        if self.app.control is not None:
            self.app.control.resume()
            self.current.setText(tr("Reprise…"))

    def cancel(self) -> None:
        if self.app.busy and self.app.control is not None:
            self.app.control.cancel()
            self.current.setText(tr("Annulation demandée : arrêt au prochain point sûr."))
        else:
            self.current.setText(tr("Aucune tâche en cours."))

    def show_errors(self) -> None:
        value = selected_value(self.jobs)
        if value is None:
            self.app.dialogs.info(self.win, tr("Erreurs"), tr("Sélectionnez une tâche."))
            return
        service = InventoryService(self.conn)
        kind = self.conn.execute("SELECT kind FROM job WHERE id = ?", (int(value),)).fetchone()
        if kind is not None and kind[0] == "hash":
            groups = service.hash_error_summary()
            text = "\n\n".join(
                tr(
                    "{count} fichier(s) : {message}\n   exemple : {example}",
                    count=count,
                    message=tr_text(message),
                    example=example,
                )
                for message, count, example in groups
            )
            if any(
                "not permitted" in m.casefold() or "permission" in m.casefold()
                for m, _c, _e in groups
            ):
                text += tr(
                    "\n\nmacOS refuse la lecture : donnez à l'application l'« Accès complet au "
                    "disque » (Réglages Système → Confidentialité et sécurité → Accès "
                    "complet au disque → + → l'application), puis relancez l'analyse."
                )
            self.app.dialogs.info(
                self.win,
                tr("Erreurs de la tâche {value}", value=value),
                text or tr("Aucune erreur d'empreinte."),
            )
            return
        errors = service.errors(int(value))
        text = "\n".join(f"{e.rel_path or '(racine)'} : {e.message}" for e in errors)
        self.app.dialogs.info(
            self.win,
            tr("Erreurs de la tâche {value}", value=value),
            text or tr("Aucune erreur pour cette tâche."),
        )


# ---------------------------------------------------------------------------------------------
class ExplorerPage(Page):
    key, title, icon = "explorateur", "Explorer", "🗂"
    subtitle = (
        "Tous les fichiers analysés. Cherchez par nom de fichier (les accents sont ignorés) et "
        "filtrez par type ou plateforme ; double-cliquez pour le détail."
    )
    PAGE_SIZE = 500

    def __init__(self, app: UiApp) -> None:
        super().__init__(app)
        form = QFormLayout()
        self.text = QLineEdit()
        self.text.setPlaceholderText(
            tr("Nom du fichier ou du dossier (sans tenir compte des accents)")
        )
        self.text.returnPressed.connect(self.search)
        self.ext = QLineEdit()
        self.ext.setPlaceholderText(tr("ex. mq4 ex4 set"))
        self.kind = QComboBox()
        self.kind.addItem(tr("Tous les types"), None)
        for key, label in TYPE_LABELS.items():
            self.kind.addItem(tr(label), key)
        self.platform = QComboBox()
        for label, value in (
            (tr("Toutes plateformes"), None),
            ("MT4", "mt4"),
            ("MT5", "mt5"),
            (tr("Inconnue"), "unknown"),
        ):
            self.platform.addItem(label, value)
        self.missing = QCheckBox(tr("Fichiers disparus uniquement"))
        form.addRow(tr("Recherche"), self.text)
        form.addRow(tr("Extensions"), self.ext)
        form.addRow(tr("Type"), self.kind)
        form.addRow(tr("Plateforme"), self.platform)
        form.addRow("", self.missing)
        self.layout_.addLayout(form)
        self.button_row(
            self.btn("rechercher", tr("Rechercher"), self.search),
            self.btn("precedente", tr("Page précédente"), self.previous),
            self.btn("suivante", tr("Page suivante"), self.next),
            self.btn("detail", tr("Afficher le détail"), self.open_detail),
        )
        # 2.2.3 : les dossiers dont le NOM correspond sont listés à part, avec leur contenu ;
        # un double-clic montre leurs fichiers.
        self.folders_label = QLabel()
        self.folders_label.setObjectName("cardHint")
        self.layout_.addWidget(self.folders_label)
        self.folders = make_table(
            [tr("Dossier"), tr("Contenu"), tr("Fichiers"), tr("Emplacement")],
            noun=tr("dossier"),
        )
        self.folders.setMaximumHeight(220)
        self.folders.setVisible(False)
        self.folders.doubleClicked.connect(lambda _i: self.open_folder())
        self.layout_.addWidget(self.folders)
        self.button_row(
            self.btn("ouvrir_dossier", tr("Voir les fichiers de ce dossier"), self.open_folder),
            self.btn(
                "dossier_du_fichier",
                tr("Ouvrir le dossier du fichier choisi"),
                self.open_file_folder,
            ),
            self.btn("dossier_parent", tr("Dossier au-dessus"), self.folder_up),
            self.btn("tous_dossiers", tr("Revenir à tous les dossiers"), self.leave_folder),
        )
        self._folder: tuple[int, str] | None = None
        self._folder_rows: list[tuple[int, str]] = []
        self.counter = QLabel()
        self.layout_.addWidget(self.counter)
        self.table = make_table(
            ["N°", tr("Nom"), tr("Type"), tr("Plateforme"), tr("Taille"), tr("Dossier")],
            badge_columns=(2,),
            multi=True,
            noun="fichier",
        )
        self.table.doubleClicked.connect(lambda _i: self.open_detail())
        from mtlm.ui.extfilter import ExtFilter

        self.layout_.addWidget(ExtFilter(self.table, 1))
        self.layout_.addWidget(self.table, 1)
        self.button_row(
            *self.select_buttons("fichiers", self.table),
            self.btn(
                "corbeille",
                tr("Mettre les fichiers choisis à la Corbeille"),
                lambda: self.trash_selected(self.table, "explorateur"),
            ),
        )
        # 2.5.0 : rassembler les fichiers (ou leurs dossiers entiers) dans un nouveau dossier.
        self.button_row(
            self.btn(
                "rassembler",
                tr("Rassembler dans un nouveau dossier…"),
                self.gather,
                role="primary",
            ),
            self.btn(
                "annuler_rassemblement",
                tr("Annuler le dernier rassemblement"),
                self.undo_gather,
            ),
        )
        self._cursors: list[int] = [0]

    def _filter(self) -> FileFilter:
        if self._folder is not None:
            # dossier ouvert : on consulte TOUT ce qu'il contient (sous-dossiers compris) ;
            # la recherche et les filtres ont servi à le trouver (2.5.0)
            return FileFilter(
                presence="missing" if self.missing.isChecked() else "present",
                folder=self._folder,
            )
        return FileFilter(
            extensions=tuple(self.ext.text().replace(",", " ").split()),
            presence="missing" if self.missing.isChecked() else "present",
            text=self.text.text().strip() or None,
            detected_type=self.kind.currentData(),
            platform=self.platform.currentData(),
            names_only=True,
        )

    def _load_folders(self) -> None:
        text = self.text.text().strip()
        matches = InventoryService(self.conn).folders_matching(text) if text else []
        self._folder_rows = [(m.root_id, m.rel_dir) for m in matches]
        labels = {
            "ea": tr("robot(s)"),
            "indicator": tr("indicateur(s)"),
            "script": tr("script(s)"),
            "set": "SET",
            "other": tr("autre(s) fichier(s)"),
        }
        fill_table(
            self.folders,
            [
                (
                    m.name,
                    " · ".join(f"{m.kinds[k]} {labels[k]}" for k in FOLDER_KINDS if m.kinds.get(k)),
                    m.files,
                    m.rel_dir,
                )
                for m in matches
            ],
        )
        self.folders.setVisible(bool(matches))
        self.folders_label.setText(
            tr(
                "{v} dossier(s) dont le nom correspond à « {v2} » (double-cliquez pour voir "
                "leurs fichiers). Les fichiers listés plus bas sont ceux dont le NOM correspond : "
                "un fichier n'apparaît pas juste parce qu'il est rangé dans un de ces dossiers.",
                v=len(matches),
                v2=text,
            )
            if matches
            else ""
        )

    # ---- rassembler (2.5.0) -----------------------------------------------------------------
    def _gather_service(self) -> GatherService:
        ctx = self.app.ctx
        return GatherService(ctx.conn, ctx.clock, ctx.journal, ctx.trash)

    def _choose_units(self, gather: GatherService) -> list[Level] | None:
        """Pour chaque fichier choisi : le fichier seul ou un de ses dossiers au-dessus.
        Les dossiers choisis dans la liste des dossiers sont pris en entier."""
        units: list[Level] = [
            gather.folder_level(*self._folder_rows[index.row()])
            for index in self.folders.selectionModel().selectedRows()
            if index.row() < len(self._folder_rows)
        ]
        files = [int(v) for v in selected_values(self.table) if v.isdigit()]
        same: int | None = None  # niveau appliqué aux fichiers suivants
        for number, file_id in enumerate(files):
            levels = gather.levels(file_id)
            if same is not None:
                units.append(levels[min(same, len(levels) - 1)])
                continue
            options = [
                (
                    str(depth),
                    tr("Le fichier seul : {name}", name=level.name)
                    if not level.is_folder
                    else tr(
                        "Tout le dossier « {name} » ({files} fichier(s), {size})",
                        name=level.name,
                        files=level.files,
                        size=human_size(level.size),
                    ),
                    gather.contents(level),
                )
                for depth, level in enumerate(levels)
            ]
            left = len(files) - number - 1
            answer = self.app.dialogs.choose_level(
                self,
                tr("Jusqu'où remonter ?"),
                tr(
                    "« {path} » : que prendre ? Cliquez sur un choix pour voir à droite tout "
                    "ce qu'il contient (dossiers et sous-dossiers), puis validez.",
                    path=levels[0].rel,
                ),
                options,
                tr("Faire pareil pour les {v} autre(s) fichier(s) choisi(s)", v=left)
                if left
                else None,
            )
            if answer is None:
                return None
            depth = int(answer[0])
            units.append(levels[depth])
            if answer[1]:
                same = depth
        return units

    def gather(self) -> None:
        gather = self._gather_service()
        if not (self.folders.selectionModel().selectedRows() or selected_values(self.table)):
            self.app.dialogs.info(
                self.win,
                tr("Rassembler"),
                tr("Cliquez d'abord sur les fichiers (ou les dossiers) à rassembler."),
            )
            return
        units = self._choose_units(gather)
        if not units:
            return
        parent = self.app.dialogs.choose_directory(self, tr("Où créer le nouveau dossier ?"))
        if parent is None:
            return
        name = self.app.dialogs.ask_text(
            self.win,
            tr("Nouveau dossier"),
            tr("Nom du nouveau dossier :"),
            self.text.text().strip(),
        )
        if not name:
            return
        mode = self.app.dialogs.choose_items(
            self,
            tr("Déplacer ou copier ?"),
            tr("Cochez UN choix."),
            [
                (
                    "move",
                    tr(
                        "Déplacer (rien n'est dupliqué ; annulable ; le dossier doit être dans "
                        "une de vos bibliothèques)"
                    ),
                ),
                ("copy", tr("Copier (les originaux restent en place ; copies vérifiées)")),
            ],
        )
        if mode is None or len(mode) != 1:
            if mode is not None:
                self.app.dialogs.info(
                    self.win, tr("Rassembler"), tr("Cochez un seul choix : rien n'est fait.")
                )
            return
        try:
            plan = gather.plan(units, str(parent), name, mode[0])
        except MoveError as exc:
            self.app.dialogs.info(self.win, tr("Rassembler"), str(exc))
            return
        if not plan.movable:
            reasons = "\n".join(f"• {i.from_rel} : {i.problem}" for i in plan.refused[:10])
            self.app.dialogs.info(
                self.win, tr("Rassembler"), tr("Rien à rassembler :") + "\n" + reasons
            )
            return
        lines = [
            f"• {i.from_rel}  →  {i.target.decode('utf-8', 'replace')}" for i in plan.movable[:8]
        ]
        if len(plan.movable) > 8:
            lines.append("…")
        refused = (
            tr("\n\n{v} fichier(s) laissé(s) en place :", v=len(plan.refused))
            + "\n"
            + "\n".join(f"• {i.from_rel} : {i.problem}" for i in plan.refused[:5])
            if plan.refused
            else ""
        )
        verb = tr("déplacé(s)") if plan.mode == "move" else tr("copié(s)")
        if not self.app.dialogs.confirm(
            self,
            tr("Rassembler"),
            tr(
                "{v} fichier(s) seront {verb} dans « {folder} » :\n{lines}{refused}\n\n"
                "Rien n'est jamais écrasé. Continuer ?",
                v=len(plan.movable),
                verb=verb,
                folder=plan.folder,
                lines="\n".join(lines),
                refused=refused,
            ),
        ):
            self.app.status(tr("Rien n'a été rassemblé."))
            return
        trash = self.app.ctx.trash

        def work(ctx: Any, control: Any, _report: Any) -> Any:
            return GatherService(ctx.conn, ctx.clock, ctx.journal, trash).execute(plan, control)

        def done(result: Any) -> None:
            text = tr(
                "{v} fichier(s) {verb} dans « {folder} ».",
                v=result.done,
                verb=verb,
                folder=plan.folder,
            )
            if result.failed:
                text += "\n" + tr("{v} échec(s) :", v=len(result.failed)) + "\n"
                text += "\n".join(f"• {path} : {why}" for path, why in result.failed[:10])
            self.app.dialogs.info(self.win, tr("Rassembler"), text)
            self.search()

        self.app.run_task(tr("Rassembler"), work, done)

    def undo_gather(self) -> None:
        ctx = self.app.ctx
        moves = MoveService(ctx.conn, ctx.clock, ctx.journal, ctx.trash)
        batch = moves.last_batch("gather")
        if batch is None:
            self.app.dialogs.info(self.win, tr("Rassembler"), tr("Aucun rassemblement à annuler."))
            return
        result = moves.undo(batch)
        text = tr("{v} fichier(s) remis à leur place.", v=result.moved)
        if result.failed:
            text += "\n" + "\n".join(f"• {p} : {why}" for p, why in result.failed[:10])
        self.app.dialogs.info(self.win, tr("Rassembler"), text)
        self.search()

    def open_folder(self) -> None:
        rows = self.folders.selectionModel().selectedRows()
        if not rows:
            self.app.dialogs.info(self.win, tr("Dossier"), tr("Cliquez d'abord sur un dossier."))
            return
        self._folder = self._folder_rows[rows[0].row()]
        self._cursors = [0]
        self._load()

    def open_file_folder(self) -> None:
        """Consulter : tout ce que contient le dossier du fichier choisi (sous-dossiers
        compris)."""
        value = selected_value(self.table)
        if value is None or not value.isdigit():
            self.app.dialogs.info(
                self.win, tr("Dossier"), tr("Cliquez d'abord sur un fichier de la liste.")
            )
            return
        row = self.conn.execute(
            "SELECT root_id, rel_path FROM file_record WHERE id = ?", (int(value),)
        ).fetchone()
        if row is None:
            return
        self._folder = (int(row[0]), str(row[1]).rpartition("/")[0])
        self._cursors = [0]
        self._load()

    def folder_up(self) -> None:
        """Consulter le dossier au-dessus de celui qui est ouvert."""
        if self._folder is None:
            self.app.dialogs.info(
                self.win,
                tr("Dossier"),
                tr("Ouvrez d'abord un dossier (celui d'un fichier ou de la liste des dossiers)."),
            )
            return
        root_id, rel = self._folder
        if not rel:
            self.app.status(tr("Vous êtes déjà en haut de la bibliothèque."))
            return
        self._folder = (root_id, rel.rpartition("/")[0])
        self._cursors = [0]
        self._load()

    def leave_folder(self) -> None:
        self._folder = None
        self._cursors = [0]
        self._load()

    def _load(self) -> None:
        service = InventoryService(self.conn)
        flt = self._filter()
        rows = service.page(flt, after_id=self._cursors[-1], limit=self.PAGE_SIZE)
        total = service.count(flt)
        kinds: dict[int, tuple[str, str]] = {}
        if rows:
            marks = ",".join("?" * len(rows))
            for file_id, detected, platform in self.conn.execute(
                f"SELECT file_id, detected_type, platform FROM file_analysis"
                f" WHERE file_id IN ({marks})",
                [r.id for r in rows],
            ):
                kinds[int(file_id)] = (detected, platform)
        fill_table(
            self.table,
            [
                (
                    r.id,
                    r.name,
                    tr(TYPE_LABELS.get(kinds.get(r.id, ("", ""))[0], tr("non analysé"))),
                    {"mt4": "MT4", "mt5": "MT5"}.get(kinds.get(r.id, ("", ""))[1], "—"),
                    human_size(r.size),
                    r.rel_path.rpartition("/")[0] or "(racine)",
                )
                for r in rows
            ],
        )
        start = (len(self._cursors) - 1) * self.PAGE_SIZE
        self.counter.setText(
            (
                tr("Dans le dossier « {v} » : ", v=self._folder[1] or "/")
                if self._folder is not None
                else ""
            )
            + tr(
                "{total} fichier(s) correspondant(s) — affichés {v} à {v2}",
                total=total,
                v=start + 1 if rows else 0,
                v2=start + len(rows),
            )
        )
        self._last = rows[-1].id if rows else self._cursors[-1]
        self._full = len(rows) == self.PAGE_SIZE

    def refresh(self) -> None:
        self._load()

    def search(self) -> None:
        self._cursors = [0]
        self._folder = None  # une nouvelle recherche porte sur tous les dossiers
        self._load_folders()
        self._load()

    def next(self) -> None:
        if getattr(self, "_full", False):
            self._cursors.append(self._last)
            self._load()

    def previous(self) -> None:
        if len(self._cursors) > 1:
            self._cursors.pop()
            self._load()

    def open_detail(self) -> None:
        value = selected_value(self.table)
        if value is None:
            self.app.dialogs.info(self.win, tr("Détail"), tr("Sélectionnez un fichier."))
            return
        self.win.navigate("detail", file_id=int(value))


# ---------------------------------------------------------------------------------------------
class DetailPage(Page):
    key, title, icon = "detail", "Détail d'un fichier", "📄"
    subtitle = (
        "Tout ce que l'application sait d'un fichier, avec ses preuves et ses limites (rien "
        "n'est inventé)."
    )

    def __init__(self, app: UiApp) -> None:
        super().__init__(app)
        row = QHBoxLayout()
        self.file_id = QSpinBox()
        self.file_id.setRange(1, 2_000_000_000)
        self.file_id.setAccessibleName(tr("Numéro du fichier"))
        row.addWidget(QLabel(tr("Fichier n°")))
        row.addWidget(self.file_id)
        row.addStretch(1)
        self.layout_.addLayout(row)
        self.button_row(
            self.btn("afficher", tr("Afficher"), self.show_current),
            self.btn("famille", tr("Voir sa famille"), self.open_family),
            self.btn("associations", tr("Voir ses associations SET"), self.open_sets),
        )
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setObjectName("detail.texte")
        self.layout_.addWidget(self.text, 1)

    def show_item(self, file_id: int) -> None:
        self.file_id.setValue(file_id)
        self.show_current()

    def show_current(self) -> None:
        lines = file_detail_lines(self.conn, self.file_id.value())
        self.text.setPlainText(
            "\n".join(tr_text(line) for line in lines)
            if lines
            else tr("Fichier {v} inconnu.", v=self.file_id.value())
        )

    def refresh(self) -> None:
        if self.text.toPlainText():
            self.show_current()

    def open_family(self) -> None:
        self.win.navigate("familles", file_id=self.file_id.value())

    def open_sets(self) -> None:
        self.win.navigate("sets", file_id=self.file_id.value())


def with_count(table: QWidget) -> QWidget:
    """Une liste et son nombre d'éléments en dessous (pour un onglet)."""
    page = QWidget()
    box = QVBoxLayout(page)
    box.setContentsMargins(0, 0, 0, 0)
    box.addWidget(table, 1)
    label = getattr(table, "count_label", None)
    if label is not None:
        box.addWidget(label)
    return page


def two_columns(left: QWidget, right: QWidget) -> QWidget:
    container = QWidget()
    layout = QHBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    for side in (left, right):
        label = getattr(side, "count_label", None)
        if label is None:
            layout.addWidget(side, 1)
            continue
        column = QWidget()
        box = QVBoxLayout(column)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(side, 1)
        box.addWidget(label)
        layout.addWidget(column, 1)
    return container
