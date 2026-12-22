"""Filtre « Types de fichiers » (2.7.6) : choisir les extensions (DLL, EX4, MQ4, TPL, SET,
JPG, CSV, RAR…) à afficher, sélectionner et mettre à la Corbeille.

Attaché à une liste, il **cache** les lignes des autres types ; une ligne cachée n'est jamais
prise par « Tout sélectionner » ni par une action (voir ``visible_selected_rows``). Les types
proposés sont ceux réellement présents dans la liste (ou fournis par :meth:`set_counts`).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import (
    QListWidget,
    QListWidgetItem,
    QMenu,
    QTableWidget,
    QToolButton,
    QWidgetAction,
)

from mtlm.core.i18n import tr

#: Types courants, proposés en premier et dans cet ordre.
COMMON = (
    "ex4", "ex5", "mq4", "mq5", "mqh", "dll", "set", "tpl", "chr", "csv", "txt", "htm",
    "html", "pdf", "jpg", "jpeg", "png", "gif", "bmp", "wav", "zip", "rar", "7z",
)  # fmt: skip
NO_EXT = ""


def ext_of(text: str) -> str:
    """Extension d'un nom ou d'un chemin (« / » ou « \\ »), en minuscules, sans le point."""
    name = text.replace("\\", "/").rpartition("/")[2]
    stem, dot, ext = name.rpartition(".")
    return ext.lower() if dot and stem and ext and " " not in ext else ""


def label_of(ext: str) -> str:
    return ext.upper() if ext else tr("(sans extension)")


class ExtFilter(QToolButton):
    """Bouton « Types de fichiers : tous ▾ » et sa liste de cases à cocher."""

    def __init__(
        self,
        table: QTableWidget | None = None,
        column: int = 0,
        on_change: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self._table = table
        self._column = column
        self._on_change = on_change
        self._counts: Counter[str] = Counter()
        self._fixed: dict[str, int] | None = None
        self._unchecked: set[str] = set()
        self.setObjectName("extFilter")
        self.setAccessibleName(tr("Types de fichiers"))
        self.setToolTip(
            tr(
                "Choisissez les types de fichiers (DLL, EX4, MQ4, TPL, SET, JPG, CSV, RAR…) à "
                "afficher. Les autres sont cachés : « Tout sélectionner », « Tout nettoyer » "
                "et la Corbeille ne les touchent pas."
            )
        )
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.list = QListWidget()
        self.list.setMinimumWidth(220)
        self.list.setMinimumHeight(260)
        self.list.itemChanged.connect(self._item_changed)
        menu = QMenu(self)
        menu.addAction(tr("Tout cocher"), lambda: self.set_checked(None))
        menu.addAction(tr("Tout décocher"), lambda: self.set_checked(()))
        menu.addSeparator()
        holder = QWidgetAction(menu)
        holder.setDefaultWidget(self.list)
        menu.addAction(holder)
        self.setMenu(menu)
        if table is not None:
            table._mtlm_ext_filter = self  # type: ignore[attr-defined]
        self._update_text()

    # ---- état ------------------------------------------------------------------------------
    def available(self) -> list[str]:
        counts = self._fixed if self._fixed is not None else self._counts
        common = [e for e in COMMON if e in counts]
        rest = sorted(e for e in counts if e not in COMMON and e != NO_EXT)
        return common + rest + ([NO_EXT] if NO_EXT in counts else [])

    def chosen(self) -> set[str] | None:
        """``None`` : tous les types ; sinon les extensions cochées."""
        if not self._unchecked:
            return None
        return {e for e in self.available() if e not in self._unchecked}

    def accepts(self, ext: str) -> bool:
        return ext not in self._unchecked

    def set_checked(self, exts: Iterable[str] | None) -> None:
        """Coche exactement ``exts`` (``None`` : tout)."""
        keep = None if exts is None else {e.lower().lstrip(".") for e in exts}
        self._unchecked = set() if keep is None else {e for e in self.available() if e not in keep}
        if keep is not None:
            # un type pas encore présent reste exclu s'il apparaît plus tard
            self._unchecked |= {e for e in COMMON if e not in keep}
        self._rebuild()
        self._changed()

    def set_counts(self, counts: dict[str, int]) -> None:
        """Types proposés fournis par l'appelant (ex. tous les groupes de doublons)."""
        self._fixed = dict(counts)
        self._rebuild()

    # ---- liste -----------------------------------------------------------------------------
    def apply(self) -> None:
        """Recompte les types de la liste et cache les lignes des types décochés."""
        table = self._table
        if table is None:
            return
        counts: Counter[str] = Counter()
        hidden = 0
        for row in range(table.rowCount()):
            item = table.item(row, self._column)
            ext = ext_of(item.text()) if item is not None else NO_EXT
            counts[ext] += 1
            hide = not self.accepts(ext)
            hidden += hide
            if table.isRowHidden(row) != hide:
                table.setRowHidden(row, hide)
        table._mtlm_hidden = hidden  # type: ignore[attr-defined]
        model = table.selectionModel()
        if hidden and model is not None:
            flags = (
                QItemSelectionModel.SelectionFlag.Deselect | QItemSelectionModel.SelectionFlag.Rows
            )
            for index in model.selectedRows():
                if table.isRowHidden(index.row()):
                    model.select(index, flags)
        self._counts = counts
        self._rebuild()
        from mtlm.ui.base import update_count

        update_count(table)

    def _rebuild(self) -> None:
        counts = self._fixed if self._fixed is not None else self._counts
        blocked = self.list.blockSignals(True)
        try:
            self.list.clear()
            for ext in self.available():
                item = QListWidgetItem(f"{label_of(ext)}  ({counts.get(ext, 0)})")
                item.setData(Qt.ItemDataRole.UserRole, ext)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    Qt.CheckState.Unchecked if ext in self._unchecked else Qt.CheckState.Checked
                )
                self.list.addItem(item)
        finally:
            self.list.blockSignals(blocked)
        self._update_text()

    def _item_changed(self, item: QListWidgetItem) -> None:
        ext = str(item.data(Qt.ItemDataRole.UserRole))
        if item.checkState() == Qt.CheckState.Checked:
            self._unchecked.discard(ext)
        else:
            self._unchecked.add(ext)
        self._changed()

    def _changed(self) -> None:
        self._update_text()
        if self._table is not None:
            self.apply()
        if self._on_change is not None:
            self._on_change()

    def _update_text(self) -> None:
        chosen = self.chosen()
        if chosen is None:
            text = tr("Types de fichiers : tous")
        elif not chosen:
            text = tr("Types de fichiers : aucun")
        else:
            names = [label_of(e) for e in self.available() if e in chosen]
            text = tr("Types de fichiers : {v}", v=", ".join(names[:4]))
            if len(names) > 4:
                text += f" (+{len(names) - 4})"
        self.setText(text + " ▾")
