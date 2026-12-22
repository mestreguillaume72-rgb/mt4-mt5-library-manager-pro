"""Écrans : SET et associations, familles/versions, doublons et similarités."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from mtlm.app.archive_dups import KIND_LABELS as ARCHIVE_DUP_LABELS
from mtlm.app.archive_dups import ArchiveDupGroup, ArchiveDuplicateService
from mtlm.app.archives import ArchiveService
from mtlm.app.companions import DEPENDENCY_LABELS, KIND_LABELS, CompanionService
from mtlm.app.companions import PLACEMENT_LABELS as LINK_PLACEMENTS
from mtlm.app.deletion import DeletionResult, DeletionService
from mtlm.app.duplicates import DuplicateService
from mtlm.app.empty_dirs import EmptyFolder, EmptyFolderService
from mtlm.app.families import TYPE_LABELS, FamilyService
from mtlm.app.folder_dups import FolderDuplicateService, FolderGroup
from mtlm.app.moves import MoveError, MoveService
from mtlm.app.presenters import RELATION_LABELS, human_size
from mtlm.app.prices import PriceService
from mtlm.app.redundant_dirs import RedundantFolder, RedundantFolderService
from mtlm.app.risk import LEVEL_LABELS as RISK_LABELS
from mtlm.app.risk import RiskService
from mtlm.app.sets import (
    PLACEMENT_LABELS,
    TO_PROCESS,
    AssociationError,
    AssociationService,
    SetService,
    certainty_label,
)
from mtlm.core.clock import iso_utc
from mtlm.core.i18n import tr, tr_text
from mtlm.ui.base import (
    FlowLayout,
    fill_table,
    finish_fill,
    make_table,
    selected_value,
    selected_values,
)
from mtlm.ui.extfilter import ExtFilter
from mtlm.ui.pages_main import Page, incomplete_text, two_columns, with_count
from mtlm.ui.window import UiApp

DECISIONS = {"none": "non décidée", "accepted": "ACCEPTÉE", "rejected": "rejetée"}
POLARITY = {"pour": "+ pour", "contre": "− contre", "incertitude": "? incertitude"}
EVIDENCE_LABELS = {
    "couverture_parametres": "Paramètres en commun",
    "compatibilite_types": "Types de valeurs compatibles",
    "valeurs_par_defaut": "Valeurs par défaut identiques",
    "parametres_inconnus_du_robot": "Paramètres inconnus du robot",
    "parametres_inaccessibles": "Paramètres du robot illisibles (EX4/EX5 seul)",
    "similarite_noms": "Ressemblance des noms de fichiers",
    "nom_du_robot_dans_le_set": "Nom du robot écrit dans le SET par MetaTrader",
    "crees_ensemble": "Créés ensemble (même date, petit lot de fichiers)",
    "emplacement": "Emplacement",
    "plateforme": "Plateforme MT4 / MT5",
    "lien_manuel": "Relié par vous",
}

#: Mots des détails de preuves (2.6.0 : affichés en clair et traduits, au lieu de
#: « {'communs': 3, 'parametres_set': 10} »).
DETAIL_KEYS = {
    "communs": "en commun",
    "parametres_set": "paramètres du SET",
    "parametres_robot": "paramètres du robot",
    "exemples": "exemples",
    "parametres_lus_dans": "paramètres lus dans",
    "compatibles": "compatibles",
    "verifies": "vérifiés",
    "incompatibles": "incompatibles",
    "identiques": "identiques",
    "inconnus": "inconnus du robot",
    "constat": "constat",
    "fichiers_du_lot": "fichiers du lot",
    "motif": "motif",
    "explication": "explication",
    "ecart_max": "écart maximal",
    "ecrit_dans_le_set": "écrit dans le SET",
    "robot": "robot",
    "set": "SET",
}


def detail_text(detail: object) -> str:
    """Détail d'une preuve en mots, dans la langue choisie."""
    if not isinstance(detail, dict):
        return tr_text(str(detail))
    parts = []
    for key, value in detail.items():
        if isinstance(value, list | tuple):
            shown = ", ".join(str(v) for v in value) or "—"
        elif isinstance(value, float):
            shown = f"{value:g}"
        else:
            shown = tr_text(str(value))
        parts.append(f"{tr(DETAIL_KEYS.get(str(key), str(key)))} : {shown}")
    return tr_text(" ; ".join(parts))


class SetsPage(Page):
    key, title, icon = "sets", "Robots et SET", "🤖"
    subtitle = (
        "Pour chaque SET, les robots correspondants proposés avec un score et des preuves. "
        "Rien n'est validé sans vous : acceptez ou rejetez."
    )

    def __init__(self, app: UiApp) -> None:
        super().__init__(app)
        filters = QHBoxLayout()
        self.only_orphans = QCheckBox("SET orphelins uniquement")
        self.only_orphans.stateChanged.connect(lambda _s: self.refresh())
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Filtrer par nom de SET…"))
        self.search.returnPressed.connect(self.refresh)
        self.placement = QComboBox()
        self.placement.setAccessibleName(tr("Placement des SET"))
        for label, value in (
            (tr("À traiter : en vrac, mal rangés, sans robot"), "a_traiter"),
            (tr("Tous les SET"), None),
            (tr(PLACEMENT_LABELS["avec_son_robot"]), "avec_son_robot"),
            (tr(PLACEMENT_LABELS["en_vrac"]), "en_vrac"),
            (tr(PLACEMENT_LABELS["avec_autre_robot"]), "avec_autre_robot"),
            (tr(PLACEMENT_LABELS["dossier_standard"]), "dossier_standard"),
        ):
            self.placement.addItem(label, value)
        self.placement.currentIndexChanged.connect(lambda _i: self.refresh())
        filters.addWidget(self.search)
        filters.addWidget(self.placement)
        filters.addWidget(self.only_orphans)
        self.layout_.addLayout(filters)
        self.sets = make_table(
            ["N°", "SET", tr("Format"), tr("Paramètres"), tr("Associations"), tr("Placement")],
            badge_columns=(5,),
            multi=True,
            noun="SET",
        )
        self.sets.itemSelectionChanged.connect(self.load_selected)
        self.params = make_table(
            [tr("Paramètre"), tr("Valeur brute"), tr("Normalisée"), tr("Type"), tr("Optimisation")],
            noun=tr("paramètre"),
        )
        self.layout_.addWidget(two_columns(self.sets, self.params), 2)
        self.assoc = make_table(
            [
                "N°",
                tr("Score"),
                tr("Certitude"),
                tr("Décision"),
                tr("Placement"),
                tr("Outil (robot, indicateur…)"),
            ],
            badge_columns=(2, 3, 4),
            multi=True,
            noun="association",
        )
        self.assoc.itemSelectionChanged.connect(self.load_evidence)
        self.evidence = QPlainTextEdit()
        self.evidence.setReadOnly(True)
        self.evidence.setObjectName("sets.preuves")
        self.layout_.addWidget(two_columns(self.assoc, self.evidence), 2)
        compare_row = QHBoxLayout()
        self.compare_with = QSpinBox()
        self.compare_with.setRange(1, 2_000_000_000)
        self.compare_with.setAccessibleName(tr("SET à comparer"))
        compare_row.addWidget(QLabel(tr("Comparer le SET choisi avec le SET n°")))
        compare_row.addWidget(self.compare_with)
        compare_row.addStretch(1)
        self.layout_.addLayout(compare_row)
        self.button_row(
            *self.select_buttons("sets", self.sets),
            self.btn(
                "accepter_meilleure",
                tr("Accepter la meilleure proposition des SET choisis"),
                self.accept_best,
            ),
            self.btn(
                "corbeille",
                tr("Mettre les SET choisis à la Corbeille"),
                lambda: self.trash_selected(self.sets, "sets", "SET"),
            ),
        )
        self.button_row(
            *self.select_buttons("associations", self.assoc),
            self.btn("accepter", tr("Accepter l'association"), lambda: self.decide("accepted")),
            self.btn("rejeter", tr("Rejeter l'association"), lambda: self.decide("rejected")),
            self.btn("annuler", tr("Annuler ma décision"), lambda: self.decide("none")),
            self.btn("comparer", tr("Comparer"), self.compare),
            self.btn("actualiser", tr("Actualiser"), self.refresh),
        )
        self.button_row(
            self.btn("relier", tr("Relier le SET choisi à un robot…"), self.link_manually),
            self.btn(
                "ranger", tr("Ranger les SET choisis avec leur robot (déplacer)…"), self.move_sets
            ),
            self.btn("annuler_rangement", tr("Annuler le dernier rangement"), self.undo_move),
        )
        self._robot_filter: int | None = None

    def _assoc(self) -> AssociationService:
        ctx = self.app.ctx
        return AssociationService(ctx.conn, ctx.clock, ctx.journal)

    def show_item(self, file_id: int) -> None:
        """Depuis le détail d'un fichier : SET du fichier, ou SET associés au robot."""
        is_set = self.conn.execute(
            "SELECT 1 FROM set_file WHERE file_id = ?", (file_id,)
        ).fetchone()
        self._robot_filter = None if is_set else file_id
        self.refresh()
        if is_set:
            self._select_set(file_id)

    def _select_set(self, file_id: int) -> None:
        finish_fill(self.sets)
        for row in range(self.sets.rowCount()):
            item = self.sets.item(row, 0)
            if item is not None and int(item.text()) == file_id:
                self.sets.clearSelection()  # sélection « au clic » : selectRow inverserait
                self.sets.selectRow(row)
                return

    def refresh(self) -> None:
        sql = (
            "SELECT f.id, f.rel_path, sf.format, sf.param_count,"
            " (SELECT count(*) FROM association a WHERE a.set_file_id = f.id)"
            " FROM set_file sf JOIN file_record f ON f.id = sf.file_id"
            " WHERE f.presence = 'present'"
        )
        params: list[object] = []
        if self.only_orphans.isChecked():
            sql += " AND NOT EXISTS (SELECT 1 FROM association a WHERE a.set_file_id = f.id)"
        if self.search.text().strip():
            sql += " AND f.rel_path LIKE ?"
            params.append(f"%{self.search.text().strip()}%")
        if self._robot_filter is not None:
            sql += " AND f.id IN (SELECT set_file_id FROM association WHERE robot_file_id = ?)"
            params.append(self._robot_filter)
        rows = self.conn.execute(sql + " ORDER BY f.rel_path LIMIT 5000", params).fetchall()
        placements = self._assoc().placements()
        wanted = self.placement.currentData()
        fill_table(
            self.sets,
            [
                (
                    *r,
                    tr(
                        tr(PLACEMENT_LABELS.get(placements.get(int(r[0]), ""), "sans robot trouvé"))
                    ),
                )
                for r in rows
                if wanted is None
                or (wanted == "a_traiter" and placements.get(int(r[0]), "en_vrac") in TO_PROCESS)
                or placements.get(int(r[0])) == wanted
            ],
        )
        self.load_selected()

    def _set_id(self) -> int | None:
        value = selected_value(self.sets)
        return int(value) if value else None

    def load_selected(self) -> None:
        set_id = self._set_id()
        if set_id is None:
            fill_table(self.params, [])
            fill_table(self.assoc, [])
            self.evidence.clear()
            return
        ctx = self.app.ctx
        doc = SetService(ctx.conn, ctx.clock, ctx.journal).document(set_id)
        fill_table(
            self.params,
            [
                (
                    p.name,
                    p.raw_value,
                    p.normalized_value,
                    p.estimated_type,
                    ""
                    if p.opt_start is None
                    else f"{'oui' if p.opt_enabled else 'non'} : {p.opt_start} → "
                    f"{p.opt_stop} ({p.opt_step})",
                )
                for p in (doc.params if doc else [])
            ],
        )
        rows = self._assoc().find(set_file_id=set_id, limit=50)
        fill_table(
            self.assoc,
            [
                (
                    a.id,
                    a.score,
                    certainty_label(a.level, a.score),
                    tr(DECISIONS[a.user_decision]),
                    tr(PLACEMENT_LABELS[a.placement]),
                    a.robot_path,
                )
                for a in rows
            ],
        )
        self.evidence.setPlainText(
            tr("Sélectionnez une association pour voir ses preuves.")
            if rows
            else tr("Aucun robot correspondant trouvé (SET orphelin).\n\nPourquoi ?\n")
            + tr_text(self._assoc().why_orphan(set_id))
        )

    def _assoc_id(self) -> int | None:
        value = selected_value(self.assoc)
        return int(value) if value else None

    def load_evidence(self) -> None:
        assoc_id = self._assoc_id()
        if assoc_id is None:
            return
        lines = [
            tr(
                "{v} — {v2} (poids {weight:g}, valeur {value:.2f}) : {detail}",
                v=tr(POLARITY[polarity]),
                v2=tr(EVIDENCE_LABELS.get(kind, kind)),
                weight=weight,
                value=value,
                detail=detail_text(detail),
            )
            for kind, weight, value, polarity, detail in self._assoc().evidence(assoc_id)
        ]
        self.evidence.setPlainText("\n".join(lines))

    def decide(self, decision: str) -> None:
        assoc_ids = [int(v) for v in selected_values(self.assoc)]
        if not assoc_ids:
            self.app.dialogs.info(
                self.win, tr("Associations"), tr("Sélectionnez une ou plusieurs associations.")
            )
            return
        if len(assoc_ids) > 1 and not self.app.dialogs.confirm(
            self,
            tr("Associations"),
            tr(
                "Marquer {v} associations comme « {v2} » ?",
                v=len(assoc_ids),
                v2=tr(DECISIONS[decision]),
            ),
        ):
            return
        service = self._assoc()
        for assoc_id in assoc_ids:
            service.decide(assoc_id, decision)
        self.app.status(
            tr("{v} association(s) : {v2}", v=len(assoc_ids), v2=tr(DECISIONS[decision]))
        )
        self.load_selected()

    def accept_best(self) -> None:
        """Pour chaque SET choisi : accepte sa meilleure proposition (non rejetée)."""
        set_ids = [int(v) for v in selected_values(self.sets)]
        if not set_ids:
            self.app.dialogs.info(
                self.win, tr("Associations"), tr("Sélectionnez un ou plusieurs SET.")
            )
            return
        service = self._assoc()
        best = []
        for set_id in set_ids:
            rows = [
                a
                for a in service.find(set_file_id=set_id, limit=20)
                if a.user_decision != "rejected"
            ]
            if rows:
                best.append(rows[0])
        if not best:
            self.app.dialogs.info(
                self.win, tr("Associations"), tr("Aucune proposition pour les SET choisis.")
            )
            return
        weak = sum(a.level != "forte" for a in best)
        if not self.app.dialogs.confirm(
            self,
            tr("Accepter les meilleures propositions"),
            tr(
                "Accepter la meilleure proposition de {v} SET ({v2} sans proposition).",
                v=len(best),
                v2=len(set_ids) - len(best),
            )
            + (
                tr(
                    "\n⚠️ {weak} de ces propositions ne sont pas de niveau « forte » : "
                    "vérifiez leurs preuves avant d'accepter.",
                    weak=weak,
                )
                if weak
                else ""
            ),
        ):
            return
        for association in best:
            service.decide(association.id, "accepted")
        self.app.status(tr("{v} association(s) acceptée(s).", v=len(best)))
        self.refresh()

    def compare(self) -> None:
        """Deux SET choisis dans la liste : comparés entre eux (2.0). Un seul : comparé au
        SET dont le numéro est saisi."""
        chosen = [int(v) for v in selected_values(self.sets)]
        set_id = chosen[0] if chosen else self._set_id()
        if set_id is None:
            self.app.dialogs.info(
                self.win,
                tr("Comparer"),
                tr(
                    "Cliquez sur deux SET de la liste (ou sur un SET, et saisissez le n° de "
                    "l'autre)."
                ),
            )
            return
        other = chosen[1] if len(chosen) >= 2 else self.compare_with.value()
        ctx = self.app.ctx
        diffs = SetService(ctx.conn, ctx.clock, ctx.journal).compare(set_id, other)
        if diffs is None:
            self.app.dialogs.info(
                self.win,
                tr("Comparer"),
                tr(
                    "Le n° {other} n'est pas un SET analysé. Cliquez sur deux SET de la liste, "
                    "ou saisissez le n° (première colonne) d'un autre SET.",
                    other=other,
                ),
            )
            return
        labels = {
            "same": "=",
            "different": "≠",
            "only_left": tr("seulement A"),
            "only_right": tr("seulement B"),
        }
        same = sum(d.status == "same" for d in diffs)
        text = [
            tr("A = SET n° {a}, B = SET n° {b}", a=set_id, b=other),
            tr("{same} identique(s) sur {v} paramètre(s).", same=same, v=len(diffs)),
        ] + [
            f"{labels[d.status]}  {d.name} : A={d.left} B={d.right}"
            for d in diffs
            if d.status != "same"
        ]
        self.evidence.setPlainText("\n".join(text))

    # ---- relier et ranger (2.2) ------------------------------------------------------------
    def _moves(self) -> MoveService:
        ctx = self.app.ctx
        return MoveService(ctx.conn, ctx.clock, ctx.journal, ctx.trash)

    def link_manually(self) -> None:
        """Relie vous-même le SET choisi au robot de votre choix (association acceptée)."""
        set_id = self._set_id()
        title = tr("Relier à un robot")
        if set_id is None:
            self.app.dialogs.info(self.win, title, tr("Cliquez d'abord sur un SET."))
            return
        name = str(selected_value(self.sets, 1) or "").rpartition("/")[2]
        typed = self.app.dialogs.ask_text(
            self,
            title,
            tr("Nom (ou partie du nom) du robot à relier à ce SET :"),
            name.rsplit(".", 1)[0],
        )
        if typed is None:
            return
        service = self._assoc()
        robots = service.robot_choices(typed)
        if not robots:
            self.app.dialogs.info(
                self.win,
                title,
                tr("Aucun robot dont le nom contient « {v} ». Essayez un nom plus court.", v=typed),
            )
            return
        chosen = self.app.dialogs.choose_items(
            self,
            title,
            tr("Cochez LE robot qui va avec ce SET (un seul) :"),
            [(str(robot_id), path) for robot_id, path in robots],
        )
        if chosen is None:
            return
        if len(chosen) != 1:
            self.app.dialogs.info(self.win, title, tr("Cochez un seul robot."))
            return
        try:
            row = service.link_manually(set_id, int(chosen[0]))
        except AssociationError as exc:
            self.app.dialogs.error(self.win, title, str(exc))
            return
        self.app.status(tr("SET relié à {v} (association acceptée).", v=row.robot_path))
        self.refresh()
        self._select_set(set_id)

    def move_sets(self) -> None:
        """Déplace les SET choisis avec leur robot (association acceptée) : dans le dossier du
        robot, ou dans un nouveau dossier au nom du robot. Simulation, confirmation, puis
        déplacement ; annulable."""
        title = tr("Ranger avec le robot")
        set_ids = [int(v) for v in selected_values(self.sets)]
        if not set_ids:
            self.app.dialogs.info(self.win, title, tr("Sélectionnez un ou plusieurs SET."))
            return
        moves = self._moves()
        by_robot: dict[int, list[int]] = {}
        unlinked = 0
        for set_id in set_ids:
            robot = moves.accepted_robot(set_id)
            if robot is None:
                unlinked += 1
            else:
                by_robot.setdefault(robot, []).append(set_id)
        if not by_robot:
            self.app.dialogs.info(
                self.win,
                title,
                tr(
                    "Aucun de ces SET n'est relié à un robot. Acceptez d'abord une association "
                    "(ou « Relier le SET choisi à un robot… »)."
                ),
            )
            return
        modes = {
            "robot_folder": tr("Dans le dossier où se trouve déjà le robot"),
            "new_folder": tr(
                "Dans un nouveau dossier au nom du robot (le robot y est déplacé aussi)"
            ),
        }
        chosen = self.app.dialogs.choose_items(
            self, title, tr("Où ranger les SET ? Cochez un seul choix :"), list(modes.items())
        )
        if chosen is None:
            return
        if len(chosen) != 1:
            self.app.dialogs.info(self.win, title, tr("Cochez un seul choix."))
            return
        try:
            plans = [moves.plan(sets, robot, chosen[0]) for robot, sets in by_robot.items()]
        except MoveError as exc:
            self.app.dialogs.error(self.win, title, str(exc))
            return
        lines = []
        for plan in plans:
            lines.append(
                tr("📁 {v}", v=plan.folder)
                + (tr(" (nouveau dossier)") if plan.creates_folder else "")
            )
            lines += [f"   → {item.from_rel}" for item in plan.movable]
            lines += [
                tr("   ✗ {v} : {v2}", v=item.from_rel, v2=item.problem) for item in plan.refused
            ]
        count = sum(len(p.movable) for p in plans)
        if unlinked:
            lines.append(tr("{v} SET sans robot relié : laissés en place.", v=unlinked))
        if not count:
            self.app.dialogs.info(self.win, title, "\n".join(lines[:60]))
            return
        if not self.app.dialogs.confirm(
            self,
            title,
            tr(
                "Déplacer {v} fichier(s) (pas de copie) ? Rien n'est écrasé ; "
                "« Annuler le dernier rangement » remet tout en place.",
                v=count,
            )
            + "\n\n"
            + "\n".join(lines[:60]),
        ):
            return
        moved = 0
        failed: list[tuple[str, str]] = []
        for plan in plans:
            if not plan.movable:
                continue
            result = moves.execute(plan)
            moved += result.moved
            failed += result.failed
        report = tr("{v} fichier(s) déplacé(s).", v=moved)
        if failed:
            report += "\n" + "\n".join(
                tr("✗ {v} : {v2}", v=name, v2=why) for name, why in failed[:30]
            )
        self.app.dialogs.info(self.win, title, report)
        self.app.status(tr("{v} fichier(s) déplacé(s).", v=moved))
        self.refresh()

    def undo_move(self) -> None:
        title = tr("Annuler le dernier rangement")
        moves = self._moves()
        batch = moves.last_batch()
        if batch is None:
            self.app.dialogs.info(self.win, title, tr("Aucun rangement à annuler."))
            return
        info = next(b for b in moves.batches() if b[0] == batch)
        if not self.app.dialogs.confirm(
            self,
            title,
            tr(
                "Remettre à leur place les {v} fichier(s) rangés le {v2} dans « {v3} » ?",
                v=info[3],
                v2=info[1][:16].replace("T", " "),
                v3=info[2],
            ),
        ):
            return
        result = moves.undo(batch)
        report = tr("{v} fichier(s) remis à leur place.", v=result.moved)
        if result.failed:
            report += "\n" + "\n".join(
                tr("✗ {v} : {v2}", v=name, v2=why) for name, why in result.failed[:30]
            )
        self.app.dialogs.info(self.win, title, report)
        self.refresh()


class FamiliesPage(Page):
    key, title, icon = "familles", "Familles et versions", "🧬"
    subtitle = (
        "Chaque robot, indicateur ou script avec tout ce qui va avec : versions, copies, "
        "compilés, SET, modèles, indicateurs utilisés, DLL, images, sons, documents."
    )

    def __init__(self, app: UiApp) -> None:
        super().__init__(app)
        self._select_after: int | None = None
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Rechercher une famille…"))
        self.search.returnPressed.connect(self.refresh)
        self.tool_type = QComboBox()
        self.tool_type.setAccessibleName(tr("Type d'outil"))
        self.tool_type.addItem(tr("Tous les outils"), None)
        for value, label in TYPE_LABELS.items():
            plural = f"{label}s" if not label.endswith("s") else label
            self.tool_type.addItem(tr(plural), value)
        self.tool_type.currentIndexChanged.connect(lambda _i: self.refresh())
        row.addWidget(self.search)
        row.addWidget(self.tool_type)
        self.layout_.addLayout(row)
        self.button_row(
            self.btn("rechercher", tr("Rechercher"), self.refresh),
            self.btn("actualiser", tr("Actualiser"), self.refresh),
        )
        self.banner(
            tr(
                "<b>Une famille = un robot, un indicateur ou un script et tout ce qui va "
                "avec</b> : versions, copies (même sous un autre nom), compilés, SET, "
                "modèles .tpl, indicateurs qu'il utilise, DLL et bibliothèques "
                "importées, images, sons, documents. Sélectionnez une ou plusieurs "
                "familles (Cmd+clic, Maj+clic) puis « Proposer un dossier » : vous voyez "
                "d'abord la proposition, puis vous validez."
            ),
            "banner",
        )
        self.families = make_table(
            [
                "N°",
                tr("Famille"),
                tr("Plateforme"),
                tr("Membres"),
                tr("Versions"),
                tr("Confiance"),
                tr("Type"),
                tr("Prix"),
            ],
            badge_columns=(5,),
            multi=True,
            noun="famille",
        )
        self.families.itemSelectionChanged.connect(self.load_members)
        self.button_row(*self.select_buttons("familles", self.families))
        # 2.4.0 : prix lus par vous (Market MQL5 dans votre navigateur), valeur du stock.
        self.stock = QLabel()
        self.stock.setObjectName("cardHint")
        self.stock.setWordWrap(True)
        self.layout_.addWidget(self.stock)
        self.button_row(
            self.btn("prix_market", tr("Voir le prix sur le Market MQL5"), self.open_market),
            self.btn("prix", tr("Indiquer le prix…"), self.set_price),
            self.btn("retirer_prix", tr("Retirer le prix"), self.clear_price),
        )
        self.reasons = QPlainTextEdit()
        self.reasons.setReadOnly(True)
        self.members = make_table(
            [tr("Fichier"), tr("Relation"), tr("Version estimée"), tr("Base"), tr("Chemin")],
            badge_columns=(1,),
            multi=True,
            noun="fichier",
        )
        self.linked = make_table(
            [
                tr("Fichier"),
                tr("Type"),
                tr("Lien"),
                tr("Placement"),
                tr("Outil"),
                tr("Indices"),
                tr("Chemin"),
            ],
            badge_columns=(2, 3),
            multi=True,
            noun="fichier",
        )
        self.deps = make_table(
            [tr("Outil"), tr("A besoin de"), tr("Comment"), tr("Fichier utilisé")],
            noun=tr("dépendance"),
        )
        self.layout_.addWidget(self.families, 2)
        self.layout_.addWidget(self.reasons, 1)
        exts = QHBoxLayout()
        exts.addWidget(ExtFilter(self.members, 4))
        exts.addWidget(ExtFilter(self.linked, 6))
        exts.addStretch(1)
        self.layout_.addLayout(exts)
        tabs = QTabWidget()
        tabs.addTab(with_count(self.members), tr("Fichiers de la famille"))
        tabs.addTab(with_count(self.linked), tr("Fichiers liés (images, sons, modèles, DLL…)"))
        tabs.addTab(with_count(self.deps), tr("Dépendances (indicateurs utilisés, bibliothèques)"))
        self.tabs = tabs
        self.layout_.addWidget(tabs, 2)
        self.button_row(
            self.btn(
                "dossier",
                tr("Proposer un dossier pour les familles choisies…"),
                self.propose_family,
            ),
            self.btn(
                "corbeille", tr("Mettre les fichiers choisis à la Corbeille"), self.trash_member
            ),
            *self.select_buttons("fichiers", self.members),
        )

    def _families_selected(self) -> list[int]:
        return [int(v) for v in selected_values(self.families)]

    def propose_family(self) -> None:
        families = self._families_selected()
        if not families:
            self.app.dialogs.info(
                self.win, tr("Dossier de famille"), tr("Sélectionnez une ou plusieurs familles.")
            )
            return
        names = selected_values(self.families, 1)
        what = (
            tr("Toute la famille « {v} » réunie dans un dossier au nom du robot", v=names[0])
            if len(families) == 1
            else tr(
                "Les {v} familles choisies réunies dans un dossier, un sous-dossier par robot",
                v=len(families),
            )
        )
        self.propose_folder(
            tr("Dossier de famille"),
            tr(
                "{what} : versions, copies, compilés, SET, modèles, indicateurs "
                "utilisés, DLL et bibliothèques, images, sons et documents. Chaque "
                "fichier garde le nom de son dossier d'origine ; les fichiers liés sont "
                "rangés dans « Images », « Modèles », « Bibliothèques »…",
                what=what,
            ),
            lambda service, destination: service.preview_families(destination, families),
        )

    def trash_member(self) -> None:
        table = self.linked if self.tabs.currentIndex() == 1 else self.members
        path_column = 6 if table is self.linked else 4
        file_ids = [int(v) for v in selected_values(table)]
        if not file_ids:
            self.app.dialogs.info(
                self.win,
                tr("Corbeille"),
                tr(
                    "Sélectionnez un ou plusieurs fichiers dans « Fichiers de la famille » "
                    "ou « Fichiers liés »."
                ),
            )
            return
        paths = selected_values(table, path_column)
        intro = tr("{v} fichier(s) choisi(s) : ", v=len(file_ids)) + ", ".join(paths[:5])
        if len(paths) > 5:
            intro += " …"
        self.trash_with_confirmation(file_ids, "familles", intro)

    def _service(self) -> FamilyService:
        ctx = self.app.ctx
        return FamilyService(ctx.conn, ctx.clock, ctx.journal)

    def _prices(self) -> PriceService:
        ctx = self.app.ctx
        return PriceService(ctx.conn, ctx.clock, ctx.journal)

    def _one_family(self, title: str) -> tuple[int, str] | None:
        chosen = self._families_selected()
        if len(chosen) != 1:
            self.app.dialogs.info(
                self.win, title, tr("Cliquez sur une seule famille dans la liste.")
            )
            return None
        row = self.conn.execute(
            "SELECT display_name FROM file_family WHERE id = ?", (chosen[0],)
        ).fetchone()
        return (chosen[0], str(row[0])) if row else None

    def open_market(self) -> None:
        family = self._one_family(tr("Market MQL5"))
        if family is None:
            return
        self.app.dialogs.open_url(PriceService.market_url(family[1]))
        self.app.status(
            tr(
                "Market MQL5 ouvert dans votre navigateur pour « {name} ». Vérifiez que c'est "
                "bien le même produit, puis « Indiquer le prix… ».",
                name=family[1],
            )
        )

    def set_price(self) -> None:
        family = self._one_family(tr("Prix"))
        if family is None:
            return
        current = self._prices().prices().get(family[0])
        text = self.app.dialogs.ask_text(
            self.win,
            tr("Prix"),
            tr(
                "Prix de « {name} » (exemples : 49, 49,90 €, $120). Sans devise : dollars, "
                "comme sur le Market MQL5.",
                name=family[1],
            ),
            current.text if current else "",
        )
        if not text:
            return
        price = self._prices().set_price(family[0], text, tr("saisi par vous"))
        self.app.status(tr("Prix de « {name} » : {price}", name=family[1], price=price.text))
        self.refresh()

    def clear_price(self) -> None:
        family = self._one_family(tr("Prix"))
        if family is None:
            return
        if self._prices().clear_price(family[0]):
            self.app.status(tr("Prix retiré : {name}", name=family[1]))
        self.refresh()

    def refresh(self) -> None:
        """2.6.0 : familles, prix et valeur du stock lus en arrière-plan."""
        text = self.search.text().strip() or None
        tool_type = self.tool_type.currentData()
        ctx = self.app.ctx

        def compute(conn: Any) -> tuple[Any, Any, Any]:
            prices = PriceService(conn, ctx.clock, ctx.journal)
            rows = FamilyService(conn, ctx.clock, ctx.journal).find(
                text=text, limit=2000, tool_type=tool_type
            )
            return rows, prices.prices(), prices.stock_value()

        self.families.count_label.setText(tr("Chargement…"))  # type: ignore[attr-defined]
        self.app.load("familles", compute, self._show)

    def _show(self, found: tuple[Any, Any, Any]) -> None:
        rows, prices, value = found
        fill_table(
            self.families,
            [
                (
                    r.id,
                    r.display_name,
                    r.platform,
                    r.members,
                    r.versions,
                    r.confidence,
                    tr(TYPE_LABELS.get(r.tool_type, "")),
                    prices[r.id].text if r.id in prices else "",
                )
                for r in rows
            ],
        )
        self.stock.setText(
            tr(
                "Valeur de votre stock (prix indiqués par vous) : {value} — {priced} famille(s) "
                "avec un prix sur {families}. Chaque outil compte une fois, quel que soit le "
                "nombre de ses copies.",
                value=value.text,
                priced=value.priced,
                families=value.families,
            )
        )
        self.load_members()
        if self._select_after is not None:
            family_id, self._select_after = self._select_after, None
            self._select_family(family_id)

    def show_item(self, file_id: int) -> None:
        family_id = self._service().family_of(file_id)
        self._select_after = family_id
        self.search.clear()
        self.tool_type.setCurrentIndex(0)
        self.refresh()
        if family_id is None:
            self.reasons.setPlainText(
                tr(
                    "Le fichier {file_id} n'appartient à aucune famille (relancez l'étape « "
                    "Familles »).",
                    file_id=file_id,
                )
            )
            return

    def _select_family(self, family_id: int) -> None:
        finish_fill(self.families)
        for row in range(self.families.rowCount()):
            item = self.families.item(row, 0)
            if item is not None and int(item.text()) == family_id:
                self.families.selectRow(row)
                return

    def load_members(self) -> None:
        families = self._families_selected()
        if not families:
            for table in (self.members, self.linked, self.deps):
                fill_table(table, [])
            self.reasons.clear()
            return
        reasons: list[str] = []
        members = []
        for family_id in families[:50]:
            found = self._service().detail(family_id)
            if found is None:
                continue
            _row, basis, family_members = found
            if len(families) == 1:
                reasons += [tr("Raison : {b}", b=tr_text(b)) for b in basis]
            members += family_members
        if len(families) > 1:
            reasons.append(
                tr("{v} familles choisies : leurs fichiers sont listés ensemble.", v=len(families))
            )
        self.reasons.setPlainText("\n".join(reasons))
        ctx = self.app.ctx
        companions = CompanionService(ctx.conn, ctx.clock, ctx.journal)
        member_ids = [m.file_id for m in members]
        seen: set[int] = set()
        rows = []
        for link in companions.for_tools(member_ids):
            if link.companion_id in seen:
                continue
            seen.add(link.companion_id)
            rows.append(
                (
                    link.companion_id,
                    tr(KIND_LABELS.get(link.kind, link.kind)),
                    link.confidence,
                    tr(LINK_PLACEMENTS[link.placement]),
                    link.tool_path.rpartition("/")[2],
                    " ; ".join(link.evidence),
                    link.companion_path,
                )
            )
        fill_table(self.linked, rows)
        self.tabs.setTabText(
            1, tr("Fichiers liés (images, sons, modèles, DLL…) : {v}", v=len(rows))
        )
        dependencies = companions.dependencies(member_ids)
        fill_table(
            self.deps,
            [
                (
                    d.user_path.rpartition("/")[2],
                    d.used_path.rpartition("/")[2],
                    tr(DEPENDENCY_LABELS.get(d.kind, d.kind)),
                    d.used_path,
                )
                for d in dependencies
            ],
        )
        self.tabs.setTabText(
            2, tr("Dépendances (indicateurs utilisés, bibliothèques) : {v}", v=len(dependencies))
        )
        fill_table(
            self.members,
            [
                (
                    m.file_id,
                    tr(RELATION_LABELS.get(m.relation, m.relation)),
                    m.estimated_version,
                    m.version_basis,
                    m.rel_path,
                )
                for m in members
            ],
        )


GROUP_KINDS = {
    "ea": "robot",
    "indicator": "indicateur",
    "script": "script",
    "set": "SET",
    "metatrader": "autre MetaTrader",
    "autre": "autre fichier",
}


class DuplicatesPage(Page):
    key, title, icon = "doublons", "Doublons", "👯"
    subtitle = (
        "Doublons exacts (identiques octet pour octet) et fichiers seulement similaires, "
        "toujours séparés."
    )

    def __init__(self, app: UiApp) -> None:
        super().__init__(app)
        self.banner(
            tr(
                "<b>Doublons exacts</b> : contenu identique octet pour octet (seuls "
                "candidats possibles à la quarantaine). <b>Similaires</b> : jamais des "
                "doublons, uniquement informatifs."
            ),
            "banner",
        )
        tabs = QTabWidget()
        exact = QWidget()
        exact_layout = QVBoxLayout(exact)
        # 2.2.2 : filtre par type, et le nom du fichier dans chaque groupe (avant : seulement
        # le n° du fichier de référence, on ne savait pas ce que contenait le groupe).
        self.group_kind = QComboBox()
        self.group_kind.setAccessibleName(tr("Type de fichiers en double"))
        for label, value in (
            (tr("Tous les fichiers en double"), None),
            (tr("Robots (EA)"), "ea"),
            (tr("Indicateurs"), "indicator"),
            (tr("Scripts"), "script"),
            ("SET", "set"),
            (tr("Autres fichiers MetaTrader (EX4/EX5, includes, DLL…)"), "metatrader"),
            (tr("Autres fichiers (images, documents, archives…)"), "autre"),
        ):
            self.group_kind.addItem(label, value)
        self.group_kind.currentIndexChanged.connect(lambda _i: self.refresh())
        filters = QHBoxLayout()
        filters.addWidget(self.group_kind)
        exact_layout.addLayout(filters)
        # 2.7.6 : par type de fichier (DLL, EX4, MQ4, TPL, SET, JPG, CSV, RAR…) et prudence
        # sur les noms : une copie au nom différent (« GoldFX fix » à côté de « GoldFX ») n'est
        # jamais mise à la Corbeille par les actions groupées, même au contenu identique.
        self.same_name = QCheckBox(
            tr(
                "Prudent : ne mettre à la Corbeille que les copies au nom IDENTIQUE au fichier "
                "gardé (une copie renommée, ex. « GoldFX fix » à côté de « GoldFX », reste "
                "en place)"
            )
        )
        self.same_name.setChecked(True)
        self.same_name.setToolTip(
            tr(
                "Un doublon est toujours un fichier identique octet pour octet (même empreinte "
                "SHA-256). Coché : en plus, seules les copies portant exactement le même nom "
                "partent à la Corbeille avec « Tout nettoyer » et « copies en trop des groupes "
                "choisis »."
            )
        )
        self.same_name.toggled.connect(lambda _c: self.load_members())
        exact_layout.addWidget(self.same_name)
        # 2.3.0 : le bilan et le grand nettoyage, au même endroit.
        self.summary = QLabel()
        self.summary.setObjectName("cardHint")
        self.summary.setWordWrap(True)
        exact_layout.addWidget(self.summary)
        clean = QHBoxLayout()
        clean.addWidget(
            self.btn(
                "calculer",
                tr("Calculer les doublons maintenant"),
                self.compute_now,
                tr(
                    "Recalcule seulement les doublons et les similarités à partir des "
                    "empreintes déjà calculées (rapide, rien n'est modifié dans vos dossiers)."
                ),
            )
        )
        clean.addWidget(
            self.btn(
                "nettoyer_tout",
                tr("Tout nettoyer : mettre à la Corbeille toutes les copies en trop"),
                self.trash_all_surplus,
                role="primary",
            )
        )
        clean.addStretch(1)
        exact_layout.addLayout(clean)
        self.groups = make_table(
            [
                tr("Groupe"),
                tr("Nom du fichier"),
                tr("Type"),
                tr("Copies"),
                tr("Taille"),
                tr("Choisie par vous"),
                "SHA-256",
                tr("Place récupérable"),
            ],
            badge_columns=(2, 5),
            multi=True,
            noun="groupe",
        )
        self.groups.itemSelectionChanged.connect(self.load_members)
        self.group_exts = ExtFilter(self.groups, 1, self.refresh)
        filters.addWidget(self.group_exts)
        filters.addStretch(1)
        self.members = make_table(
            [tr("Fichier"), tr("Rôle"), tr("Chemin"), tr("Groupe"), tr("Nom")],
            badge_columns=(1, 4),
            multi=True,
            noun="fichier",
        )
        exact_layout.addWidget(self.groups, 1)
        group_buttons = QHBoxLayout()
        for button in self.select_buttons("groupes", self.groups):
            group_buttons.addWidget(button)
        group_buttons.addStretch(1)
        exact_layout.addLayout(group_buttons)
        exact_layout.addWidget(self.members, 1)
        member_buttons = QHBoxLayout()
        for button in self.select_buttons("fichiers", self.members):
            member_buttons.addWidget(button)
        member_buttons.addStretch(1)
        exact_layout.addLayout(member_buttons)
        tabs.addTab(exact, tr("Doublons exacts"))
        tabs.addTab(self._folders_tab(), tr("Dossiers en double"))
        tabs.addTab(self._redundant_tab(), tr("Dossiers en trop"))
        tabs.addTab(self._empty_tab(), tr("Dossiers vides"))
        similar = QWidget()
        similar_layout = QVBoxLayout(similar)
        self.kind = QComboBox()
        for label, value in (
            (tr("Toutes les similarités"), None),
            (tr("Équivalents normalisés"), "text_normalized_equal"),
            (tr("Sources similaires"), "text_similar"),
            (tr("SET similaires"), "set_similar"),
        ):
            self.kind.addItem(label, value)
        self.kind.currentIndexChanged.connect(lambda _i: self.refresh())
        self.similar = make_table(
            [tr("Score"), tr("Type"), tr("Fichier A"), tr("Fichier B"), tr("Méthode")],
            badge_columns=(1,),
            multi=True,
            noun="paire",
        )
        similar_layout.addWidget(self.kind)
        similar_layout.addWidget(self.similar, 1)
        similar_buttons = QHBoxLayout()
        for button in self.select_buttons("similaires", self.similar):
            similar_buttons.addWidget(button)
        similar_buttons.addStretch(1)
        similar_layout.addLayout(similar_buttons)
        tabs.addTab(similar, tr("Similaires"))
        self.layout_.addWidget(tabs, 1)
        self.tabs = tabs
        tabs.currentChanged.connect(self._tab_opened)
        self.button_row(
            self.btn("reference", tr("Conserver ce fichier comme référence"), self.set_reference),
            self.btn("octets", tr("Vérifier octet par octet"), self.verify_bytes),
            self.btn("actualiser", tr("Actualiser"), self.refresh),
        )
        self.button_row(
            self.btn(
                "corbeille_groupe",
                tr("Mettre à la Corbeille les copies en trop des groupes choisis"),
                self.trash_group,
            ),
            self.btn(
                "corbeille_fichier",
                tr("Mettre les fichiers choisis à la Corbeille"),
                self.trash_one,
            ),
        )

    def _folders_tab(self) -> QWidget:
        """2.3.0 : dossiers dont tout le contenu est identique (mêmes fichiers, mêmes noms)."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        hint = QLabel(
            tr(
                "Dossiers dont <b>tout</b> le contenu est identique : mêmes fichiers, mêmes "
                "noms, mêmes sous-dossiers, contenu identique octet pour octet. Un dossier de "
                "chaque groupe est <b>GARDÉ</b> ; les autres sont <b>EN TROP</b>. Les fichiers "
                "du système (.DS_Store, Thumbs.db) ne comptent pas."
            )
        )
        hint.setWordWrap(True)
        hint.setObjectName("cardHint")
        layout.addWidget(hint)
        search = QHBoxLayout()
        search.addWidget(
            self.btn(
                "chercher_dossiers",
                tr("Chercher les dossiers en double"),
                self.find_folders,
                role="primary",
            )
        )
        self.folder_summary = QLabel(tr("Pas encore cherché."))
        self.folder_summary.setObjectName("cardHint")
        self.folder_summary.setWordWrap(True)
        search.addWidget(self.folder_summary, 1)
        layout.addLayout(search)
        self.folder_groups = make_table(
            [
                tr("Groupe"),
                tr("Dossier"),
                tr("Copies"),
                tr("Fichiers"),
                tr("Taille"),
                tr("Place récupérable"),
                tr("Dossier gardé"),
            ],
            multi=True,
            noun="groupe",
        )
        self.folder_groups.itemSelectionChanged.connect(self.load_folder_copies)
        layout.addWidget(self.folder_groups, 1)
        self.folder_copies = make_table(
            [tr("Emplacement"), tr("Rôle"), tr("Groupe")],
            badge_columns=(1,),
            noun="dossier",
        )
        layout.addWidget(self.folder_copies, 1)
        row = FlowLayout()
        for button in (
            *self.select_buttons("dossiers_doubles", self.folder_groups),
            self.btn("garder_dossier", tr("Garder ce dossier"), self.keep_folder),
            self.btn(
                "corbeille_dossiers",
                tr("Mettre à la Corbeille les dossiers en trop des groupes choisis"),
                self.trash_folder_groups,
            ),
            self.btn(
                "nettoyer_dossiers",
                tr("Tout nettoyer : tous les dossiers en trop"),
                self.trash_all_folders,
            ),
        ):
            row.addWidget(button)
        layout.addLayout(row)
        self.folder_results: list[FolderGroup] = []
        return tab

    #: Onglets de l'écran (2.7.1).
    TAB_REDUNDANT, TAB_EMPTY = 2, 3

    def show_tab(self, index: int) -> None:
        self.tabs.setCurrentIndex(index)

    def _tab_opened(self, index: int) -> None:
        """2.7.1 : « Dossiers en trop » et « Dossiers vides » se cherchent tout seuls à la
        première ouverture (lecture seule ; rien n'est déplacé sans votre confirmation)."""
        if self.app.busy:
            return
        if index == self.TAB_REDUNDANT and not self._redundant_searched:
            self.find_redundant()
        elif index == self.TAB_EMPTY and not self._empty_searched:
            self.find_empty()

    # ---- dossiers en trop (2.7.0) ----------------------------------------------------------
    def _redundant_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        hint = QLabel(
            tr(
                "Dossiers dont <b>chaque fichier existe déjà ailleurs</b>, identique octet "
                "pour octet : les mettre à la Corbeille ne fait perdre <b>aucun</b> fichier "
                "(une copie de chacun reste en place, revérifiée juste avant). Utile quand les "
                "doublons sont des fichiers isolés : c'est le dossier entier qui est en trop. "
                "Deux dossiers copies l'un de l'autre ne sont jamais proposés tous les deux."
            )
        )
        hint.setWordWrap(True)
        hint.setObjectName("cardHint")
        layout.addWidget(hint)
        search = QHBoxLayout()
        search.addWidget(
            self.btn(
                "chercher_en_trop",
                tr("Chercher les dossiers en trop"),
                self.find_redundant,
                role="primary",
            )
        )
        self.redundant_summary = QLabel(tr("Pas encore cherché."))
        self.redundant_summary.setObjectName("cardHint")
        self.redundant_summary.setWordWrap(True)
        search.addWidget(self.redundant_summary, 1)
        layout.addLayout(search)
        self.redundant = make_table(
            [
                "N°",
                tr("Dossier en trop"),
                tr("Fichiers"),
                tr("Taille"),
                tr("Exemple de copie gardée"),
            ],
            multi=True,
            noun="dossier",
        )
        layout.addWidget(self.redundant, 1)
        row = FlowLayout()
        for button in (
            *self.select_buttons("dossiers_en_trop", self.redundant),
            self.btn(
                "corbeille_en_trop",
                tr("Mettre les dossiers choisis à la Corbeille"),
                self.trash_redundant,
            ),
        ):
            row.addWidget(button)
        layout.addLayout(row)
        self.redundant_results: list[RedundantFolder] = []
        self._redundant_searched = False
        return tab

    def find_redundant(self) -> None:
        def work(ctx: Any, control: Any, report: Any) -> Any:
            report(tr("Recherche des dossiers en trop…"))
            return RedundantFolderService(ctx.conn).find(control=control)

        def done(found: Any) -> None:
            self.redundant_results = list(found)
            self._redundant_searched = True
            self.show_redundant()

        self.redundant_summary.setText(tr("Recherche en cours…"))
        self.app.run_task(tr("Dossiers en trop"), work, done)

    def show_redundant(self) -> None:
        found = self.redundant_results
        self.redundant_summary.setText(
            tr(
                "{v} dossier(s) en trop · {files} fichier(s) · {size} récupérables.",
                v=len(found),
                files=sum(r.copy.files for r in found),
                size=human_size(sum(r.copy.size for r in found)),
            )
        )
        fill_table(
            self.redundant,
            [
                (n, r.path, r.copy.files, human_size(r.copy.size), r.kept_example)
                for n, r in enumerate(found, 1)
            ],
        )

    def trash_redundant(self) -> None:
        chosen = [
            self.redundant_results[int(v) - 1]
            for v in selected_values(self.redundant)
            if v.isdigit() and 0 < int(v) <= len(self.redundant_results)
        ]
        if not chosen:
            self.app.dialogs.info(
                self.win,
                tr("Dossiers en trop"),
                tr("Cliquez d'abord sur un ou plusieurs dossiers (ou « Tout sélectionner »)."),
            )
            return
        backend = self.app.ctx.trash
        if backend is None:
            self.app.dialogs.info(
                self.win,
                tr("Corbeille"),
                tr("La mise à la Corbeille n'est disponible que sur Mac et Windows."),
            )
            return
        copies = [r.copy for r in chosen]
        examples = "\n".join(f"• {r.path}" for r in chosen[:5])
        if not self.app.dialogs.confirm(
            self,
            tr("Mettre à la Corbeille"),
            tr(
                "{v} dossier(s) en trop ({files} fichier(s), {size}) iront dans la Corbeille :"
                "\n{examples}\n\nChaque fichier existe déjà ailleurs. Avant chaque dossier, "
                "l'application le relit : il est laissé en place s'il contient un fichier "
                "inconnu de l'analyse, s'il a changé, ou si un outil ailleurs a besoin de ses "
                "fichiers. Chaque fichier est revérifié (copie identique gardée, comparée "
                "octet par octet) et peut être remis en place (écran Quarantaine).\n\n"
                "Continuer ?",
                v=len(copies),
                files=sum(c.files for c in copies),
                size=human_size(sum(c.size for c in copies)),
                examples=examples,
            ),
        ):
            self.app.status(tr("Rien n'a été mis à la Corbeille."))
            return

        def work(ctx: Any, control: Any, report: Any) -> Any:
            return FolderDuplicateService(ctx.conn, ctx.clock, ctx.journal, backend).trash_copies(
                copies, control=control, report=report
            )

        def done(result: Any) -> None:
            lines = [
                tr(
                    "{folders} dossier(s) mis à la Corbeille ({files} fichier(s), {size}).",
                    folders=result.folders,
                    files=result.files,
                    size=human_size(result.trashed_bytes),
                )
            ]
            if result.refused:
                lines.append(tr("{v} dossier(s) laissé(s) en place :", v=len(result.refused)))
                lines += [f"• {path} : {why}" for path, why in result.refused[:10]]
            self.app.dialogs.info(self.win, tr("Corbeille"), "\n".join(lines))
            kept = {path for path, _why in result.refused}
            gone = {c.path for c in copies} - kept
            self.redundant_results = [r for r in self.redundant_results if r.path not in gone]
            self.show_redundant()
            self.refresh()

        self.app.run_task(tr("Corbeille"), work, done)

    # ---- dossiers vides (2.7.0) ------------------------------------------------------------
    def _empty_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        hint = QLabel(
            tr(
                "Dossiers où il n'y a <b>rien</b> (ou seulement des fichiers créés par le "
                "système, comme .DS_Store), sous-dossiers vides compris. Ils sont relus juste "
                "avant la Corbeille : un dossier qui n'est plus vide reste en place. Le dossier "
                "d'une source n'est jamais proposé."
            )
        )
        hint.setWordWrap(True)
        hint.setObjectName("cardHint")
        layout.addWidget(hint)
        search = QHBoxLayout()
        search.addWidget(
            self.btn(
                "chercher_vides",
                tr("Chercher les dossiers vides"),
                self.find_empty,
                role="primary",
            )
        )
        self.empty_summary = QLabel(tr("Pas encore cherché."))
        self.empty_summary.setObjectName("cardHint")
        self.empty_summary.setWordWrap(True)
        search.addWidget(self.empty_summary, 1)
        layout.addLayout(search)
        self.empty_folders = make_table(
            ["N°", tr("Dossier vide"), tr("Sous-dossiers vides")],
            multi=True,
            noun="dossier",
        )
        layout.addWidget(self.empty_folders, 1)
        row = FlowLayout()
        for button in (
            *self.select_buttons("dossiers_vides", self.empty_folders),
            self.btn(
                "corbeille_vides",
                tr("Mettre les dossiers vides choisis à la Corbeille"),
                self.trash_empty,
            ),
        ):
            row.addWidget(button)
        layout.addLayout(row)
        self.empty_results: list[EmptyFolder] = []
        self._empty_searched = False
        return tab

    def find_empty(self) -> None:
        def work(ctx: Any, control: Any, report: Any) -> Any:
            report(tr("Recherche des dossiers vides…"))
            return EmptyFolderService(ctx.conn, ctx.clock, ctx.journal).find(control=control)

        def done(found: Any) -> None:
            self.empty_results = list(found)
            self._empty_searched = True
            self.show_empty()

        self.empty_summary.setText(tr("Recherche en cours…"))
        self.app.run_task(tr("Dossiers vides"), work, done)

    def show_empty(self) -> None:
        found = self.empty_results
        self.empty_summary.setText(
            tr(
                "{v} dossier(s) vide(s) (dont {inner} sous-dossier(s) vide(s) à l'intérieur).",
                v=len(found),
                inner=sum(f.subfolders for f in found),
            )
        )
        fill_table(
            self.empty_folders,
            [(n, f.path, f.subfolders) for n, f in enumerate(found, 1)],
        )

    def trash_empty(self) -> None:
        chosen = [
            self.empty_results[int(v) - 1]
            for v in selected_values(self.empty_folders)
            if v.isdigit() and 0 < int(v) <= len(self.empty_results)
        ]
        if not chosen:
            self.app.dialogs.info(
                self.win,
                tr("Dossiers vides"),
                tr("Cliquez d'abord sur un ou plusieurs dossiers (ou « Tout sélectionner »)."),
            )
            return
        backend = self.app.ctx.trash
        if backend is None:
            self.app.dialogs.info(
                self.win,
                tr("Corbeille"),
                tr("La mise à la Corbeille n'est disponible que sur Mac et Windows."),
            )
            return
        examples = "\n".join(f"• {f.path}" for f in chosen[:5])
        if not self.app.dialogs.confirm(
            self,
            tr("Mettre à la Corbeille"),
            tr(
                "{v} dossier(s) vide(s) iront dans la Corbeille :\n{examples}\n\nChacun est "
                "relu juste avant : s'il n'est plus vide, il reste en place. Récupérables "
                "depuis la Corbeille (« Remettre »).\n\nContinuer ?",
                v=len(chosen),
                examples=examples,
            ),
        ):
            self.app.status(tr("Rien n'a été mis à la Corbeille."))
            return

        def work(ctx: Any, control: Any, report: Any) -> Any:
            return EmptyFolderService(ctx.conn, ctx.clock, ctx.journal, backend).trash(
                chosen, control=control, report=report
            )

        def done(result: Any) -> None:
            lines = [tr("{v} dossier(s) vide(s) mis à la Corbeille.", v=result.folders)]
            if result.refused:
                lines.append(tr("{v} dossier(s) laissé(s) en place :", v=len(result.refused)))
                lines += [f"• {path} : {why}" for path, why in result.refused[:10]]
            self.app.dialogs.info(self.win, tr("Corbeille"), "\n".join(lines))
            kept = {path for path, _why in result.refused}
            gone = {f.path for f in chosen} - kept
            self.empty_results = [f for f in self.empty_results if f.path not in gone]
            self.show_empty()

        self.app.run_task(tr("Corbeille"), work, done)

    # ---- dossiers en double ----------------------------------------------------------------
    def find_folders(self) -> None:
        def work(ctx: Any, control: Any, report: Any) -> Any:
            report(tr("Recherche des dossiers en double…"))
            return FolderDuplicateService(ctx.conn, ctx.clock, ctx.journal).find(control=control)

        def done(groups: Any) -> None:
            self.folder_results = list(groups)
            self.show_folders()

        self.folder_summary.setText(tr("Recherche en cours…"))
        self.app.run_task(tr("Dossiers en double"), work, done)

    def show_folders(self) -> None:
        groups = self.folder_results
        extra = sum(len(g.extra) for g in groups)
        self.folder_summary.setText(
            tr(
                "{groups} groupe(s) de dossiers identiques · {extra} dossier(s) en trop · "
                "{size} récupérables.",
                groups=len(groups),
                extra=extra,
                size=human_size(sum(g.wasted for g in groups)),
            )
        )
        fill_table(
            self.folder_groups,
            [
                (
                    number,
                    g.kept.name,
                    len(g.copies),
                    g.files,
                    human_size(g.size),
                    human_size(g.wasted),
                    g.kept.path,
                )
                for number, g in enumerate(groups, 1)
            ],
        )
        self.load_folder_copies()

    def _folder_groups_selected(self) -> list[FolderGroup]:
        chosen = []
        for value in selected_values(self.folder_groups):
            if value.isdigit() and 0 < int(value) <= len(self.folder_results):
                chosen.append(self.folder_results[int(value) - 1])
        return chosen

    def load_folder_copies(self) -> None:
        rows = []
        for value in selected_values(self.folder_groups)[:200]:
            if not (value.isdigit() and 0 < int(value) <= len(self.folder_results)):
                continue
            group = self.folder_results[int(value) - 1]
            rows += [
                (
                    copy.path,
                    tr("GARDÉ (reste en place)") if index == 0 else tr("EN TROP (Corbeille)"),
                    value,
                )
                for index, copy in enumerate(group.copies)
            ]
        fill_table(self.folder_copies, rows)

    def keep_folder(self) -> None:
        path = selected_value(self.folder_copies)
        group = selected_value(self.folder_copies, 2)
        if path is None or group is None:
            self.app.dialogs.info(
                self.win,
                tr("Dossiers en double"),
                tr("Choisissez un groupe, puis le dossier à garder dans la liste du bas."),
            )
            return
        chosen = self.folder_results[int(group) - 1]
        for copy in chosen.copies:
            if copy.path == path:
                chosen.keep(copy.root_id, copy.rel_dir)
        self.show_folders()
        self.app.status(tr("Dossier gardé : {path}", path=path))

    def trash_folder_groups(self) -> None:
        groups = self._folder_groups_selected()
        if not groups:
            self.app.dialogs.info(
                self.win,
                tr("Dossiers en double"),
                tr("Cliquez d'abord sur un ou plusieurs groupes de dossiers."),
            )
            return
        self._trash_folders(groups)

    def trash_all_folders(self) -> None:
        if not self.folder_results:
            self.app.dialogs.info(
                self.win,
                tr("Dossiers en double"),
                tr(
                    "Aucun dossier en double : cliquez d'abord sur « Chercher les dossiers en "
                    "double »."
                ),
            )
            return
        self._trash_folders(self.folder_results)

    def _trash_folders(self, groups: list[FolderGroup]) -> None:
        backend = self.app.ctx.trash
        if backend is None:
            self.app.dialogs.info(
                self.win,
                tr("Corbeille"),
                tr("La mise à la Corbeille n'est disponible que sur Mac et Windows."),
            )
            return
        extra = [copy for g in groups for copy in g.extra]
        examples = "\n".join(
            tr("• garde {kept}\n   retire {extra}", kept=g.kept.path, extra=g.extra[0].path)
            for g in groups[:4]
        )
        if not self.app.dialogs.confirm(
            self,
            tr("Mettre à la Corbeille"),
            tr(
                "{v} dossier(s) en trop ({files} fichier(s), {size}) iront dans la Corbeille. "
                "Dans chaque groupe, le dossier GARDÉ reste en place.\n\n{examples}\n\n"
                "Avant chaque dossier, l'application le relit : il est laissé en place s'il "
                "contient un fichier inconnu de l'analyse, s'il a changé, ou si un outil "
                "ailleurs a besoin de ses fichiers. Chaque fichier est revérifié (copie "
                "identique gardée, comparée octet par octet) et peut être remis en place "
                "(écran Quarantaine).\n\nContinuer ?",
                v=len(extra),
                files=sum(c.files for c in extra),
                size=human_size(sum(c.size for c in extra)),
                examples=examples,
            ),
        ):
            self.app.status(tr("Rien n'a été mis à la Corbeille."))
            return

        def work(ctx: Any, control: Any, report: Any) -> Any:
            return FolderDuplicateService(ctx.conn, ctx.clock, ctx.journal, backend).trash_copies(
                extra, control=control, report=report
            )

        def done(result: Any) -> None:
            lines = [
                tr(
                    "{folders} dossier(s) mis à la Corbeille ({files} fichier(s), {size}).",
                    folders=result.folders,
                    files=result.files,
                    size=human_size(result.trashed_bytes),
                )
            ]
            if result.refused:
                lines.append(tr("{v} dossier(s) laissé(s) en place :", v=len(result.refused)))
                lines += [f"• {path} : {why}" for path, why in result.refused[:10]]
            self.app.dialogs.info(self.win, tr("Corbeille"), "\n".join(lines))
            gone = {path for path, _why in result.refused}
            removed = {c.path for c in extra} - gone
            self.folder_results = [
                g
                for g in (
                    FolderGroup(g.key, [c for c in g.copies if c.path not in removed])
                    for g in self.folder_results
                )
                if len(g.copies) > 1
            ]
            self.show_folders()
            self.refresh()

        self.app.run_task(tr("Corbeille"), work, done)

    # ---- toutes les copies en trop -----------------------------------------------------------
    def trash_all_surplus(self) -> None:
        backend = self.app.ctx.trash
        if backend is None:
            self.app.dialogs.info(
                self.win,
                tr("Corbeille"),
                tr("La mise à la Corbeille n'est disponible que sur Mac et Windows."),
            )
            return
        kind = self.group_kind.currentData()
        exts = self.group_exts.chosen()
        careful = self.same_name.isChecked()
        surplus, protected = self._service().surplus(kind, exts, same_name=careful)
        renamed = len(self._service().surplus(kind, exts)[0]) - len(surplus) if careful else 0
        if not surplus:
            self.app.dialogs.info(
                self.win, tr("Corbeille"), tr("Aucune copie en trop pour ce choix.")
            )
            return
        total = sum(size for _f, size in surplus)
        if not self.app.dialogs.confirm(
            self,
            tr("Tout nettoyer"),
            tr(
                "{what} : {v} copie(s) en trop ({size}) iront dans la Corbeille. Dans chaque "
                "groupe, le fichier RÉFÉRENCE reste en place : vous gardez toujours un "
                "exemplaire de chaque fichier.\n\nAvant chaque fichier, l'application "
                "vérifie qu'il n'a pas changé et qu'une copie identique est gardée "
                "(comparaison octet par octet). Tout reste récupérable (« Remettre en place », "
                "écran Quarantaine). Vous pouvez annuler pendant l'opération (écran "
                "Analyse).{protected}\n\nContinuer ?",
                what=self.group_kind.currentText() + " · " + self.group_exts.text().rstrip(" ▾"),
                v=len(surplus),
                size=human_size(total),
                protected=tr(
                    "\n\n{v} copie(s) dont un outil a besoin (DLL, include, indicateur "
                    "appelé) sont protégées et restent en place.",
                    v=protected,
                )
                if protected
                else "",
            )
            + (
                tr(
                    "\n\n{v} copie(s) identique(s) mais au nom différent restent en place "
                    "(case « Prudent » cochée).",
                    v=renamed,
                )
                if renamed
                else ""
            ),
        ):
            self.app.status(tr("Rien n'a été mis à la Corbeille."))
            return
        ids = [f for f, _s in surplus]

        def work(ctx: Any, control: Any, report: Any) -> Any:
            deletion = DeletionService(ctx.conn, ctx.clock, ctx.journal, backend)
            result = DeletionResult()
            for start in range(0, len(ids), 50):
                control.checkpoint()
                part = deletion.trash(ids[start : start + 50], "doublons")
                result.trashed += part.trashed
                result.trashed_bytes += part.trashed_bytes
                result.refused += part.refused
                report(
                    tr(
                        "Corbeille : {done} / {total} copies ({size})",
                        done=min(start + 50, len(ids)),
                        total=len(ids),
                        size=human_size(result.trashed_bytes),
                    )
                )
            return result

        def done(result: Any) -> None:
            lines = [
                tr(
                    "{trashed} copie(s) en trop mise(s) à la Corbeille ({v}).",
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

        self.app.run_task(tr("Tout nettoyer"), work, done)

    def _deletion(self) -> DeletionService:
        ctx = self.app.ctx
        return DeletionService(ctx.conn, ctx.clock, ctx.journal, ctx.trash)

    def _groups_selected(self) -> list[int]:
        return [int(v) for v in selected_values(self.groups)]

    def trash_group(self) -> None:
        groups = self._groups_selected()
        if not groups:
            self.app.dialogs.info(
                self.win, tr("Corbeille"), tr("Sélectionnez un ou plusieurs groupes de doublons.")
            )
            return
        deletion = self._deletion()
        surplus = [f for group in groups for f in deletion.surplus_of_group(group)]
        kept = self._service().renamed_copies(groups) if self.same_name.isChecked() else set()
        surplus = [f for f in surplus if f not in kept]
        if not surplus:
            self.app.dialogs.info(
                self.win,
                tr("Corbeille"),
                tr(
                    "Aucune copie à mettre à la Corbeille : les {v} copie(s) de ces groupes "
                    "ont un nom différent du fichier gardé (case « Prudent » cochée).",
                    v=len(kept),
                ),
            )
            return
        self.trash_with_confirmation(
            surplus,
            "doublons",
            tr(
                "{v} groupe(s) choisi(s) : la référence de chaque groupe est conservée, "
                "leurs {v2} copie(s) identique(s) partent à la Corbeille.",
                v=len(groups),
                v2=len(surplus),
            )
            + (
                tr(
                    " {v} copie(s) au nom différent restent en place (case « Prudent »).",
                    v=len(kept),
                )
                if kept
                else ""
            ),
            allow_unique=False,
        )

    def trash_one(self) -> None:
        members = [int(v) for v in selected_values(self.members)]
        if not members:
            self.app.dialogs.info(
                self.win,
                tr("Corbeille"),
                tr("Sélectionnez un ou plusieurs groupes, puis les fichiers à supprimer."),
            )
            return
        # 1.6.0 : vous supprimez exactement ce que vous choisissez, références comprises ;
        # un autre exemplaire du groupe devient alors la référence. Si tous les exemplaires
        # d'un contenu sont choisis, le dernier est signalé « exemplaire unique ».
        self.trash_with_confirmation(
            members,
            "doublons",
            tr("{v} fichier(s) choisi(s) dans les doublons.", v=len(members)),
            allow_unique=False,  # 2.7.0 : toujours au moins un exemplaire gardé
        )

    def _service(self) -> DuplicateService:
        ctx = self.app.ctx
        return DuplicateService(ctx.conn, ctx.clock, ctx.journal)

    def refresh(self) -> None:
        """2.6.0 : totaux, groupes et similarités lus en arrière-plan."""
        kind = self.group_kind.currentData()
        exts = self.group_exts.chosen()
        similar_kind = self.kind.currentData()
        ctx = self.app.ctx

        def compute(conn: Any) -> tuple[Any, Any, Any, bool, dict[str, int]]:
            service = DuplicateService(conn, ctx.clock, ctx.journal)
            computed = conn.execute(
                "SELECT 1 FROM job WHERE kind = 'duplicates' AND state = 'completed' LIMIT 1"
            ).fetchone()
            return (
                service.totals(kind, exts),
                service.groups(limit=5000, kind=kind, exts=exts),
                service.similar(similar_kind, limit=5000),
                computed is not None,
                service.ext_counts(),
            )

        self.groups.count_label.setText(tr("Chargement…"))  # type: ignore[attr-defined]
        self.app.load("doublons", compute, self._show)

    def compute_now(self) -> None:
        """2.6.2 : seulement l'étape « Doublons et similarités » (après une analyse
        interrompue, ou pour recalculer sans tout relancer)."""
        from mtlm.app.pipeline import run_steps

        def work(ctx: Any, control: Any, report: Any) -> list[tuple[str, str]]:
            return run_steps(ctx, ["doublons"], control, report)

        def done(results: list[tuple[str, str]]) -> None:
            self.refresh()
            self.app.dialogs.info(
                self.win, tr("Doublons"), "\n".join(summary for _label, summary in results)
            )

        self.app.run_task(tr("Doublons"), work, done)

    def _show(self, found: tuple[Any, Any, Any, bool, dict[str, int]]) -> None:
        (count, extra, wasted), groups, similar, computed, ext_counts = found
        self.group_exts.set_counts(ext_counts)
        if not computed:
            self.summary.setText(
                incomplete_text()
                + "<br>"
                + tr(
                    "Ou cliquez sur <b>« Calculer les doublons maintenant »</b> pour les "
                    "calculer tout de suite avec les empreintes déjà lues."
                )
            )
        else:
            self.summary.setText(
                tr(
                    "{groups} groupe(s) de fichiers identiques · {extra} copie(s) en trop · "
                    "{size} récupérables. Dans chaque groupe, le fichier RÉFÉRENCE est gardé ; "
                    "les autres sont des copies en trop.",
                    groups=count,
                    extra=extra,
                    size=human_size(wasted),
                )
            )
        fill_table(
            self.groups,
            [
                (
                    g.id,
                    g.name,
                    tr(GROUP_KINDS.get(g.kind, g.kind)),
                    g.member_count,
                    human_size(g.size),
                    tr("oui") if g.reference_chosen_by_user else tr("non"),
                    g.sha256_hex[:20],
                    human_size(g.size * (g.member_count - 1)),
                )
                for g in groups
            ],
        )
        labels = {
            "text_normalized_equal": tr("équivalent normalisé"),
            "text_similar": tr("source similaire"),
            "set_similar": tr("SET similaire"),
        }
        fill_table(
            self.similar,
            [(round(r.score, 3), labels[r.kind], r.path_a, r.path_b, r.method) for r in similar],
        )
        self.load_members()

    def _group(self) -> int | None:
        value = selected_value(self.groups)
        return int(value) if value else None

    def load_members(self) -> None:
        groups = self._groups_selected()
        service = self._service()
        rows = []
        for group in groups[:500]:
            members = service.members(group)
            kept_name = next((m.rel_path.rpartition("/")[2] for m in members if m.is_reference), "")
            for m in members:
                same = m.rel_path.rpartition("/")[2] == kept_name
                rows.append(
                    (
                        m.file_id,
                        tr("RÉFÉRENCE (conservée)")
                        if m.is_reference
                        else (
                            tr("admissible à la quarantaine")
                            if m.admissible
                            else tr("non admissible : {reason}", reason=m.reason)
                        ),
                        m.rel_path,
                        group,
                        tr("—")
                        if m.is_reference
                        else (
                            tr("même nom")
                            if same
                            else (
                                tr("nom différent : gardé (Prudent)")
                                if self.same_name.isChecked()
                                else tr("nom différent")
                            )
                        ),
                    )
                )
        fill_table(self.members, rows)

    def set_reference(self) -> None:
        member = selected_value(self.members)
        group = selected_value(self.members, 3)
        if member is None or group is None:
            self.app.dialogs.info(
                self.win, tr("Référence"), tr("Sélectionnez un groupe puis le fichier à conserver.")
            )
            return
        self._service().set_reference(int(group), int(member))
        self.load_members()

    def verify_bytes(self) -> None:
        groups = self._groups_selected()
        if not groups:
            self.app.dialogs.info(
                self.win, tr("Vérification"), tr("Sélectionnez un ou plusieurs groupes.")
            )
            return
        different = [g for g in groups if not self._service().verify_bytewise(g)]
        self.app.dialogs.info(
            self.win,
            tr("Vérification octet par octet"),
            tr("{v} groupe(s) identique(s) octet par octet.", v=len(groups) - len(different))
            + (
                tr(
                    "\n{v} groupe(s) DIFFÉRENT(S) : {v2} — leurs fichiers ne sont plus "
                    "admissibles.",
                    v=len(different),
                    v2=", ".join(map(str, different)),
                )
                if different
                else ""
            ),
        )
        self.load_members()


class ArchivesPage(Page):
    key, title, icon = "archives", "Archives", "🗜"
    subtitle = (
        "Vos fichiers compressés (ZIP, RAR, 7z, TAR, GZ…) : ce qu'ils contiennent, s'ils sont "
        "déjà décompressés sur le disque, et la décompression à la demande."
    )

    def __init__(self, app: UiApp) -> None:
        super().__init__(app)
        self.banner(
            tr(
                "Les archives sont <b>lues sans rien extraire</b> : chaque fichier "
                "contenu est comparé à vos fichiers. <b>« Déjà décompressée »</b> = tout "
                "son contenu existe déjà sur le disque : on peut la mettre à la "
                "Corbeille sans rien perdre. Pour décompresser, cliquez sur les archives "
                "voulues puis « Décompresser » : un dossier à leur nom est créé à côté "
                "d'elles, chaque fichier est vérifié, et l'archive part à la Corbeille "
                "seulement si tout est vérifié."
            ),
            "banner",
        )
        self.tabs = QTabWidget()
        main = QWidget()
        main_layout = QVBoxLayout(main)
        filters = QHBoxLayout()
        self.archive_filter = QComboBox()
        self.archive_filter.setAccessibleName(tr("Archives affichées"))
        for label, value in (
            (tr("Toutes les archives"), "toutes"),
            (tr("🔒 Protégées par mot de passe"), "protegees"),
            (tr("Avec un problème (protégées, abîmées, incomplètes)"), "problemes"),
        ):
            self.archive_filter.addItem(label, value)
        self.archive_filter.currentIndexChanged.connect(lambda _i: self.refresh())
        self.protected_count = QLabel("")
        self.protected_count.setObjectName("cardHint")
        filters.addWidget(self.archive_filter)
        main_layout.addLayout(filters)
        self.archives = make_table(
            ["N°", tr("Archive"), tr("Format"), tr("Fichiers"), tr("Contient"), "SET", tr("État")],
            badge_columns=(6,),
            multi=True,
            noun="archive",
        )
        filters.addWidget(ExtFilter(self.archives, 1))
        filters.addWidget(self.protected_count)
        filters.addStretch(1)
        self.archives.itemSelectionChanged.connect(self.load_entries)
        main_layout.addWidget(self.archives, 2)
        main_layout.addLayout(self._row(*self.select_buttons("archives", self.archives)))
        self.entries = make_table(
            [
                tr("Fichier dans l'archive"),
                tr("Type"),
                tr("Taille"),
                tr("Lecture"),
                tr("Déjà sur le disque ?"),
            ],
            noun="fichier",
        )
        main_layout.addWidget(self.entries, 2)
        main_layout.addLayout(
            self._row(
                self.btn(
                    "decompresser",
                    tr("Décompresser les archives choisies (puis Corbeille)"),
                    self.extract,
                ),
                self.btn(
                    "corbeille",
                    tr("Mettre à la Corbeille les archives déjà décompressées choisies"),
                    self.trash_redundant,
                ),
                self.btn("actualiser", tr("Actualiser"), self.refresh),
            )
        )

        self.tabs.addTab(main, tr("Toutes les archives"))
        self.tabs.addTab(self._dups_tab(), tr("Archives en double"))
        self.tabs.currentChanged.connect(self._tab_opened)
        self.layout_.addWidget(self.tabs, 1)

    @staticmethod
    def _row(*buttons: QWidget) -> FlowLayout:
        row = FlowLayout()
        for button in buttons:
            row.addWidget(button)
        return row

    def _service(self) -> ArchiveService:
        ctx = self.app.ctx
        return ArchiveService(ctx.conn, ctx.clock, ctx.journal)

    def refresh(self) -> None:
        formats = {
            "zip": "ZIP",
            "rar": "RAR",
            "7z": "7z",
            "gzip": "GZ / TAR.GZ",
            "other": "TAR / BZ2 / XZ",
        }
        service = self._service()
        every = service.rows()
        mode = self.archive_filter.currentData()
        rows = (
            [r for r in every if r.protected]
            if mode == "protegees"
            else [r for r in every if r.status != "ok" or r.protected]
            if mode == "problemes"
            else every
        )
        protected = sum(1 for r in every if r.protected)
        self.protected_count.setText(
            tr("🔒 {protected} archive(s) protégée(s) par mot de passe", protected=protected)
            if protected
            else ""
        )
        fill_table(
            self.archives,
            [
                (
                    r.file_id,
                    r.rel_path,
                    formats.get(r.format, r.format),
                    r.files,
                    r.contents,
                    r.sets,
                    r.verdict,
                )
                for r in rows
            ],
        )
        self.load_entries()

    def load_entries(self) -> None:
        value = selected_value(self.archives)
        fill_table(
            self.entries,
            []
            if value is None
            else [
                (inner, kind, human_size(size) if size is not None else "", state, where)
                for inner, kind, size, state, where in self._service().entries(int(value))
            ],
        )

    def extract(self) -> None:
        chosen = [int(v) for v in selected_values(self.archives)]
        if not chosen:
            self.app.dialogs.info(
                self.win, tr("Décompresser"), tr("Cliquez sur les archives à décompresser.")
            )
            return
        backend = self.app.ctx.trash
        if not self.app.dialogs.confirm(
            self,
            tr("Décompresser"),
            tr(
                "Décompresser {v} archive(s), chacune dans un nouveau dossier à son nom, "
                "à côté d'elle ? Chaque fichier extrait est vérifié par son empreinte.",
                v=len(chosen),
            )
            + (
                tr(
                    " Ensuite, l'archive part à la Corbeille (récupérable), seulement si "
                    "tout est vérifié."
                )
                if backend is not None
                else tr(
                    " (La Corbeille n'est disponible que sur Mac et Windows : l'archive "
                    "restera en place.)"
                )
            )
            + tr("\n\nAprès, relancez « Tout analyser » pour analyser les fichiers extraits."),
        ):
            return

        def work(ctx: Any, _control: Any, _report: Any) -> Any:
            return ArchiveService(ctx.conn, ctx.clock, ctx.journal).extract(
                chosen, backend, trash_archive=True
            )

        def done(result: Any) -> None:
            text = tr(
                "{extracted} archive(s) décompressée(s) ({files} fichier(s) vérifié(s)), "
                "{trashed} mise(s) à la Corbeille.",
                extracted=result.extracted,
                files=result.files,
                trashed=result.trashed,
            )
            if result.refused:
                text += tr("\n{v} laissée(s) intacte(s) :\n", v=len(result.refused)) + "\n".join(
                    f"• n°{a} : {why}" for a, why in result.refused[:10]
                )
            self.app.dialogs.info(self.win, tr("Décompresser"), text)
            self.refresh()

        self.app.run_task(tr("Décompression"), work, done)

    def trash_redundant(self) -> None:
        chosen = [int(v) for v in selected_values(self.archives)]
        if not chosen:
            self.app.dialogs.info(
                self.win, tr("Corbeille"), tr("Cliquez sur les archives concernées.")
            )
            return
        if self.app.ctx.trash is None:
            self.app.dialogs.info(
                self.win,
                tr("Corbeille"),
                tr("La mise à la Corbeille n'est disponible que sur Mac et Windows."),
            )
            return
        if not self.app.dialogs.confirm(
            self,
            tr("Mettre à la Corbeille"),
            tr(
                "{v} archive(s) choisie(s). Seules celles dont TOUT le contenu existe "
                "déjà sur le disque partent à la Corbeille (récupérables) ; les autres "
                "restent.",
                v=len(chosen),
            ),
        ):
            return
        result = self._service().trash_redundant(chosen, self.app.ctx.trash)
        text = tr("{trashed} archive(s) mise(s) à la Corbeille.", trashed=result.trashed)
        if result.refused:
            text += tr("\n{v} laissée(s) en place :\n", v=len(result.refused)) + "\n".join(
                f"• n°{a} : {why}" for a, why in result.refused[:10]
            )
        self.app.dialogs.info(self.win, tr("Corbeille"), text)
        self.refresh()

    # ---- archives en double (2.7.3) --------------------------------------------------------
    TAB_DUPS = 1

    def _dups_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        hint = QLabel(
            tr(
                "Trois cas, jamais mélangés : <b>identiques</b> (même empreinte, octet pour "
                "octet la même archive), <b>même contenu</b> (archive refaite ou renommée, "
                "mais exactement les mêmes fichiers dedans) et <b>contenue dans une archive "
                "plus grande</b> (chacun de ses fichiers est aussi dans l'autre). Une archive "
                "est <b>gardée</b> dans chaque groupe ; seules les autres sont proposées. "
                "Les archives protégées par mot de passe ou mal lues ne sont comparées que "
                "par leur empreinte. Rien n'est décompressé ni exécuté."
            )
        )
        hint.setWordWrap(True)
        hint.setObjectName("cardHint")
        layout.addWidget(hint)
        top = QHBoxLayout()
        top.addWidget(
            self.btn(
                "chercher_doubles",
                tr("Chercher les archives en double"),
                self.find_dups,
                role="primary",
            )
        )
        self.dup_kind = QComboBox()
        self.dup_kind.setAccessibleName(tr("Cas affichés"))
        self.dup_kind.addItem(tr("Tous les cas"), None)
        for value, label in ARCHIVE_DUP_LABELS.items():
            self.dup_kind.addItem(tr(label), value)
        self.dup_kind.currentIndexChanged.connect(lambda _i: self.show_dups())
        top.addWidget(self.dup_kind)
        self.dup_summary = QLabel(tr("Pas encore cherché."))
        self.dup_summary.setObjectName("cardHint")
        self.dup_summary.setWordWrap(True)
        top.addWidget(self.dup_summary, 1)
        layout.addLayout(top)
        self.dup_table = make_table(
            [
                "N°",
                tr("Cas"),
                tr("Archive en trop"),
                tr("Taille"),
                tr("Fichiers dedans"),
                tr("Archive gardée"),
            ],
            badge_columns=(1,),
            multi=True,
            noun="archive",
        )
        top.insertWidget(1, ExtFilter(self.dup_table, 2))
        layout.addWidget(self.dup_table, 1)
        layout.addLayout(
            self._row(
                *self.select_buttons("archives_doubles", self.dup_table),
                self.btn(
                    "corbeille_doubles",
                    tr("Mettre les archives en trop choisies à la Corbeille"),
                    self.trash_dups,
                ),
            )
        )
        self.dup_groups: list[ArchiveDupGroup] = []
        self._dups_searched = False
        return tab

    def show_tab(self, index: int) -> None:
        self.tabs.setCurrentIndex(index)

    def _tab_opened(self, index: int) -> None:
        if index == self.TAB_DUPS and not self._dups_searched and not self.app.busy:
            self.find_dups()

    def find_dups(self) -> None:
        def work(ctx: Any, _control: Any, report: Any) -> Any:
            report(tr("Recherche des archives en double…"))
            return ArchiveDuplicateService(ctx.conn, ctx.clock, ctx.journal).groups()

        def done(groups: Any) -> None:
            self.dup_groups = list(groups)
            self._dups_searched = True
            self.show_dups()

        self.dup_summary.setText(tr("Recherche en cours…"))
        self.app.run_task(tr("Archives en double"), work, done)

    def show_dups(self) -> None:
        if not self._dups_searched:
            return
        kind = self.dup_kind.currentData()
        groups = [g for g in self.dup_groups if kind is None or g.kind == kind]
        rows = [
            (
                copy.file_id,
                tr(ARCHIVE_DUP_LABELS[g.kind]),
                copy.rel_path,
                human_size(copy.size),
                copy.files or "—",
                g.keeper.rel_path,
            )
            for g in groups
            for copy in g.copies
        ]
        fill_table(self.dup_table, rows)
        counts = {
            k: sum(len(g.copies) for g in self.dup_groups if g.kind == k)
            for k in ARCHIVE_DUP_LABELS
        }
        self.dup_summary.setText(
            tr(
                "{v} archive(s) en trop ({identical} identique(s), {same} même contenu, "
                "{inside} contenue(s) dans une autre) · {size} récupérables.",
                v=sum(counts.values()),
                identical=counts["identique"],
                same=counts["meme_contenu"],
                inside=counts["incluse"],
                size=human_size(sum(g.reclaim for g in self.dup_groups)),
            )
        )

    def trash_dups(self) -> None:
        chosen = [int(v) for v in selected_values(self.dup_table)]
        if not chosen:
            self.app.dialogs.info(
                self.win,
                tr("Archives en double"),
                tr("Cliquez d'abord sur une ou plusieurs archives (ou « Tout sélectionner »)."),
            )
            return
        backend = self.app.ctx.trash
        if backend is None:
            self.app.dialogs.info(
                self.win,
                tr("Corbeille"),
                tr("La mise à la Corbeille n'est disponible que sur Mac et Windows."),
            )
            return
        if not self.app.dialogs.confirm(
            self,
            tr("Mettre à la Corbeille"),
            tr(
                "{v} archive(s) en trop iront dans la Corbeille (récupérables avec "
                "« Remettre »). L'archive gardée de chaque groupe reste en place et est "
                "relue juste avant : si elle a changé ou n'est plus là, rien ne part.\n\n"
                "Continuer ?",
                v=len(chosen),
            ),
        ):
            self.app.status(tr("Rien n'a été mis à la Corbeille."))
            return

        def work(ctx: Any, _control: Any, _report: Any) -> Any:
            return ArchiveDuplicateService(ctx.conn, ctx.clock, ctx.journal).trash(chosen, backend)

        def done(result: Any) -> None:
            text = tr(
                "{trashed} archive(s) mise(s) à la Corbeille ({size} libérés).",
                trashed=result.trashed,
                size=human_size(result.trashed_bytes),
            )
            if result.refused:
                text += tr("\n{v} laissée(s) en place :\n", v=len(result.refused)) + "\n".join(
                    f"• n°{a} : {why}" for a, why in result.refused[:10]
                )
            self.app.dialogs.info(self.win, tr("Archives en double"), text)
            self.refresh()
            self.find_dups()

        self.app.run_task(tr("Archives en double"), work, done)


class RiskPage(Page):
    key, title, icon = "risques", "Fichiers à risque", "⚠️"
    subtitle = (
        "Ce que certains fichiers pourraient faire de dangereux, repéré en les lisant "
        "seulement. Ce n'est pas un antivirus."
    )

    def __init__(self, app: UiApp) -> None:
        super().__init__(app)
        self.banner(
            tr(
                "<b>Analyse 100 % locale, sur votre Mac</b> : les fichiers sont "
                "seulement lus, <b>jamais exécutés</b>, et <b>rien n'est envoyé sur "
                "Internet</b>. On repère des <b>signes</b> : DLL, robots qui peuvent "
                "télécharger, lancer un programme, effacer des fichiers ou lire le "
                "clavier, programmes et scripts (.exe, .bat…), fichiers déguisés, "
                "archives protégées par mot de passe. <b>Ce n'est pas un antivirus</b> : "
                "un signe n'est pas une preuve, et un virus inconnu peut passer "
                "inaperçu. En cas de doute, passez le fichier dans un antivirus pour Mac "
                "avant de l'utiliser."
            ),
            "bannerSafe",
        )
        self.findings = make_table(
            ["N°", tr("Niveau"), tr("Fichier"), tr("Ce qu'il pourrait faire")],
            badge_columns=(1,),
            multi=True,
            noun="fichier",
        )
        self.layout_.addWidget(ExtFilter(self.findings, 2))
        self.layout_.addWidget(self.findings, 1)
        self.summary = QLabel(tr("Cliquez sur « Rechercher les fichiers à risque »."))
        self.summary.setObjectName("cardHint")
        self.layout_.addWidget(self.summary)
        self.button_row(
            self.btn("rechercher", tr("Rechercher les fichiers à risque"), self.scan),
            *self.select_buttons("fichiers", self.findings),
            self.btn("corbeille", tr("Mettre les fichiers choisis à la Corbeille"), self.trash),
        )
        self._rows: list[Any] = []
        self._scanned = False

    def scan(self) -> None:
        def work(ctx: Any, control: Any, _report: Any) -> Any:
            service = RiskService(ctx.conn)
            rows = service.scan(control=control)
            service.save(rows, iso_utc(ctx.clock.now()))
            return rows

        def done(rows: Any) -> None:
            self._rows = list(rows)
            self._scanned = True
            self._show()

        self.app.run_task(tr("Fichiers à risque"), work, done)

    def _show(self) -> None:
        if not self._scanned:
            fill_table(self.findings, [])
            self.summary.setText(
                tr(
                    "Pas encore recherché : la recherche se fait à la fin de « Tout "
                    "analyser », ou maintenant avec « Rechercher les fichiers à risque »."
                )
            )
            return
        fill_table(
            self.findings,
            [
                (r.file_id, tr(RISK_LABELS.get(r.level, r.level)), r.rel_path, tr_text(r.reasons))
                for r in self._rows
            ],
        )
        high = sum(r.level == "élevé" for r in self._rows)
        watch = sum(r.level == "à surveiller" for r in self._rows)
        self.summary.setText(
            tr(
                "{high} fichier(s) à risque élevé, {watch} à surveiller, {v} pour "
                "information. Rappel : ce sont des signes, pas des preuves de virus.",
                high=high,
                watch=watch,
                v=len(self._rows) - high - watch,
            )
            if self._rows
            else tr(
                "Aucun signe de risque trouvé dans les fichiers analysés (ce qui ne "
                "garantit pas l'absence de virus)."
            )
        )

    def trash(self) -> None:
        chosen = [int(v) for v in selected_values(self.findings)]
        if not chosen:
            self.app.dialogs.info(
                self.win, tr("Corbeille"), tr("Cliquez sur les fichiers concernés.")
            )
            return
        self.trash_with_confirmation(
            chosen, "risques", tr("{v} fichier(s) signalé(s) à risque.", v=len(chosen))
        )

    def refresh(self) -> None:
        """2.7.0 : résultats gardés de la dernière recherche (faite pendant l'analyse)."""

        def shown(found: tuple[str | None, list[Any]]) -> None:
            scanned_at, rows = found
            self._scanned = scanned_at is not None
            self._rows = rows
            self._show()

        self.app.load("risques", lambda conn: RiskService(conn).saved(), shown)
