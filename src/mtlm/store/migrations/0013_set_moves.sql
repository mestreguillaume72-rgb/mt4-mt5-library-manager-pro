-- Migration 0013 — ranger un SET avec son robot en le DÉPLAÇANT (2.2, demande du
-- propriétaire). Chaque déplacement est noté pour pouvoir être annulé : d'où, vers où,
-- comment (renommage sur le même disque, ou copie vérifiée puis original à la Corbeille).
CREATE TABLE move_batch (
    id              INTEGER PRIMARY KEY,
    created_at      TEXT    NOT NULL,
    robot_file_id   INTEGER NOT NULL REFERENCES file_record(id),
    mode            TEXT    NOT NULL CHECK (mode IN ('robot_folder', 'new_folder')),
    folder          TEXT    NOT NULL,
    created_dir     BLOB,
    undone_at       TEXT
) STRICT;
CREATE TABLE move_entry (
    id              INTEGER PRIMARY KEY,
    batch_id        INTEGER NOT NULL REFERENCES move_batch(id),
    file_id         INTEGER NOT NULL REFERENCES file_record(id),
    from_root       INTEGER NOT NULL REFERENCES source_root(id),
    from_rel        TEXT    NOT NULL,
    from_rel_bytes  BLOB    NOT NULL,
    to_root         INTEGER NOT NULL REFERENCES source_root(id),
    to_rel          TEXT    NOT NULL,
    to_rel_bytes    BLOB    NOT NULL,
    method          TEXT    NOT NULL CHECK (method IN ('rename', 'copy_trash')),
    trashed_path    BLOB,
    state           TEXT    NOT NULL CHECK (state IN ('moved', 'undone')),
    moved_at        TEXT    NOT NULL
) STRICT;
CREATE INDEX idx_move_entry_batch ON move_entry(batch_id);
CREATE INDEX idx_move_entry_file ON move_entry(file_id);
CREATE INDEX idx_move_batch_robot ON move_batch(robot_file_id);
