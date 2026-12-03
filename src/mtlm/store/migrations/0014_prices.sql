-- Migration 0014 — prix des robots et indicateurs (2.4, demande du propriétaire).
-- Le prix est saisi par l'utilisateur (jamais deviné ni cherché sur internet en cachette).
-- Il est attaché au nom logique de la famille, qui reste le même d'une analyse à l'autre.
CREATE TABLE tool_price (
    logical_key   TEXT    NOT NULL,
    platform      TEXT    NOT NULL,
    display_name  TEXT    NOT NULL,
    amount_cents  INTEGER NOT NULL CHECK (amount_cents >= 0),
    currency      TEXT    NOT NULL CHECK (currency IN ('USD', 'EUR', 'GBP', 'CHF')),
    source        TEXT    NOT NULL DEFAULT '',
    updated_at    TEXT    NOT NULL,
    PRIMARY KEY (logical_key, platform)
) STRICT;
