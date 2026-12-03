-- Migration 0015 — « Rassembler dans un nouveau dossier » depuis Explorer (2.5, demande du
-- propriétaire). Les rassemblements utilisent le même registre que le rangement des SET
-- (d'où, vers où, comment), donc ils s'annulent de la même façon ; ``kind`` les distingue.
ALTER TABLE move_batch ADD COLUMN kind TEXT NOT NULL DEFAULT 'sets'
    CHECK (kind IN ('sets', 'gather'));
