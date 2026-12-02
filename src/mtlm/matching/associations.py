"""Moteur d'association robot ↔ SET : score pondéré **explicable** (F5, D-009).

Chaque critère produit une preuve « pour », « contre » ou « incertitude » avec sa valeur et
son poids. Le score (0–100) est la somme pondérée ; le niveau en découle avec des règles dures :

* « forte » exige ≥ 75 **et** une preuve paramétrique (≥ 80 % des paramètres du SET existent
  dans le robot) ;
* un robot sans source lisible (EX4/EX5 seul) est plafonné à « à vérifier » : ses paramètres
  ne sont pas accessibles ;
* deux robots distincts presque aussi plausibles ⇒ ambiguïté : niveau plafonné à « moyenne » ;
* aucune association n'est jamais validée sans action de l'utilisateur.

Pondérations : couverture des noms de paramètres 40, compatibilité des types 15,
valeurs par défaut 5, similarité des noms de fichiers 20, emplacement 10, plateforme 10,
pénalité paramètres inconnus du robot jusqu'à −20.

Version 2 (1.3.0), indices « faits pour aller ensemble » :

* le **nom du robot écrit par MetaTrader dans l'en-tête du SET** compte comme un nom identique
  (et un nom différent y est signalé « contre ») ;
* robot et SET d'un **petit lot de fichiers datés du même instant** (voir
  :mod:`mtlm.matching.together`) : l'emplacement vaut au moins « créés ensemble » (0,7).
"""

from __future__ import annotations

import bisect
import difflib
import re
from collections import defaultdict
from dataclasses import dataclass, field

from mtlm.matching.names import logical_key

METHOD_VERSION = "associations-v3"
WEIGHTS = {
    "coverage": 40.0,
    "types": 15.0,
    "defaults": 5.0,
    "name": 20.0,
    "location": 10.0,
    "platform": 10.0,
}
PENALTY_UNKNOWN = 20.0
MIN_SCORE = 25.0
AMBIGUITY_GAP = 5.0

_INT_TYPES = {"int", "uint", "long", "ulong", "short", "ushort", "char", "uchar"}
_FLOAT_TYPES = {"double", "float"}


@dataclass(frozen=True)
class RobotInfo:
    file_id: int
    name: str  # nom de fichier
    directory: str
    root_id: int
    platform: str
    content_id: int | None
    has_source: bool
    inputs: dict[str, tuple[str, str | None]]  # nom → (type MQL, défaut brut)
    batch: tuple[int, int] | None = None  # petit lot « créés ensemble » : (numéro, taille)
    #: D'où viennent les noms de paramètres (1.6.0) : « source » (le MQ4/MQ5 lui-même) ou
    #: « set_range » (les SET rangés avec ce robot, pour un EX4/EX5 sans source).
    inputs_origin: str = "source"


@dataclass(frozen=True)
class SetInfo:
    file_id: int
    name: str
    directory: str
    root_id: int
    format: str
    params: dict[str, tuple[str, str | None, str]]  # nom → (brut, normalisé, type estimé)
    named_robot: str | None = None  # nom du robot écrit dans l'en-tête du SET
    batch: tuple[int, int] | None = None


@dataclass(frozen=True)
class Evidence:
    kind: str
    weight: float
    value: float
    polarity: str  # pour | contre | incertitude
    detail: dict[str, object]


@dataclass
class Candidate:
    robot: RobotInfo
    score: float
    level: str
    evidence: list[Evidence] = field(default_factory=list)
    coverage: float = 0.0


def value_fits_type(mql_type: str, raw: str, normalized: str | None) -> bool:
    t = mql_type.lower()
    value = (normalized if normalized is not None else raw).strip()
    if t in _INT_TYPES or t.startswith("enum_"):
        return bool(re.fullmatch(r"[+-]?\d+", value))
    if t in _FLOAT_TYPES:
        try:
            float(value.replace(",", "."))
            return True
        except ValueError:
            return False
    if t == "bool":
        return value.lower() in ("true", "false", "0", "1")
    return True  # string, color, datetime, types énumérés de l'utilisateur : tout est lisible


def normalize_default(mql_type: str, default: str | None) -> str | None:
    if default is None:
        return None
    value = default.strip().strip('"')
    t = mql_type.lower()
    try:
        if t in _FLOAT_TYPES:
            return repr(float(value))
        if t in _INT_TYPES:
            return str(int(value))
    except ValueError:
        return value
    if t == "bool":
        return value.lower()
    return value


def name_similarity(robot_name: str, set_name: str) -> float:
    r, s = logical_key(robot_name), logical_key(set_name)
    if not r or not s:
        return 0.0
    if s == r or s.startswith(r) or r.startswith(s):
        return 1.0
    if r in s:
        return 0.85
    return difflib.SequenceMatcher(None, r, s).ratio() * 0.8


def location_score(robot: RobotInfo, set_info: SetInfo) -> tuple[float, str]:
    if robot.root_id == set_info.root_id and robot.directory == set_info.directory:
        return 1.0, "même dossier"
    robot_top = robot.directory.split("/")[0].casefold()
    set_top = set_info.directory.split("/")[0].casefold()
    if robot.root_id == set_info.root_id and robot_top and robot_top == set_top:
        return 0.5, f"même arborescence « {robot.directory.split('/')[0]} »"
    if robot.root_id == set_info.root_id:
        return 0.2, "même source"
    return 0.0, "sources différentes"


def score_pair(robot: RobotInfo, set_info: SetInfo) -> Candidate:
    evidence: list[Evidence] = []
    total = 0.0
    coverage = 0.0
    keys = set(set_info.params)
    if robot.inputs:
        inputs = set(robot.inputs)
        common = keys & inputs
        cov_set = len(common) / len(keys) if keys else 0.0
        cov_robot = len(common) / len(inputs)
        coverage = cov_set
        value = 0.75 * cov_set + 0.25 * cov_robot
        total += WEIGHTS["coverage"] * value
        evidence.append(
            Evidence(
                "couverture_parametres",
                WEIGHTS["coverage"],
                value,
                "pour" if common else "contre",
                {
                    "communs": len(common),
                    "parametres_set": len(keys),
                    "parametres_robot": len(inputs),
                    "exemples": sorted(common)[:8],
                    "parametres_lus_dans": ORIGIN_LABELS.get(robot.inputs_origin, "la source"),
                },
            )
        )
        if common:
            fits = [
                n
                for n in common
                if value_fits_type(robot.inputs[n][0], set_info.params[n][0], set_info.params[n][1])
            ]
            ratio = len(fits) / len(common)
            total += WEIGHTS["types"] * ratio
            evidence.append(
                Evidence(
                    "compatibilite_types",
                    WEIGHTS["types"],
                    ratio,
                    "pour" if ratio >= 0.9 else "contre",
                    {
                        "compatibles": len(fits),
                        "verifies": len(common),
                        "incompatibles": sorted(common - set(fits))[:8],
                    },
                )
            )
            equal = [
                n
                for n in common
                if normalize_default(robot.inputs[n][0], robot.inputs[n][1])
                == set_info.params[n][1]
            ]
            ratio_defaults = len(equal) / len(common)
            total += WEIGHTS["defaults"] * ratio_defaults
            evidence.append(
                Evidence(
                    "valeurs_par_defaut",
                    WEIGHTS["defaults"],
                    ratio_defaults,
                    "pour",
                    {"identiques": len(equal), "verifies": len(common)},
                )
            )
        unknown = keys - inputs
        if keys and unknown:
            fraction = len(unknown) / len(keys)
            total -= PENALTY_UNKNOWN * fraction
            evidence.append(
                Evidence(
                    "parametres_inconnus_du_robot",
                    -PENALTY_UNKNOWN,
                    fraction,
                    "contre",
                    {"inconnus": len(unknown), "exemples": sorted(unknown)[:8]},
                )
            )
    else:
        evidence.append(
            Evidence(
                "parametres_inaccessibles",
                0.0,
                0.0,
                "incertitude",
                {
                    "motif": "robot sans source lisible (EX4/EX5 opaque) : "
                    "paramètres non vérifiables"
                },
            )
        )
    similarity = name_similarity(robot.name, set_info.name)
    if set_info.named_robot:
        named = name_similarity(robot.name, set_info.named_robot) >= 1.0
        evidence.append(
            Evidence(
                "nom_du_robot_dans_le_set",
                0.0,
                1.0 if named else 0.0,
                "pour" if named else "contre",
                {"ecrit_dans_le_set": set_info.named_robot, "robot": robot.name},
            )
        )
        similarity = 1.0 if named else similarity * 0.5
    total += WEIGHTS["name"] * similarity
    evidence.append(
        Evidence(
            "similarite_noms",
            WEIGHTS["name"],
            similarity,
            "pour" if similarity >= 0.6 else "contre",
            {"robot": robot.name, "set": set_info.name},
        )
    )
    location, label = location_score(robot, set_info)
    if robot.batch is not None and robot.batch == set_info.batch:
        evidence.append(
            Evidence(
                "crees_ensemble",
                0.0,
                1.0,
                "pour",
                {
                    "constat": "même date de modification (à 2 s près) dans un petit lot",
                    "fichiers_du_lot": robot.batch[1],
                },
            )
        )
        if location < 0.7:
            location, label = 0.7, f"{label} ; créés ensemble"
    total += WEIGHTS["location"] * location
    evidence.append(
        Evidence(
            "emplacement",
            WEIGHTS["location"],
            location,
            "pour" if location > 0 else "incertitude",
            {"constat": label},
        )
    )
    if set_info.format == "unknown" or robot.platform == "unknown":
        platform_value, polarity = 0.5, "incertitude"
    elif set_info.format == robot.platform:
        platform_value, polarity = 1.0, "pour"
    else:
        platform_value, polarity = 0.0, "contre"
    total += WEIGHTS["platform"] * platform_value
    evidence.append(
        Evidence(
            "plateforme",
            WEIGHTS["platform"],
            platform_value,
            polarity,
            {"set": set_info.format, "robot": robot.platform},
        )
    )
    score = max(0.0, min(100.0, round(total, 1)))
    level = level_for(score, bool(robot.inputs), coverage)
    if level == "forte" and robot.inputs_origin == "set_range":
        level = "moyenne"  # paramètres déduits de SET, pas du code : jamais « certain »
    return Candidate(robot, score, level, evidence, coverage)


def level_for(score: float, has_source: bool, coverage: float) -> str:
    """``has_source`` : les noms de paramètres du robot sont connus (source, ou déduits)."""
    if score < MIN_SCORE:
        return "none"
    if not has_source:
        return "a_verifier"
    if score >= 75 and coverage >= 0.8:
        return "forte"
    if score >= 50:
        return "moyenne"
    return "faible"


ORIGIN_LABELS = {
    "source": "le code source du robot",
    "set_range": "les SET déjà rangés avec ce robot",
}


def enrich_inputs(robots: list[RobotInfo], sets: list[SetInfo]) -> list[RobotInfo]:
    """Robots **seulement compilés** (EX4/EX5, aucun MQ4/MQ5 du même nom nulle part) : on
    emprunte les noms de paramètres aux SET déjà rangés avec ce robot (même dossier ou juste
    en dessous, quand le dossier ne contient que ce robot ou que le SET porte son nom). Un
    SET en vrac peut alors être relié par ses paramètres, même sans code source.

    1.9.4 : les SET sont indexés par dossier (et par dossier parent, jusqu'à 2 niveaux) ;
    on ne parcourt plus tous les SET pour chaque robot (cela prenait des heures sur un
    grand disque)."""
    from dataclasses import replace

    sources: dict[tuple[str, str], dict[str, tuple[str, str | None]]] = {}
    for robot in robots:
        if robot.has_source and robot.inputs:
            sources.setdefault(identity_of(robot), robot.inputs)
    by_dir: dict[tuple[int, str], set[str]] = {}
    for robot in robots:
        by_dir.setdefault((robot.root_id, robot.directory), set()).add(logical_key(robot.name))
    # SET rangés dans un dossier ou jusqu'à 2 niveaux en dessous, dans l'ordre d'origine,
    # avec leurs clés de nom triées (pour trouver vite les SET « au nom du robot »).
    under: dict[tuple[int, str], list[tuple[int, SetInfo]]] = defaultdict(list)
    for position, set_info in enumerate(sets):
        if not set_info.params:
            continue
        parts = set_info.directory.split("/")
        for depth in range(min(3, len(parts))):
            parent = "/".join(parts[: len(parts) - depth])
            under[(set_info.root_id, parent)].append((position, set_info))
    named_index: dict[tuple[int, str], tuple[list[str], list[int], dict[str, list[int]]]] = {}

    def named_sets(folder: tuple[int, str], key: str) -> list[SetInfo]:
        """SET du dossier dont le nom vaut celui du robot (même clé, ou l'une commence
        par l'autre : exactement la règle « similarité 1,0 » de :func:`name_similarity`)."""
        if folder not in named_index:
            keyed = sorted((logical_key(si.name), pos) for pos, si in under[folder])
            exact: dict[str, list[int]] = defaultdict(list)
            for k, pos in keyed:
                exact[k].append(pos)
            named_index[folder] = ([k for k, _ in keyed], [pos for _, pos in keyed], exact)
        keys, positions, exact = named_index[folder]
        if not key:
            return []
        chosen: set[int] = set()
        start = bisect.bisect_left(keys, key)
        stop = bisect.bisect_left(keys, key + "\U0010ffff")
        chosen.update(positions[start:stop])  # la clé du SET commence par celle du robot
        for length in range(1, len(key)):
            chosen.update(exact.get(key[:length], ()))  # celle du robot commence par la sienne
        return [sets[pos] for pos in sorted(chosen)]

    result = []
    for robot in robots:
        if robot.inputs or not robot.directory:
            result.append(robot)
            continue
        if identity_of(robot) in sources:
            # Le MQ4/MQ5 de ce robot existe ailleurs : c'est lui qui reçoit les SET (sinon
            # chaque copie compilée doublerait les propositions).
            result.append(robot)
            continue
        key = logical_key(robot.name)
        folder = (robot.root_id, robot.directory)
        alone = by_dir.get(folder, set()) == {key}
        if alone:
            chosen = [si for _, si in under.get(folder, ())]
        elif folder in under:
            chosen = named_sets(folder, key)
        else:
            chosen = []
        names: dict[str, tuple[str, str | None]] = {}
        for set_info in chosen:
            for param in set_info.params:
                names.setdefault(param, ("", None))
        if len(names) >= 3:
            result.append(replace(robot, inputs=names, inputs_origin="set_range"))
        else:
            result.append(robot)
    return result


def identity_of(robot: RobotInfo) -> tuple[str, str]:
    """Identité logique (copies et paires source/compilé = même robot)."""
    return logical_key(robot.name), robot.platform


def _rank_key(candidate: Candidate) -> tuple[float, int]:
    return -candidate.score, candidate.robot.file_id


def _upper_bound(
    robot: RobotInfo, set_info: SetInfo, r_key: str, s_key: str, named_key: str | None
) -> float:
    """Majorant **sûr** du score de :func:`score_pair`, calculé sans les opérations coûteuses
    (comparaison de noms, preuves). Sert à ne pas calculer le score des candidats qui ne
    peuvent pas entrer dans le classement : le résultat reste exactement le même."""
    total = 0.0
    keys = set_info.params
    if robot.inputs:
        common = len(keys.keys() & robot.inputs.keys())
        if keys:
            total += WEIGHTS["coverage"] * (
                0.75 * common / len(keys) + 0.25 * common / len(robot.inputs)
            )
            total -= PENALTY_UNKNOWN * (len(keys) - common) / len(keys)
        if common:
            total += WEIGHTS["types"] + WEIGHTS["defaults"]
    if not r_key or not s_key:
        similarity = 0.0
    elif s_key == r_key or s_key.startswith(r_key) or r_key.startswith(s_key):
        similarity = 1.0
    elif r_key in s_key:
        similarity = 0.85
    else:  # majorant du ratio de difflib : 2·min(a, b) / (a + b)
        similarity = 0.8 * 2 * min(len(r_key), len(s_key)) / (len(r_key) + len(s_key))
    if named_key is not None:
        named = bool(r_key and named_key) and (
            named_key == r_key or named_key.startswith(r_key) or r_key.startswith(named_key)
        )
        similarity = 1.0 if named else similarity * 0.5
    total += WEIGHTS["name"] * similarity
    location, _label = location_score(robot, set_info)
    if robot.batch is not None and robot.batch == set_info.batch:
        location = max(location, 0.7)
    total += WEIGHTS["location"] * location
    if set_info.format == "unknown" or robot.platform == "unknown":
        total += WEIGHTS["platform"] * 0.5
    elif set_info.format == robot.platform:
        total += WEIGHTS["platform"]
    return total + 0.1  # marge d'arrondi (le score est arrondi au dixième)


def rank_candidates(
    set_info: SetInfo,
    robots: list[RobotInfo],
    limit: int = 5,
    keys: dict[str, str] | None = None,
) -> list[Candidate]:
    """Les ``limit`` meilleurs robots pour ce SET, avec l'ambiguïté signalée.

    1.9.4 : les candidats sont examinés du plus prometteur au moins prometteur (selon un
    majorant de leur score) et l'examen s'arrête dès qu'aucun candidat restant ne peut plus
    changer le classement ni l'ambiguïté. Le résultat est identique à l'examen complet."""
    keys = {} if keys is None else keys

    def key_of(name: str) -> str:
        value = keys.get(name)
        if value is None:
            value = keys[name] = logical_key(name)
        return value

    s_key = key_of(set_info.name)
    named_key = key_of(set_info.named_robot) if set_info.named_robot else None
    bounded = sorted(
        ((_upper_bound(r, set_info, key_of(r.name), s_key, named_key), r) for r in robots),
        key=lambda item: (-item[0], item[1].file_id),
    )
    kept: list[Candidate] = []
    for bound, robot in bounded:
        if bound < MIN_SCORE:
            break
        if (
            len(kept) >= limit
            and bound < kept[limit - 1].score
            and (bound < kept[0].score - AMBIGUITY_GAP or bound < 50)
        ):
            break
        candidate = score_pair(robot, set_info)
        if candidate.level != "none":
            bisect.insort(kept, candidate, key=_rank_key)
    if len(kept) >= 2:
        best = kept[0]
        rivals = [
            c
            for c in kept[1:]
            if identity_of(c.robot) != identity_of(best.robot)
            and best.score - c.score <= AMBIGUITY_GAP
            and c.score >= 50
        ]
        if rivals:
            for candidate in [best, *rivals]:
                if candidate.level == "forte":
                    candidate.level = "moyenne"
                candidate.evidence.append(
                    Evidence(
                        "ambiguite",
                        0.0,
                        0.0,
                        "incertitude",
                        {
                            "motif": "plusieurs robots distincts presque aussi plausibles",
                            "ecart_max": AMBIGUITY_GAP,
                        },
                    )
                )
    return kept[:limit]


#: Un nom de paramètre présent dans plus de robots que cela (« Lots », « MagicNumber »…) ne
#: sert pas à **trouver** des candidats (il en donnerait des milliers) ; il compte toujours
#: dans le score. Au moins 200, ou 2 % des robots sur une grande bibliothèque.
COMMON_PARAM_MIN = 200
#: Nombre de robots retenus par SET sur les paramètres partagés (les plus nombreux d'abord).
PARAM_CANDIDATES = 100
#: Dans un dossier qui contient plus de robots que cela (un « Experts » avec des milliers de
#: robots), être dans le même dossier n'est plus un indice pour **trouver** des candidats :
#: ils sont trouvés par leurs paramètres ou leur nom. L'emplacement compte toujours au score.
DIR_CANDIDATES_MAX = 50


class CandidateIndex:
    """Index des robots pour trouver vite les candidats d'un SET (1.9.4).

    Candidats : robots qui partagent le plus de paramètres peu courants avec le SET, robots
    au nom proche, du même dossier, nommés dans l'en-tête du SET ou « créés ensemble »."""

    def __init__(self, robots: list[RobotInfo]) -> None:
        self.keys: dict[str, str] = {}
        self._by_param: dict[str, list[RobotInfo]] = defaultdict(list)
        self._by_key: dict[str, list[RobotInfo]] = defaultdict(list)
        self._by_dir: dict[tuple[int, str], list[RobotInfo]] = defaultdict(list)
        self._by_batch: dict[int, list[RobotInfo]] = defaultdict(list)
        for robot in robots:
            for name in robot.inputs:
                self._by_param[name].append(robot)
            self._by_key[self._key(robot.name)].append(robot)
            self._by_dir[(robot.root_id, robot.directory)].append(robot)
            if robot.batch is not None:
                self._by_batch[robot.batch[0]].append(robot)
        self._common = max(COMMON_PARAM_MIN, len(robots) // 50)

    def _key(self, name: str) -> str:
        value = self.keys.get(name)
        if value is None:
            value = self.keys[name] = logical_key(name)
        return value

    def candidates(self, set_info: SetInfo) -> list[RobotInfo]:
        found: dict[int, RobotInfo] = {}
        counts: dict[int, int] = defaultdict(int)
        robots: dict[int, RobotInfo] = {}
        common: list[list[RobotInfo]] = []
        for name in set_info.params:
            listed = self._by_param.get(name)
            if not listed:
                continue
            if len(listed) > self._common:
                common.append(listed)
                continue
            for robot in listed:
                counts[robot.file_id] += 1
                robots[robot.file_id] = robot
        if not counts and common and sum(len(c) for c in common) <= 20 * self._common:
            # SET fait seulement de paramètres très courants : on les compte quand même,
            # tant que cela reste raisonnable.
            for listed in common:
                for robot in listed:
                    counts[robot.file_id] += 1
                    robots[robot.file_id] = robot
        best = sorted(counts, key=lambda f: (-counts[f], f))[:PARAM_CANDIDATES]
        for file_id in best:
            found[file_id] = robots[file_id]
        key = self._key(set_info.name)
        for length in range(3, len(key) + 1):
            for robot in self._by_key.get(key[:length], ()):
                found[robot.file_id] = robot
        same_dir = self._by_dir.get((set_info.root_id, set_info.directory), ())
        if len(same_dir) <= DIR_CANDIDATES_MAX:
            for robot in same_dir:
                found[robot.file_id] = robot
        if set_info.named_robot:
            for robot in self._by_key.get(self._key(set_info.named_robot), ()):
                found[robot.file_id] = robot
        if set_info.batch is not None:
            for robot in self._by_batch.get(set_info.batch[0], ()):
                found[robot.file_id] = robot
        return list(found.values())

    def rank(self, set_info: SetInfo, limit: int = 5) -> list[Candidate]:
        return rank_candidates(set_info, self.candidates(set_info), limit, self.keys)
