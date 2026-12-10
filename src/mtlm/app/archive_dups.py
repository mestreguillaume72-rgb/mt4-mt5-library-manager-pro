"""Archives en double (2.7.3).

Trois cas, distingués et jamais mélangés :

* **identiques** : même empreinte SHA-256, octet pour octet la même archive ;
* **même contenu** : octets différents (recompressée, autre nom, autre format) mais
  exactement les mêmes fichiers à l'intérieur (mêmes empreintes) ;
* **contenue dans une autre** : chaque fichier de l'archive se trouve aussi dans une
  archive plus grande.

Pour les deux derniers cas, seules les archives entièrement lues (sans mot de passe, sans
fichier illisible) sont comparées. Rien n'est jamais extrait ni exécuté. Une archive gardée
est choisie dans chaque groupe ; la Corbeille ne touche que les autres, après avoir relu
l'empreinte de l'archive gardée.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field

from mtlm.app.deletion import DeletionService
from mtlm.audit.journal import AuditJournal
from mtlm.core.clock import Clock
from mtlm.core.i18n import tr
from mtlm.store.database import file_action_writes
from mtlm.transfer.trash import TrashBackend

KINDS = ("identique", "meme_contenu", "incluse")
KIND_LABELS = {
    "identique": "Identiques (même empreinte)",
    "meme_contenu": "Même contenu (fichiers identiques à l'intérieur)",
    "incluse": "Contenue dans une archive plus grande",
}


@dataclass(frozen=True)
class ArchiveInfo:
    file_id: int
    rel_path: str
    size: int
    files: int


@dataclass
class ArchiveDupGroup:
    kind: str
    keeper: ArchiveInfo
    copies: list[ArchiveInfo] = field(default_factory=list)

    @property
    def reclaim(self) -> int:
        return sum(c.size for c in self.copies)


@dataclass
class ArchiveDupResult:
    trashed: int = 0
    trashed_bytes: int = 0
    refused: list[tuple[int, str]] = field(default_factory=list)


def _rank(info: ArchiveInfo) -> tuple[int, int, str]:
    """Archive gardée : la plus courte en chemin (souvent l'original), puis la plus ancienne."""
    return (info.rel_path.count("/"), len(info.rel_path), info.rel_path)


class ArchiveDuplicateService:
    def __init__(self, conn: sqlite3.Connection, clock: Clock, journal: AuditJournal) -> None:
        self._conn = conn
        self._clock = clock
        self._journal = journal

    def _archives(self) -> tuple[dict[int, ArchiveInfo], dict[int, int], dict[int, list[int]]]:
        infos: dict[int, ArchiveInfo] = {}
        sha: dict[int, int] = {}
        readable: set[int] = set()
        for file_id, rel, size, content_id, status, bad in self._conn.execute(
            "SELECT f.id, f.rel_path, f.size, f.content_id, a.status,"
            " (SELECT count(*) FROM archive_entry e WHERE e.archive_file_id = f.id"
            "  AND e.is_dir = 0 AND e.depth = 1 AND (e.status <> 'inspected'"
            "  OR e.is_encrypted = 1 OR e.content_id IS NULL))"
            " FROM archive_scan a JOIN file_record f ON f.id = a.file_id"
            " JOIN source_root s ON s.id = f.root_id"
            " WHERE f.presence = 'present' AND f.in_quarantine = 0 AND s.status = 'ok'"
        ):
            infos[int(file_id)] = ArchiveInfo(int(file_id), rel, int(size or 0), 0)
            if content_id is not None:
                sha[int(file_id)] = int(content_id)
            if status == "ok" and not bad:
                readable.add(int(file_id))
        contents: dict[int, list[int]] = defaultdict(list)
        for archive_id, content_id in self._conn.execute(
            "SELECT e.archive_file_id, e.content_id FROM archive_entry e"
            " WHERE e.is_dir = 0 AND e.depth = 1 AND e.status = 'inspected'"
            " AND e.content_id IS NOT NULL"
        ):
            if int(archive_id) in readable:
                contents[int(archive_id)].append(int(content_id))
        for archive_id, items in contents.items():
            old = infos[archive_id]
            infos[archive_id] = ArchiveInfo(old.file_id, old.rel_path, old.size, len(items))
        return infos, sha, {k: sorted(v) for k, v in contents.items() if v}

    def groups(self) -> list[ArchiveDupGroup]:
        infos, sha, contents = self._archives()
        result: list[ArchiveDupGroup] = []
        # 1. identiques (même empreinte)
        by_sha: dict[int, list[int]] = defaultdict(list)
        for archive_id, content_id in sha.items():
            by_sha[content_id].append(archive_id)
        representatives: set[int] = set(infos)
        for members in by_sha.values():
            if len(members) < 2:
                continue
            ordered = sorted((infos[m] for m in members), key=_rank)
            result.append(ArchiveDupGroup("identique", ordered[0], ordered[1:]))
            representatives -= {c.file_id for c in ordered[1:]}
        # 2. même contenu (octets différents, fichiers identiques)
        by_signature: dict[tuple[int, ...], list[int]] = defaultdict(list)
        for archive_id in representatives:
            if archive_id in contents:
                by_signature[tuple(contents[archive_id])].append(archive_id)
        for members in by_signature.values():
            if len(members) < 2:
                continue
            ordered = sorted((infos[m] for m in members), key=_rank)
            result.append(ArchiveDupGroup("meme_contenu", ordered[0], ordered[1:]))
            representatives -= {c.file_id for c in ordered[1:]}
        # 3. contenue dans une archive plus grande
        sets = {a: frozenset(contents[a]) for a in representatives if a in contents}
        holders: dict[int, set[int]] = defaultdict(set)
        for archive_id, items in sets.items():
            for content_id in items:
                holders[content_id].add(archive_id)
        included: dict[int, list[ArchiveInfo]] = defaultdict(list)
        for archive_id, items in sets.items():
            candidates: set[int] | None = None
            for content_id in sorted(items, key=lambda c: len(holders[c])):
                found = holders[content_id] - {archive_id}
                candidates = found if candidates is None else candidates & found
                if not candidates:
                    break
            bigger = [b for b in candidates or () if len(sets[b]) > len(items)]
            if bigger:
                keeper = max(bigger, key=lambda b: (len(sets[b]), -_rank(infos[b])[0]))
                included[keeper].append(infos[archive_id])
        for keeper, copies in included.items():
            result.append(ArchiveDupGroup("incluse", infos[keeper], sorted(copies, key=_rank)))
        order = {k: i for i, k in enumerate(KINDS)}
        result.sort(key=lambda g: (order[g.kind], -g.reclaim, g.keeper.rel_path))
        return result

    def trash(self, archive_ids: list[int], backend: TrashBackend | None) -> ArchiveDupResult:
        with file_action_writes(self._conn):
            return self._trash_now(archive_ids, backend)

    def _trash_now(self, archive_ids: list[int], backend: TrashBackend | None) -> ArchiveDupResult:
        """Corbeille des archives choisies **qui sont des copies** (jamais l'archive gardée
        de leur groupe). Les identiques partent après comparaison octet par octet ; les
        autres seulement si l'archive gardée est encore là et inchangée."""
        result = ArchiveDupResult()
        if backend is None:
            result.refused = [
                (a, tr("La mise à la Corbeille n'est disponible que sur Mac et Windows."))
                for a in archive_ids
            ]
            return result
        deletion = DeletionService(self._conn, self._clock, self._journal, backend)
        role: dict[int, tuple[str, ArchiveInfo, int]] = {}
        for group in self.groups():
            for copy in group.copies:
                role.setdefault(copy.file_id, (group.kind, group.keeper, copy.size))
        wanted = list(dict.fromkeys(archive_ids))
        order = {k: i for i, k in enumerate(KINDS)}
        # Les identiques d'abord : leur archive gardée est encore sur le disque.
        wanted.sort(key=lambda a: order[role[a][0]] if a in role else -1)
        for archive_id in wanted:
            if archive_id not in role:
                result.refused.append(
                    (archive_id, tr("archive gardée de son groupe, ou plus en double"))
                )
                continue
            kind, keeper, size = role[archive_id]
            if kind == "identique":
                done = deletion.trash([archive_id], "archives")
                if done.trashed:
                    result.trashed += 1
                    result.trashed_bytes += size
                else:
                    result.refused.extend(done.refused)
                continue
            keeper_path = deletion.verified_path(keeper.file_id)
            if keeper_path is None:
                result.refused.append(
                    (archive_id, tr("l'archive gardée a changé ou n'est plus là"))
                )
                continue
            if deletion.trash_verified(archive_id, "archives", "fichier", keeper_path):
                result.trashed += 1
                result.trashed_bytes += size
            else:
                result.refused.append(
                    (archive_id, tr("archive modifiée, absente ou Corbeille refusée"))
                )
        return result
