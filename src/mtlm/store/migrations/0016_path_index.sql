-- Migration 0016 — très grande bibliothèque (2.6.1) : index sur le chemin des fichiers. Les
-- recherches « fichiers de ce dossier » (dossier propre d'un outil, rassembler, dossiers en
-- double) lisaient toute la liste des fichiers à chaque dossier ; avec l'index, seulement
-- les fichiers du dossier. Aucune donnée n'est modifiée.
CREATE INDEX idx_file_root_path ON file_record(root_id, rel_path);
