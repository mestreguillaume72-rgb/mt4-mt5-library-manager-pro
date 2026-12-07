"""Listes d'identifiants de toute longueur dans une requête (2.6.1).

``id IN (?, ?, …)`` est limité par SQLite (32 766 valeurs, 999 sur les anciennes
versions) : « Isoler toutes les sources » échouait au-delà de 16 000 sources
(« too many SQL variables »). ``id IN (SELECT value FROM json_each(?))`` reçoit toute la
liste en un seul paramètre, sans limite ; même résultat, même ordre."""

from __future__ import annotations

import json
from collections.abc import Iterable

#: À placer après ``IN`` : ``f"WHERE id IN {IDS}"`` avec le paramètre :func:`id_list`.
IDS = "(SELECT value FROM json_each(?))"


def id_list(values: Iterable[int]) -> str:
    """Le paramètre de :data:`IDS` : la liste d'identifiants (entiers) en JSON."""
    return json.dumps([int(v) for v in values])
