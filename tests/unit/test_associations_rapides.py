"""1.9.4 — associations rapides sur un grand disque : mêmes résultats, sans tout comparer."""

from __future__ import annotations

import random

from mtlm.matching import associations as assoc
from mtlm.matching.associations import (
    DIR_CANDIDATES_MAX,
    CandidateIndex,
    RobotInfo,
    SetInfo,
    enrich_inputs,
    identity_of,
    rank_candidates,
    score_pair,
)

PARAMS = [f"p{i}" for i in range(15)]
NAMES = ["Gold", "GoldPro", "Scalper", "Scalp", "Grid", "Night", "ab", "GoldScalper v2"]
DIRS = ["a", "a/b", "a/b/c", "a/b/c/d", "c", ""]


def _full_ranking(set_info: SetInfo, robots: list[RobotInfo]) -> list[tuple[int, float, str]]:
    """Ancien calcul : chaque robot est noté, puis classement et ambiguïté."""
    kept = sorted(
        (c for c in (score_pair(r, set_info) for r in robots) if c.level != "none"),
        key=lambda c: (-c.score, c.robot.file_id),
    )
    if len(kept) >= 2:
        best = kept[0]
        rivals = [
            c
            for c in kept[1:]
            if identity_of(c.robot) != identity_of(best.robot)
            and best.score - c.score <= assoc.AMBIGUITY_GAP
            and c.score >= 50
        ]
        if rivals:
            for c in [best, *rivals]:
                if c.level == "forte":
                    c.level = "moyenne"
    return [(c.robot.file_id, c.score, c.level) for c in kept[:5]]


def _random_robot(rng: random.Random, file_id: int) -> RobotInfo:
    source = rng.random() < 0.6
    inputs = (
        {
            p: (rng.choice(["int", "double", "bool", "string"]), rng.choice(["1", "0.5", None]))
            for p in rng.sample(PARAMS, rng.randint(0, 10))
        }
        if source
        else {}
    )
    return RobotInfo(
        file_id,
        rng.choice(NAMES) + (".mq4" if source else ".ex4"),
        rng.choice(DIRS),
        rng.choice([1, 2]),
        rng.choice(["mt4", "mt5", "unknown"]),
        None,
        source,
        inputs,
        rng.choice([None, (1, 3), (2, 3)]),
        rng.choice(["source", "set_range"]),
    )


def test_classement_accelere_identique_au_calcul_complet() -> None:
    rng = random.Random(2026)
    for _ in range(1500):
        robots = [_random_robot(rng, i + 1) for i in range(rng.randint(1, 25))]
        params: dict[str, tuple[str, str | None, str]] = {
            p: (v, v, "x")
            for p in rng.sample(PARAMS, rng.randint(0, 10))
            for v in [rng.choice(["1", "0.5", "true", "x"])]
        }
        set_info = SetInfo(
            999,
            rng.choice(NAMES) + ".set",
            rng.choice(DIRS),
            rng.choice([1, 2]),
            rng.choice(["mt4", "mt5", "unknown"]),
            params,
            rng.choice([None, "Gold", "Scalp", "zz"]),
            rng.choice([None, (1, 3), (2, 3)]),
        )
        fast = [(c.robot.file_id, c.score, c.level) for c in rank_candidates(set_info, robots)]
        assert fast == _full_ranking(set_info, robots)


def test_parametres_tres_courants_ne_servent_pas_a_trouver_les_candidats() -> None:
    common = {"Lots": ("double", "0.1"), "MagicNumber": ("int", "1"), "StopLoss": ("int", "3")}
    robots = [
        RobotInfo(i, f"Robot{i}.mq4", f"R/{i}", 1, "mt4", i, True, dict(common))
        for i in range(1, 400)
    ]
    own = {"GoldFactor": ("double", "2"), "GoldMode": ("int", "1"), "GoldHour": ("int", "9")}
    robots.append(RobotInfo(500, "Or.mq4", "R/or", 1, "mt4", 500, True, {**common, **own}))
    set_info = SetInfo(
        900,
        "preset.set",
        "Presets",
        1,
        "mt4",
        {k: (v[1] or "", v[1], "x") for k, v in {**common, **own}.items()},
    )
    index = CandidateIndex(robots)
    found = index.candidates(set_info)
    assert [r.file_id for r in found] == [500]  # pas les 399 robots qui n'ont que « Lots »…
    assert index.rank(set_info)[0].robot.file_id == 500


def test_grand_dossier_n_ajoute_pas_tous_ses_robots() -> None:
    robots = [
        RobotInfo(i, f"Robot{i}.ex4", "MQL4/Experts", 1, "mt4", None, False, {})
        for i in range(1, DIR_CANDIDATES_MAX + 2)
    ]
    set_info = SetInfo(900, "Robot7.set", "MQL4/Experts", 1, "mt4", {"x": ("1", "1", "int")})
    found = {r.file_id for r in CandidateIndex(robots).candidates(set_info)}
    assert 7 in found  # trouvé par son nom
    assert len(found) < 5
    small = robots[:3]
    assert {r.file_id for r in CandidateIndex(small).candidates(set_info)} == {1, 2, 3}


def _old_enrich(robots: list[RobotInfo], sets: list[SetInfo]) -> list[RobotInfo]:
    """Ancien calcul (chaque robot parcourait tous les SET)."""
    from dataclasses import replace

    from mtlm.matching.names import logical_key

    sources = {identity_of(r) for r in robots if r.has_source and r.inputs}
    by_dir: dict[tuple[int, str], set[str]] = {}
    for r in robots:
        by_dir.setdefault((r.root_id, r.directory), set()).add(logical_key(r.name))
    result = []
    for r in robots:
        if r.inputs or identity_of(r) in sources:
            result.append(r)
            continue
        alone = by_dir.get((r.root_id, r.directory), set()) == {logical_key(r.name)}
        names: dict[str, tuple[str, str | None]] = {}
        for s in sets:
            if s.root_id != r.root_id or not s.params:
                continue
            inside = s.directory == r.directory or (
                s.directory.startswith(r.directory + "/")
                and s.directory.count("/") - r.directory.count("/") <= 2
            )
            if not inside or not r.directory:
                continue
            if alone or assoc.name_similarity(r.name, s.name) >= 1.0:
                for p in s.params:
                    names.setdefault(p, ("", None))
        result.append(replace(r, inputs=names, inputs_origin="set_range") if len(names) >= 3 else r)
    return result


def test_parametres_empruntes_aux_set_identiques_a_l_ancien_calcul() -> None:
    rng = random.Random(7)
    names = ["Gold", "GoldPro", "Gold_v2", "Scalp", "Scalper", "Grid", "g", "GoldScalper"]
    for _ in range(1500):
        robots = [
            RobotInfo(
                i,
                rng.choice(names) + rng.choice([".ex4", ".mq4"]),
                rng.choice([*DIRS, "a/x", "b"]),
                rng.choice([1, 2]),
                "mt4",
                None,
                (src := rng.random() < 0.3),
                {"x": ("int", "1")} if src and rng.random() < 0.7 else {},
            )
            for i in range(rng.randint(1, 12))
        ]
        sets = [
            SetInfo(
                100 + i,
                rng.choice(names) + rng.choice(["", "1"]) + ".set",
                rng.choice([*DIRS, "a/x", "b"]),
                rng.choice([1, 2]),
                "mt4",
                {f"p{k}": ("1", "1", "int") for k in rng.sample(range(8), rng.randint(0, 6))},
            )
            for i in range(rng.randint(0, 15))
        ]
        assert enrich_inputs(robots, sets) == _old_enrich(robots, sets)
