"""2.1 — calculs sur plusieurs cœurs : mêmes résultats, dans l'ordre, repli sur un cœur."""

from __future__ import annotations

import os
import random
from collections.abc import Sequence

import pytest

from mtlm.core import parallel
from mtlm.core.parallel import chunked, ordered_map, process_count, self_test
from mtlm.matching.associations import CandidateIndex, RobotInfo, SetInfo, rank_all


def _square_with_pid(numbers: Sequence[int]) -> tuple[int, list[int]]:
    return os.getpid(), [n * n for n in numbers]


def _fails(numbers: Sequence[int]) -> int:
    raise ValueError(f"bloc refusé : {list(numbers)}")


def test_resultats_dans_l_ordre_et_vraiment_en_parallele() -> None:
    chunks = chunked(list(range(100)), 7)
    parallel_results = list(ordered_map(_square_with_pid, chunks, processes=2))
    serial_results = list(ordered_map(_square_with_pid, chunks, processes=1))
    assert [r for _pid, r in parallel_results] == [r for _pid, r in serial_results]
    assert [r for _pid, r in serial_results] == [[n * n for n in c] for c in chunks]
    assert all(pid != os.getpid() for pid, _r in parallel_results)
    assert all(pid == os.getpid() for pid, _r in serial_results)


def test_petit_travail_reste_sur_un_coeur() -> None:
    results = list(ordered_map(_square_with_pid, chunked([1, 2, 3], 1), processes=4))
    assert all(pid == os.getpid() for pid, _r in results)


def test_une_erreur_de_calcul_n_est_pas_cachee() -> None:
    with pytest.raises(ValueError, match="bloc refusé"):
        list(ordered_map(_fails, chunked(list(range(40)), 5), processes=2))


def test_nombre_de_processus(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(parallel.ENV_PROCESSES, "1")
    assert process_count() == 1
    monkeypatch.setenv(parallel.ENV_PROCESSES, "50")
    assert process_count() == parallel.MAX_PROCESSES
    monkeypatch.delenv(parallel.ENV_PROCESSES)
    assert 1 <= process_count() <= parallel.MAX_PROCESSES


def test_auto_diagnostic_des_processus(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(parallel.ENV_PROCESSES, "2")
    assert self_test() is None


def test_classement_parallele_identique() -> None:
    rng = random.Random(21)
    params = [f"p{i}" for i in range(12)]
    robots = [
        RobotInfo(
            i,
            rng.choice(["Gold", "GoldPro", "Scalp", "Night"]) + ".mq4",
            rng.choice(["a", "a/b", "c"]),
            1,
            "mt4",
            i,
            True,
            {p: ("double", "1.5") for p in rng.sample(params, rng.randint(1, 8))},
        )
        for i in range(1, 300)
    ]
    sets = [
        SetInfo(
            1000 + i,
            rng.choice(["Gold", "gold_eur", "Scalp1", "x"]) + ".set",
            rng.choice(["a", "c", "d"]),
            1,
            "mt4",
            {p: ("2", "2.0", "double") for p in rng.sample(params, rng.randint(1, 6))},
        )
        for i in range(1200)
    ]
    index = CandidateIndex(robots)
    expected = [
        [(c.robot.file_id, c.score, c.level, c.evidence) for c in index.rank(s)] for s in sets
    ]
    got = [
        [(c.robot.file_id, c.score, c.level, c.evidence) for c in ranked]
        for _block, block_ranked in rank_all(sets, robots, processes=2)
        for ranked in block_ranked
    ]
    assert got == expected
