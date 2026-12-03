"""2.4 — prix saisis par l'utilisateur et valeur du stock (aucune recherche sur internet)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from mtlm.app.context import AppContext, open_app
from mtlm.app.families import FamilyService
from mtlm.app.prices import PriceError, PriceService, format_money, parse_price
from mtlm.core.clock import FixedClock
from mtlm.core.paths import AppPaths
from tests.integration.test_folder_dups import build
from tests.integration.test_quarantine_organize import analyse


@pytest.fixture
def ctx(paths: AppPaths, clock: FixedClock) -> Iterator[AppContext]:
    with open_app(paths, clock) as context:
        yield context


def test_lecture_des_prix() -> None:
    assert parse_price("49") == (4900, "USD")
    assert parse_price("49,90 €") == (4990, "EUR")
    assert parse_price("$120") == (12000, "USD")
    assert parse_price(" 30 eur ") == (3000, "EUR")
    for wrong in ("", "abc", "12 yen", "1.2.3"):
        with pytest.raises(PriceError):
            parse_price(wrong)
    assert format_money(12345600, "USD") == "$123 456"
    assert format_money(4990, "EUR") == "49,90 €"
    url = PriceService.market_url("Gold_Scalper-v2")
    assert url.startswith("https://www.mql5.com/") and "Gold%20Scalper%20v2" in url


def test_valeur_du_stock_une_fois_par_outil(tmp_path: Path, ctx: AppContext) -> None:
    lib = tmp_path / "lib"
    build(lib)  # le même robot Gold en 4 copies
    analyse(ctx, lib)
    prices = PriceService(ctx.conn, ctx.clock, ctx.journal)
    assert prices.stock_value().priced == 0 and prices.stock_value().text == "—"
    gold = ctx.conn.execute(
        "SELECT id FROM file_family WHERE display_name LIKE '%Gold%'"
    ).fetchone()[0]
    prices.set_price(int(gold), "199")
    value = prices.stock_value()
    assert value.totals == {"USD": 19900}  # une seule fois, malgré les 4 copies
    assert value.priced == 1 and value.families >= 1
    assert value.by_type.get("ea") == {"USD": 19900}
    # le prix est gardé quand les familles sont recalculées (nouvelle analyse)
    FamilyService(ctx.conn, ctx.clock, ctx.journal).rebuild()
    assert prices.stock_value().totals == {"USD": 19900}
    new_gold = ctx.conn.execute(
        "SELECT id FROM file_family WHERE display_name LIKE '%Gold%'"
    ).fetchone()[0]
    assert prices.prices()[int(new_gold)].text == "$199"
    # outil disparu de la bibliothèque : il ne compte plus
    ctx.conn.execute("UPDATE file_record SET presence = 'missing'")
    assert prices.stock_value().totals == {}
    ctx.conn.execute("UPDATE file_record SET presence = 'present'")
    assert prices.clear_price(int(new_gold))
    assert prices.stock_value().priced == 0
