"""Déplacement d'un fichier, sans jamais écraser (2.2, « Ranger avec le robot »).

* même disque : simple renommage (le contenu n'est ni lu ni réécrit) ;
* autre disque : copie vérifiée par empreinte (:func:`copy_verified`), puis l'original va
  **à la Corbeille** — jamais supprimé définitivement. Si la Corbeille refuse, la copie est
  retirée et le fichier reste à sa place.
"""

from __future__ import annotations

import contextlib
import os

from mtlm.core.errors import MtlmError
from mtlm.transfer.copy import copy_verified
from mtlm.transfer.trash import TrashBackend, TrashError


class MoveFileError(MtlmError):
    """Déplacement refusé (rien n'a bougé)."""


def same_device(path: bytes, folder: bytes) -> bool:
    """Même disque : un simple renommage suffit."""
    return os.stat(path).st_dev == os.stat(folder).st_dev


def make_folder(path: bytes) -> bool:
    """Crée le dossier s'il n'existe pas. Retourne ``True`` s'il a été créé."""
    if os.path.isdir(path):
        return False
    os.makedirs(path)
    return True


def remove_empty_folder(path: bytes) -> bool:
    """Retire le dossier **seulement s'il est vide**."""
    with contextlib.suppress(OSError):
        os.rmdir(path)
        return True
    return False


def move_file(
    source: bytes,
    target: bytes,
    *,
    sha256: bytes | None,
    trash: TrashBackend | None,
) -> tuple[str, bytes | None]:
    """Déplace ``source`` vers ``target`` (qui ne doit pas exister). Retourne la méthode
    (« rename » ou « copy_trash ») et l'emplacement de l'original à la Corbeille."""
    if os.path.lexists(target):
        raise MoveFileError("un fichier du même nom est déjà à l'arrivée : rien n'est écrasé")
    folder = os.path.dirname(target)
    os.makedirs(folder, exist_ok=True)
    if same_device(source, folder):
        os.rename(source, target)
        return "rename", None
    if sha256 is None:
        raise MoveFileError("empreinte inconnue : relancez l'analyse")
    if trash is None:
        raise MoveFileError("Corbeille indisponible : déplacement vers un autre disque refusé")
    copy_verified(source, target, expected_sha256=sha256)
    try:
        trashed = trash(source)
    except (TrashError, OSError):
        os.unlink(target)  # la copie est retirée : le fichier reste à sa place d'origine
        raise
    return "copy_trash", trashed
