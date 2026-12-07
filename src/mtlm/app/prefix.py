"""Recherche « fichiers sous ce dossier » rapide sur une très grande bibliothèque (2.6.1).

``rel_path >= 'Gold/' AND rel_path < 'Gold0'`` désigne exactement les chemins qui
commencent par ``Gold/`` (comparaison octet par octet de SQLite = ordre des caractères ;
« 0 » suit « / »), et se lit dans l'index ``idx_file_root_path`` au lieu de toute la liste
des fichiers comme ``substr(rel_path, 1, n) = 'Gold/'``."""

from __future__ import annotations


def under(column: str = "rel_path") -> str:
    """Condition SQL : ``column`` commence par le préfixe donné par :func:`bounds`."""
    return f"({column} >= ? AND {column} < ?)"


def bounds(prefix: str) -> tuple[str, str]:
    """Bornes de :func:`under` pour ``prefix`` (non vide)."""
    if not prefix:
        raise ValueError("préfixe vide")
    return prefix, prefix[:-1] + chr(ord(prefix[-1]) + 1)
