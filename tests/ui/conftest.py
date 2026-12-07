"""Tests de l'interface : Qt sans écran (offscreen) et dialogues simulés."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# 2.6.0 : les écrans lourds se lisent en arrière-plan ; les tests les lisent directement
# (test dédié à la lecture en arrière-plan : test_ui_260.py).
os.environ.setdefault("MTLM_LECTURE_DIRECTE", "1")

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtWidgets import QWidget

from mtlm.core.clock import FixedClock
from mtlm.core.paths import AppPaths
from mtlm.ui import fx
from mtlm.ui.main import build_window
from mtlm.ui.window import MainWindow


class FakeDialogs:
    """Remplace les fenêtres de dialogue : réponses programmées, messages enregistrés."""

    def __init__(self) -> None:
        self.directories: list[Path | None] = []
        self.save_paths: list[Path | None] = []
        self.confirm_answer = True
        self.answers: list[bool] = []  # réponses successives (sinon ``confirm_answer``)
        self.infos: list[tuple[str, str]] = []
        self.errors: list[tuple[str, str]] = []
        self.confirms: list[str] = []
        self.choices: list[list[str] | None] = []  # réponses programmées des listes à cocher
        self.offered: list[list[tuple[str, str]]] = []
        self.texts: list[str | None] = []  # réponses programmées des saisies de texte
        self.urls: list[str] = []  # pages qui auraient été ouvertes dans le navigateur
        self.levels: list[tuple[str, bool] | None] = []  # réponses programmées (niveau)
        self.level_offers: list[list[tuple[str, str, list[str]]]] = []

    def choose_directory(self, parent: QWidget, title: str) -> Path | None:
        return self.directories.pop(0) if self.directories else None

    def save_file(self, parent: QWidget, title: str, suggestion: str) -> Path | None:
        return self.save_paths.pop(0) if self.save_paths else None

    def confirm(self, parent: QWidget, title: str, text: str) -> bool:
        self.confirms.append(text)
        return self.answers.pop(0) if self.answers else self.confirm_answer

    def info(self, parent: QWidget, title: str, text: str) -> None:
        self.infos.append((title, text))

    def error(self, parent: QWidget, title: str, text: str) -> None:
        self.errors.append((title, text))

    def ask_text(self, parent: QWidget, title: str, text: str, default: str = "") -> str | None:
        return self.texts.pop(0) if self.texts else None

    def open_url(self, url: str) -> None:
        self.urls.append(url)

    def choose_level(
        self,
        parent: QWidget,
        title: str,
        text: str,
        options: list[tuple[str, str, list[str]]],
        same_label: str | None = None,
    ) -> tuple[str, bool] | None:
        self.level_offers.append(options)
        return self.levels.pop(0) if self.levels else None

    def choose_items(
        self, parent: QWidget, title: str, text: str, items: list[tuple[str, str]]
    ) -> list[str] | None:
        self.offered.append(items)
        answer = self.choices.pop(0) if self.choices else []
        if answer == ["*"]:  # « tout cocher »
            return [key for key, _caption in items]
        return answer


@pytest.fixture
def dialogs() -> FakeDialogs:
    return FakeDialogs()


@pytest.fixture
def window(
    qtbot: object, paths: AppPaths, clock: FixedClock, dialogs: FakeDialogs
) -> Iterator[MainWindow]:
    win = build_window(paths, dialogs, clock)
    qtbot.addWidget(win)  # type: ignore[attr-defined]
    win.show()
    yield win
    win.app.wait()
    win.app.ctx.close()


@pytest.fixture
def animated(  # fenêtre avec les animations actives (2.0, 2.1)
    qtbot: object,
    paths: AppPaths,
    clock: FixedClock,
    dialogs: FakeDialogs,
    monkeypatch: pytest.MonkeyPatch,
) -> object:
    monkeypatch.setenv("MTLM_ANIMATIONS", "1")
    win = build_window(paths, dialogs, clock)
    qtbot.addWidget(win)  # type: ignore[attr-defined]
    win.show()
    yield win
    win.app.wait()
    win.app.ctx.close()
    fx.set_animations(False)
