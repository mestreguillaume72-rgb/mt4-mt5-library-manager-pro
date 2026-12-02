-- Migration 0012 — rapidité sur un grand disque (1.9.4) : index sur les colonnes qui
-- pointent vers une autre table. Sans eux, relancer l'analyse relisait toute la table des
-- preuves d'association pour chaque SET (des heures sur des centaines de milliers de
-- fichiers), et chaque suppression vérifiait des tables entières. Aucune donnée ne change.
CREATE INDEX IF NOT EXISTS idx_association_evidence_association
    ON association_evidence(association_id);
CREATE INDEX IF NOT EXISTS idx_file_analysis_content ON file_analysis(content_id);
CREATE INDEX IF NOT EXISTS idx_set_file_content ON set_file(content_id);
CREATE INDEX IF NOT EXISTS idx_archive_entry_content ON archive_entry(content_id);
CREATE INDEX IF NOT EXISTS idx_mql_include_content ON mql_include(content_id);
CREATE INDEX IF NOT EXISTS idx_mql_import_content ON mql_import(content_id);
CREATE INDEX IF NOT EXISTS idx_duplicate_group_reference ON duplicate_group(reference_file_id);
CREATE INDEX IF NOT EXISTS idx_organize_item_file ON organize_item(file_id);
CREATE INDEX IF NOT EXISTS idx_organize_item_collision ON organize_item(collision_of);
CREATE INDEX IF NOT EXISTS idx_archive_scan_content ON archive_scan(content_id);
CREATE INDEX IF NOT EXISTS idx_archive_extraction_archive ON archive_extraction(archive_file_id);
CREATE INDEX IF NOT EXISTS idx_deletion_keeper ON deletion_record(keeper_file_id);
CREATE INDEX IF NOT EXISTS idx_scan_error_job ON scan_error(job_id);
CREATE INDEX IF NOT EXISTS idx_scan_error_root ON scan_error(root_id);
