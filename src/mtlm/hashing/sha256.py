"""Calcul d'empreinte SHA-256 en flux avec protocole de **stabilité** (F2, F7).

Une empreinte n'est déclarée valide que si le fichier n'a pas changé pendant la lecture :
taille, date de modification, inode et périphérique sont identiques avant et après lecture,
sur le descripteur ouvert **et** sur le chemin (détecte un remplacement du fichier), et le
nombre d'octets lus correspond à la taille. Sinon : :class:`UnstableFileError`.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass

from mtlm.fs.reader import DEFAULT_CHUNK, FileIdentity, ReadOnlyFile, path_identity


class UnstableFileError(Exception):
    """Le fichier a changé pendant ou depuis sa lecture : empreinte non fiable."""


@dataclass(frozen=True)
class HashResult:
    sha256: bytes
    size: int
    identity: FileIdentity
    #: 2.7.4 : avec ``compare_to``, vrai si l'autre fichier a exactement les mêmes octets.
    same_as_other: bool | None = None


def hash_file(
    path: bytes,
    *,
    expected: FileIdentity | None = None,
    chunk_size: int = DEFAULT_CHUNK,
    on_chunk: Callable[[int], None] | None = None,
    compare_to: bytes | None = None,
) -> HashResult:
    """Calcule le SHA-256 de ``path`` en lecture seule.

    ``expected`` : identité relevée lors de l'inventaire ; si le fichier a changé depuis,
    l'empreinte est refusée (il faut ré-inventorier). ``on_chunk`` est appelé après chaque
    bloc avec le nombre d'octets lus (progression, pause, annulation).

    ``compare_to`` (2.7.4) : un autre fichier comparé **octet par octet dans la même
    lecture** (une seule lecture au lieu de deux, précieux sur un disque dur) ; résultat dans
    ``same_as_other``. Si l'autre est illisible, ``same_as_other`` est faux.
    """
    # Chemin comparé au chemin (inventaire → maintenant → après lecture), fichier ouvert
    # comparé au fichier ouvert ; entre les deux, seulement taille et date (voir
    # FileIdentity.same_content_state : numéros de fichier instables sur exFAT/NTFS).
    path_before = path_identity(path)
    if expected is not None and not path_before.same_file(expected):
        raise UnstableFileError("modifié depuis l'inventaire : relancez l'inventaire")
    with ReadOnlyFile(path) as handle:
        before = handle.opened_identity
        if not before.same_content_state(path_before):
            raise UnstableFileError("modifié depuis l'inventaire : relancez l'inventaire")
        digest = hashlib.sha256()
        total = 0
        other = _open_other(compare_to, before.size) if compare_to is not None else None
        same = other is not None
        try:
            for chunk in handle.chunks(chunk_size):
                digest.update(chunk)
                total += len(chunk)
                if same and other is not None:
                    try:
                        same = _read_exactly(other, len(chunk)) == chunk
                    except OSError:
                        same = False
                if on_chunk is not None:
                    on_chunk(len(chunk))
            if same and other is not None:
                try:
                    same = not _read_exactly(other, 1)  # l'autre n'est pas plus long
                except OSError:
                    same = False
        finally:
            if other is not None:
                other.close()
        after_fd = handle.current_identity()
    after_path = path_identity(path)
    if before != after_fd or after_path != path_before or total != before.size:
        raise UnstableFileError("modifié pendant la lecture : empreinte non fiable")
    return HashResult(digest.digest(), total, path_before, same if compare_to is not None else None)


def _open_other(path: bytes, size: int) -> ReadOnlyFile | None:
    try:
        other = ReadOnlyFile(path)
    except OSError:
        return None
    if other.opened_identity.size != size:
        other.close()
        return None
    return other


def _read_exactly(handle: ReadOnlyFile, size: int) -> bytes:
    parts = []
    while size > 0:
        part = handle.read(size)
        if not part:
            break
        parts.append(part)
        size -= len(part)
    return b"".join(parts)
