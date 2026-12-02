"""Calculs sur plusieurs cœurs du processeur (2.1).

Les calculs lourds et **purs** (lecture des sources MQ4/MQ5, classement des associations) sont
répartis entre plusieurs processus ; la base de données reste écrite par un seul, dans
l'ordre, exactement comme avant : le résultat est identique au calcul sur un seul cœur.

Sûreté :

* les processus sont démarrés en mode « spawn » partout (comme sur macOS), sans hériter de
  la base ouverte ni de l'interface ;
* si les processus ne peuvent pas démarrer, ou s'arrêtent en cours de route, le calcul
  continue sur un seul cœur, sans rien perdre (les blocs non rendus sont recalculés) ;
* les petits travaux restent sur un seul cœur (démarrer des processus coûterait plus cher) ;
* ``MTLM_PROCESSUS=1`` force le calcul sur un seul cœur.
"""

from __future__ import annotations

import logging
import multiprocessing
import os
from collections import deque
from collections.abc import Callable, Generator, Sequence
from concurrent.futures import Future, ProcessPoolExecutor
from typing import Any

log = logging.getLogger(__name__)

ENV_PROCESSES = "MTLM_PROCESSUS"
MAX_PROCESSES = 8


def process_count() -> int:
    """Processus de calcul : un par cœur, moins un laissé à l'interface (8 au plus)."""
    forced = os.environ.get(ENV_PROCESSES, "").strip()
    if forced.isdigit() and int(forced) >= 1:
        return min(MAX_PROCESSES, int(forced))
    return max(1, min(MAX_PROCESSES, (os.cpu_count() or 1) - 1))


def chunked[T](items: Sequence[T], size: int) -> list[Sequence[T]]:
    return [items[start : start + size] for start in range(0, len(items), size)]


def ordered_map[T, R](
    func: Callable[[Sequence[T]], R],
    chunks: Sequence[Sequence[T]],
    *,
    initializer: Callable[..., None] | None = None,
    initargs: tuple[Any, ...] = (),
    processes: int | None = None,
    minimum_chunks: int = 4,
) -> Generator[R]:
    """``func(bloc)`` pour chaque bloc, résultats rendus **dans l'ordre** des blocs.

    ``initializer(*initargs)`` prépare chaque processus (données partagées par tous les
    blocs). Le générateur peut être abandonné à tout moment (annulation) : les calculs
    restants sont alors abandonnés."""
    count = process_count() if processes is None else processes
    if count <= 1 or len(chunks) < minimum_chunks:
        yield from _serial(func, chunks, 0, initializer, initargs)
        return
    try:
        pool = ProcessPoolExecutor(
            max_workers=min(count, len(chunks)),
            mp_context=multiprocessing.get_context("spawn"),
            initializer=initializer,
            initargs=initargs,
        )
    except Exception as exc:  # pas de processus possible ici : un seul cœur
        log.warning("Calcul parallèle indisponible (%s) : un seul cœur", exc)
        yield from _serial(func, chunks, 0, initializer, initargs)
        return
    pending: deque[Future[R]] = deque()
    submitted = 0
    done = 0
    try:
        while done < len(chunks):
            try:
                while submitted < len(chunks) and len(pending) < 2 * count:
                    pending.append(pool.submit(func, chunks[submitted]))
                    submitted += 1
                result = pending.popleft().result()
            except Exception as exc:  # processus impossible ou arrêté : suite sur un seul cœur
                log.warning("Calcul parallèle interrompu (%s) : suite sur un seul cœur", exc)
                break
            done += 1
            yield result
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if done < len(chunks):
        yield from _serial(func, chunks, done, initializer, initargs)


def _serial[T, R](
    func: Callable[[Sequence[T]], R],
    chunks: Sequence[Sequence[T]],
    start: int,
    initializer: Callable[..., None] | None,
    initargs: tuple[Any, ...],
) -> Generator[R]:
    if start >= len(chunks):
        return
    if initializer is not None:
        initializer(*initargs)
    for chunk in chunks[start:]:
        yield func(chunk)


def _probe(numbers: Sequence[int]) -> tuple[int, int]:
    return os.getpid(), sum(numbers)


def self_test() -> str | None:
    """Vérifie que des processus de calcul démarrent vraiment (auto-diagnostic de
    l'application installée). Retourne ``None`` si tout va bien, sinon le problème."""
    if process_count() <= 1:
        return None  # un seul cœur : rien à vérifier
    chunks = [[1, 2], [3, 4], [5, 6], [7, 8]]
    try:
        pool = ProcessPoolExecutor(max_workers=2, mp_context=multiprocessing.get_context("spawn"))
        with pool:
            results = list(pool.map(_probe, chunks, timeout=120))
    except Exception as exc:
        return f"processus de calcul impossibles : {type(exc).__name__} : {exc}"
    if [total for _pid, total in results] != [3, 7, 11, 15]:
        return "processus de calcul : résultats inattendus"
    if any(pid == os.getpid() for pid, _total in results):
        return "processus de calcul : calcul fait dans le processus principal"
    return None
