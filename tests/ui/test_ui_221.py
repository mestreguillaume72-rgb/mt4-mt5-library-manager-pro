"""2.2.1 — mise à jour de la base après une nouvelle version : une fenêtre de progression
s'affiche pendant la sauvegarde de sécurité (l'icône ne rebondit plus sans rien montrer)."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

from mtlm.app.context import migration_pending, open_app
from mtlm.core.clock import FixedClock
from mtlm.core.paths import AppPaths
from mtlm.store.database import connect
from mtlm.store.migrations_engine import Migrator, packaged_migrations
from mtlm.ui.main import update_database_with_progress


def test_base_ancienne_mise_a_jour_avec_fenetre(
    qtbot: object, paths: AppPaths, clock: FixedClock
) -> None:
    assert not migration_pending(paths)  # aucune base : rien à mettre à jour
    paths.ensure()
    conn = connect(paths.database)
    Migrator(
        conn, clock=clock, app_version="2.1.0", migrations=packaged_migrations()[:-1]
    ).migrate()
    conn.close()
    assert migration_pending(paths)
    update_database_with_progress(QApplication.instance(), paths)
    assert not migration_pending(paths)
    assert list(paths.backups_dir.glob("*avant-migration*.sqlite"))  # sauvegarde faite
    with open_app(paths, clock) as ctx:
        tables = {r[0] for r in ctx.conn.execute("SELECT name FROM sqlite_master")}
    assert {"move_batch", "move_entry"} <= tables
