"""Prix des robots et indicateurs, et valeur du stock (2.4.0).

Le prix vient **toujours de l'utilisateur** : il le lit lui-même (par exemple sur le Market
MQL5, ouvert dans son navigateur d'un clic) et le saisit. L'application ne va jamais sur
internet et n'invente aucun prix. Le prix est attaché à une **famille** (un outil avec ses
versions, copies et compilés) par son nom logique, qui reste le même d'une analyse à
l'autre : la valeur du stock est donc recalculée à chaque analyse, et une famille compte
une seule fois, quel que soit le nombre de ses copies.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field

from mtlm.audit.journal import ACTOR_USER, AuditJournal
from mtlm.core.clock import Clock, iso_utc
from mtlm.core.errors import MtlmError
from mtlm.core.i18n import tr
from mtlm.store.database import transaction

CURRENCIES = {"USD": "$", "EUR": "€", "GBP": "£", "CHF": "CHF"}
_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "us$": "USD", "usd": "USD", "eur": "EUR",
            "euro": "EUR", "euros": "EUR", "gbp": "GBP", "chf": "CHF", "dollar": "USD",
            "dollars": "USD"}  # fmt: skip
_AMOUNT = re.compile(r"^\s*([^\d\s]*)\s*(\d+(?:[.,]\d{1,2})?)\s*([^\d\s]*)\s*$")

#: Recherche du Market MQL5 (ouverte dans le navigateur, seulement sur clic).
MARKET_SEARCH = "https://www.mql5.com/en/search#!keyword={name}&module=mql5_module_market"


class PriceError(MtlmError):
    """Prix illisible ou famille inconnue."""


def parse_price(text: str) -> tuple[int, str]:
    """« 49 », « 49,90 € », « $120 », « 30 EUR » → (centimes, devise). Dollar par défaut
    (la devise du Market MQL5)."""
    match = _AMOUNT.match(text.replace(" ", " "))
    if match is None:
        raise PriceError(tr("Prix illisible : « {text} » (exemple : 49 ou 49,90 €)", text=text))
    before, amount, after = match.groups()
    unit = (before or after).lower()
    if unit and unit not in _SYMBOLS:
        raise PriceError(tr("Devise inconnue : « {unit} » ($, €, £ ou CHF)", unit=unit))
    cents = round(float(amount.replace(",", ".")) * 100)
    return cents, _SYMBOLS.get(unit, "USD")


def format_money(cents: int, currency: str) -> str:
    whole, rest = divmod(cents, 100)
    text = f"{whole:,}".replace(",", " ") + (f",{rest:02d}" if rest else "")
    symbol = CURRENCIES.get(currency, currency)
    return f"{symbol}{text}" if currency in ("USD", "GBP") else f"{text} {symbol}"


@dataclass(frozen=True)
class FamilyPrice:
    family_id: int
    display_name: str
    amount_cents: int
    currency: str
    source: str

    @property
    def text(self) -> str:
        return format_money(self.amount_cents, self.currency)


@dataclass
class StockValue:
    totals: dict[str, int] = field(default_factory=dict)  # devise → centimes
    priced: int = 0  # familles présentes avec un prix
    families: int = 0  # familles présentes en tout
    by_type: dict[str, dict[str, int]] = field(default_factory=dict)  # type → devise → centimes

    @property
    def text(self) -> str:
        if not self.totals:
            return "—"
        return " + ".join(format_money(v, c) for c, v in sorted(self.totals.items()))


class PriceService:
    def __init__(self, conn: sqlite3.Connection, clock: Clock, journal: AuditJournal) -> None:
        self._conn = conn
        self._clock = clock
        self._journal = journal

    def _family(self, family_id: int) -> tuple[str, str, str]:
        row = self._conn.execute(
            "SELECT logical_key, platform, display_name FROM file_family WHERE id = ?",
            (family_id,),
        ).fetchone()
        if row is None:
            raise PriceError(tr("Famille {family_id} inconnue", family_id=family_id))
        return str(row[0]), str(row[1]), str(row[2])

    def set_price(self, family_id: int, text: str, source: str = "") -> FamilyPrice:
        cents, currency = parse_price(text)
        key, platform, name = self._family(family_id)
        with transaction(self._conn):
            self._conn.execute(
                "INSERT INTO tool_price(logical_key, platform, display_name, amount_cents,"
                " currency, source, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(logical_key, platform) DO UPDATE SET display_name = excluded"
                ".display_name, amount_cents = excluded.amount_cents, currency ="
                " excluded.currency, source = excluded.source, updated_at = excluded.updated_at",
                (key, platform, name, cents, currency, source.strip(),
                 iso_utc(self._clock.now())),
            )  # fmt: skip
        self._journal.append(
            ACTOR_USER,
            "price.set",
            name,
            details={"famille": family_id, "centimes": cents, "devise": currency},
        )
        return FamilyPrice(family_id, name, cents, currency, source.strip())

    def clear_price(self, family_id: int) -> bool:
        key, platform, name = self._family(family_id)
        with transaction(self._conn):
            removed = self._conn.execute(
                "DELETE FROM tool_price WHERE logical_key = ? AND platform = ?", (key, platform)
            ).rowcount
        if removed:
            self._journal.append(ACTOR_USER, "price.clear", name, details={"famille": family_id})
        return bool(removed)

    def prices(self) -> dict[int, FamilyPrice]:
        """Prix de chaque famille actuelle (n° de famille → prix)."""
        return {
            int(r[0]): FamilyPrice(int(r[0]), str(r[1]), int(r[2]), str(r[3]), str(r[4]))
            for r in self._conn.execute(
                "SELECT f.id, f.display_name, p.amount_cents, p.currency, p.source"
                " FROM file_family f JOIN tool_price p ON p.logical_key = f.logical_key"
                " AND p.platform = f.platform"
            )
        }

    def stock_value(self) -> StockValue:
        """Valeur du stock : somme des prix des familles **encore présentes** (au moins un
        fichier en place), chaque famille une seule fois."""
        value = StockValue()
        # 2.6.0 : le type n'est cherché que pour les familles qui ont un prix (avant : pour
        # toutes, une demi-seconde sur 300 000 fichiers à chaque tableau de bord).
        value.families = int(
            self._conn.execute(
                "SELECT count(DISTINCT m.family_id) FROM family_member m"
                " JOIN file_record r ON r.id = m.file_id WHERE r.presence = 'present'"
            ).fetchone()[0]
        )
        rows = self._conn.execute(
            "SELECT p.amount_cents, p.currency, coalesce((SELECT a.detected_type"
            "  FROM family_member m JOIN file_analysis a ON a.file_id = m.file_id"
            "  WHERE m.family_id = f.id AND a.detected_type IN ('ea', 'indicator', 'script')"
            "  LIMIT 1), 'autre')"
            " FROM file_family f JOIN tool_price p ON p.logical_key = f.logical_key"
            " AND p.platform = f.platform WHERE EXISTS (SELECT 1 FROM family_member m"
            " JOIN file_record r ON r.id = m.file_id WHERE m.family_id = f.id"
            " AND r.presence = 'present')"
        )
        for cents, currency, kind in rows:
            value.priced += 1
            value.totals[currency] = value.totals.get(currency, 0) + int(cents)
            per = value.by_type.setdefault(str(kind), {})
            per[currency] = per.get(currency, 0) + int(cents)
        return value

    @staticmethod
    def market_url(name: str) -> str:
        """Adresse de recherche du Market MQL5 pour ce nom (seul le nom est transmis)."""
        clean = re.sub(r"[_\-.]+", " ", name).strip()
        safe = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
        encoded = "".join(
            chr(byte) if byte in safe else f"%{byte:02X}" for byte in clean.encode("utf-8")
        )
        return MARKET_SEARCH.format(name=encoded)
