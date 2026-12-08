"""Switches of constants.toml <-> 9-letter combination code <-> solver config (docs/ma-to-hop.md).

    sw = switchesFromCode("NhmprXboT")      # or constants.switches()
    code = codeFromSwitches(sw)             # None when the switches are not a row of the combination table
    name, options, time_limit = configFromSwitches(sw)

Code positions (case-sensitive):
    1 engine     N = NFP, B = BLF
    2 hug        H on / h off
    3 bitmap     M on / m off
    4 pairs      P on / p off
    5 multires   R on / r off
    6 optimizer  X none, G GA, S SA, Q GA then SA
    7-8 strategy two letters in the order b a x l y s (b = B, a = A, x = rotate 180, l = row stagger,
                 y = hybrid, s = parallel portfolio); one strategy -> second letter "o".
                 Upper case A / Y / S (order b A Y S) = A / hybrid / portfolio with rotate 180 AND row
                 stagger always on (the 154-code main table, mainCodes()); not mixed with a x l y s.
    9 time       T standard (run.time_limit_s), L long (run.long_time_limit_s)
"""

import itertools

from .constants import section, switches

ENGINES = {"N": "nfp", "B": "blf"}
OPTIMIZERS = {"X": "none", "G": "ga", "S": "sa", "Q": "ga_sa"}
FLAGS = (("hug", "H"), ("bitmap", "M"), ("pairs", "P"), ("multires", "R"))  # code positions 2-5
STRATEGY_LETTERS = (  # code letter, switch name; also the canonical order inside the code
    ("b", "strategy_b"),
    ("a", "strategy_a"),
    ("x", "rot180"),
    ("l", "stagger"),
    ("y", "hybrid"),
    ("s", "portfolio"),
)
TILED_LETTERS = (("A", "strategy_a"), ("Y", "hybrid"), ("S", "portfolio"))  # tiling ideas always on
NO_SECOND = "o"
TIME_LETTERS = {"T": False, "L": True}
BASES = {"strategy_b": "greedy_b", "strategy_a": "tiling_a", "hybrid": "hybrid", "portfolio": "portfolio"}
TILING_BASED = ("tiling_a", "hybrid", "portfolio")


def _inverse(mapping):
    return {v: k for k, v in mapping.items()}


def switchesFromCode(code, base=None):
    """Switches dict for a 9-letter code (other keys, e.g. gap_fill, come from `base` / constants.toml)."""
    if len(code) != 9:
        raise ValueError(f"combination code must have 9 letters: {code!r}")
    sw = dict(base if base is not None else switches())
    if code[0] not in ENGINES or code[5] not in OPTIMIZERS or code[8] not in TIME_LETTERS:
        raise ValueError(f"bad combination code {code!r}")
    sw["engine"] = ENGINES[code[0]]
    for (name, upper), ch in zip(FLAGS, code[1:5], strict=True):
        if ch not in (upper, upper.lower()):
            raise ValueError(f"bad letter {ch!r} for {name} in {code!r}")
        sw[name] = ch == upper
    sw["optimizer"] = OPTIMIZERS[code[5]]
    picked = [c for c in code[6:8] if c != NO_SECOND]
    tiled = dict(TILED_LETTERS)
    letters = dict(STRATEGY_LETTERS) if not any(c in tiled for c in picked) else {"b": "strategy_b", **tiled}
    if not picked or any(c not in letters for c in picked) or len(set(picked)) != len(picked):
        raise ValueError(f"bad strategy letters in {code!r}")
    for _, name in STRATEGY_LETTERS:
        sw[name] = False
    for c in picked:
        sw[letters[c]] = True
    if any(c in tiled for c in picked):
        sw["rot180"] = sw["stagger"] = True
    sw["long_mode"] = TIME_LETTERS[code[8]]
    return sw


def codeFromSwitches(sw):
    """9-letter code, or None when the switches are not a row of a combination table."""
    tiled = [c for c, name in TILED_LETTERS if sw.get(name)]
    if sw.get("rot180") and sw.get("stagger") and tiled:
        picked = (["b"] if sw.get("strategy_b") else []) + tiled
    else:
        picked = [c for c, name in STRATEGY_LETTERS if sw.get(name)]
    if not 1 <= len(picked) <= 2:
        return None
    flags = "".join(upper if sw.get(name) else upper.lower() for name, upper in FLAGS)
    strat = "".join(picked) + (NO_SECOND if len(picked) == 1 else "")
    time_letter = "L" if sw.get("long_mode") else "T"
    return _inverse(ENGINES)[sw["engine"]] + flags + _inverse(OPTIMIZERS)[sw["optimizer"]] + strat + time_letter


def allCodes(engines="NB"):
    """Every code of the combination table (engines x 2^4 ideas x 4 optimizers x 21 strategy sets), time T."""
    singles = [c for c, _ in STRATEGY_LETTERS]
    strategy_sets = [s + NO_SECOND for s in singles] + ["".join(p) for p in itertools.combinations(singles, 2)]
    out = []
    for e in engines:
        for flags in itertools.product(*[(u, u.lower()) for _, u in FLAGS]):
            for o in OPTIMIZERS:
                for s in strategy_sets:
                    out.append(e + "".join(flags) + o + s + "T")
    return out


def pathName(text):
    """Folder name for a code (or "<code>-<part>", "<code>_e.._s.."): every upper case letter X becomes "_x",
    so names stay unique on case-insensitive file systems (Windows, macOS). NHmPrSYoT -> _n_hm_pr_s_yo_t."""
    return "".join("_" + ch.lower() if ch.isupper() else ch for ch in text)


def codeFromPath(name):
    """Inverse of pathName."""
    out, upper = [], False
    for ch in name:
        if ch == "_" and not upper:
            upper = True
            continue
        out.append(ch.upper() if upper else ch)
        upper = False
    return "".join(out)


def mainCodes():
    """The 154-code main table: NFP, bitmap and multi-resolution off, hug x pairs x 4 optimizers x
    10 strategy sets of B / A / hybrid / portfolio (tiling ideas always on), duplicates removed."""
    singles = ["b", "A", "Y", "S"]
    strategy_sets = [s + NO_SECOND for s in singles] + ["".join(p) for p in itertools.combinations(singles, 2)]
    codes = [
        "N" + h + "m" + p + "r" + o + s + "T" for h in ("H", "h") for p in ("P", "p") for o in OPTIMIZERS for s in strategy_sets
    ]
    same = uniqueCodes(codes)
    return [c for c in codes if c not in same]


def configKey(code):
    """Identity of the solver run behind a code: two codes with the same key give the same result."""
    import json

    name, options, time_limit = configFromSwitches(switchesFromCode(code))
    return json.dumps([name, options, time_limit], sort_keys=True)


def uniqueCodes(codes):
    """{code: first code with the same run} for codes that repeat an earlier one."""
    first, same = {}, {}
    for code in codes:
        key = configKey(code)
        if key in first:
            same[code] = first[key]
        else:
            first[key] = code
    return same


def _memberOptions(name, sw):
    scorer = "hug" if sw["hug"] else "bottom_left"
    layout = {"engine": sw["engine"], "bitmap": sw["bitmap"], "multires": sw["multires"]}
    tiling = {"rot180": sw["rot180"], "stagger": sw["stagger"], "pairs": sw["pairs"], "hug": sw["hug"]}
    if name == "greedy_b":
        # optimized B searches piece order / angles without the pair hint, so pairs is dropped there
        pairs = sw["pairs"] and sw["optimizer"] == "none"
        return {**layout, "scorer": scorer, "pairs": pairs, "optimizer": sw["optimizer"], "gap_fill": sw["gap_fill"]}
    if name == "tiling_a":
        return {**layout, **tiling, "optimizer": sw["optimizer"]}
    if name == "hybrid":
        return {**layout, **tiling, "scorer": scorer, "optimizer": sw["optimizer"]}
    # portfolio: B task + one shared cluster task (A and hybrid)
    return {
        "b_options": _memberOptions("greedy_b", sw),
        "cluster_options": {**layout, **tiling, "scorer": scorer, "optimizer": sw["optimizer"]},
    }


def strategyMembers(sw):
    """Strategies the switches ask for. Rotate 180 / row stagger alone (no tiling-based strategy on)
    mean strategy A with that idea."""
    members = [BASES[k] for k in BASES if sw.get(k)]
    if (sw.get("rot180") or sw.get("stagger")) and not any(m in TILING_BASED for m in members):
        members.append("tiling_a")
    if not members:
        raise ValueError("no strategy switch is on in [switches]")
    return members


def configFromSwitches(sw=None):
    """(strategy name, options, time_limit_s) for the switches (default: constants.toml)."""
    sw = sw if sw is not None else switches()
    run = section("run")
    time_limit = run["long_time_limit_s"] if sw.get("long_mode") else run["time_limit_s"]
    members = strategyMembers(sw)
    if len(members) == 1:
        return members[0], _memberOptions(members[0], sw), time_limit
    return "best_of", {"members": [[m, _memberOptions(m, sw)] for m in members]}, time_limit
