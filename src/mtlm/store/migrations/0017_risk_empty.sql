-- Migration 0017 (2.7.0) : les fichiers à risque sont recherchés pendant l'analyse et gardés
-- (avant : seulement sur demande, et perdus à la fermeture de l'écran). Aucune donnée existante
-- n'est modifiée.
CREATE TABLE risk_finding (
    file_id     INTEGER PRIMARY KEY REFERENCES file_record(id) ON DELETE CASCADE,
    level       TEXT    NOT NULL,
    reasons     TEXT    NOT NULL
);
CREATE TABLE risk_scan (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    scanned_at  TEXT    NOT NULL,
    files_read  INTEGER NOT NULL DEFAULT 0
);
