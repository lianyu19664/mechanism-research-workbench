"""LP-JOINT projection and exhaustive row plan for the pinned remote DIFF job."""

from fractions import Fraction
from itertools import product
from random import Random
import re


L = 1 << 20
BUDGET = 1 << 24
PIPS = 3000
H = (0, 9, 14, 18)
STRATA = ("NORMAL", "BOUNDARY", "REVERT", "SEQUENCE")
MUTANTS = (
    "XLOW XHIGH YWRAP MOVE LOW HIGH PACK TV TVH "
    "LIQUIDITY IN0 IN1 RATE FLOOR POOL SIDE LAST MARK"
)
MUTATION_TYPES = {
    "XLOW": "LEGALITY", "XHIGH": "LEGALITY", "YWRAP": "LEGALITY",
    "MOVE": "LEGALITY", "LOW": "LEGALITY", "HIGH": "LEGALITY",
    "PACK": "ORDER", "TV": "AMOUNT", "TVH": "AMOUNT",
    "LIQUIDITY": "AMOUNT", "IN0": "AMOUNT", "IN1": "AMOUNT",
    "RATE": "FEE", "FLOOR": "FEE", "POOL": "FEE", "SIDE": "FEE",
    "LAST": "ORDER", "MARK": "AMOUNT",
}


def _require(condition, code):
    if not condition:
        raise ValueError(code)


def _pair(row):
    _require(isinstance(row, (list, tuple)) and len(row) == 2
             and all(type(v) is int for v in row), "LP_INPUT")
    return tuple(row)


def _plan():
    # Enumerate three actual interior levels. Packing is checked independently
    # from the divmod used when projecting a submitted row.
    normal, boundary, control, sequence = [], [], [], []
    for i, j, k in product(range(1, 5), repeat=3):
        packed = 4 * (j - 1) + k - 1
        destination = sequence if i in (1, 4) else normal
        destination.append((i, packed))
    boundary.extend(product((0, 5), range(16)))
    control.extend(product(range(1, 5), range(16, 24)))
    return normal, boundary, control, sequence


def generated(seed, domain):
    """Return (ordered input tuples, stratum sizes) for diff.generated."""
    rng = Random(int(seed, 16))
    groups = _plan()
    sizes = [len(set(group)) for group in groups]
    core = {w for group in groups for w in group}
    _require(sizes == [32, 32, 32, 32] and len(core) == sum(sizes), "LP_STRATA")
    anchors = [_pair(w) for w in domain["witness"]]
    _require(len(anchors) == len(set(anchors)), "LP_DUPLICATE_WITNESS")
    for group in groups:
        rng.shuffle(group)
    # Stable mandatory indexes under re-seeding and retained-case replay.
    rows = list(dict.fromkeys(anchors + [w for group in groups for w in group]))
    return rows, sizes


def _path(x, y):
    j, k = divmod(y, 4)
    return (2, x, 1 + j, 1 + k, 2)


def _ceil(f):
    return -(-f.numerator // f.denominator)


def _fee(amount, mut):
    rate = Fraction(PIPS, 1000000 if mut == "RATE" else 1000000 - PIPS)
    raw = amount * rate
    return raw.numerator // raw.denominator if mut == "FLOOR" else _ceil(raw)


def _edge(a, b, mut):
    # The common Q96 factor cancels exactly. A downward move consumes token0.
    liquidity = L // 2 if mut == "LIQUIDITY" else L
    if a >= b:
        token = 0
        delta = Fraction(1, b) - Fraction(1, a)
        if mut == "IN0":
            delta = Fraction(a - b, a * a)
        amount = _ceil(liquidity * delta)
        out = liquidity * (a - b)
    else:
        token = 1
        amount = liquidity * ((b * b - a * a) if mut == "IN1" else b - a)
        out = liquidity * (b - a) // (a * b)
    fee = _fee(amount, mut)
    if not mut:
        _require(amount <= BUDGET * (1000000 - PIPS) // 1000000
                 and amount + fee <= BUDGET, "LP_TARGET_UNREACHABLE")
    return token, amount, out, fee


def edges(row):
    """Optional four-step diagnostics [targetX96, input, output, fee]."""
    x, y = _pair(row)
    if not (1 <= x <= 4 and 0 <= y <= 15):
        return []
    path = _path(x, y)
    return [[b << 96, *_edge(a, b, "")[1:]]
            for a, b in zip(path, path[1:])]


def predict(row, mut=""):
    """Return all six observable fields, including for in-grid illegal paths."""
    _require(mut == "" or mut in MUTATION_TYPES, "LP_UNKNOWN_MUTANT")
    x, y = _pair(row)
    if mut == "XLOW" and x == 0:
        x = 1
    if mut == "XHIGH" and x == 5:
        x = 4
    if mut == "YWRAP" and y >= 16:
        y %= 16
    if not (1 <= x <= 4 and 0 <= y <= 15):
        return [0] * 6

    p = _path(x, y)
    if mut == "PACK":
        p = (2, x, p[3], p[2], 2)
    legs = list(zip(p, p[1:]))
    moving = all(a != b for a, b in legs)
    legal = ((moving or mut == "MOVE")
             and (1 in p or mut == "LOW")
             and (4 in p or mut == "HIGH"))
    heights = (0, 9, 13, 18) if mut == "TVH" else H
    tv = sum(max(b - a, 0) if mut == "TV" else abs(b - a) for a, b in legs)
    tvh = sum(abs(heights[a - 1] - heights[b - 1]) for a, b in legs)
    amounts = [0, 0]
    fees = [0, 0]
    for a, b in (legs[:-1] if mut == "LAST" else legs):
        token, amount, _, fee = _edge(a, b, mut)
        amounts[token] += amount
        fees[token] += fee
    if mut == "POOL":
        fees = [_fee(amount, "") for amount in amounts]
    if mut == "SIDE":
        fees.reverse()
    mark = (2 if mut == "MARK" else 4) * fees[0] + fees[1]
    return [int(legal), tv, tvh, fees[0], fees[1], mark]


def check_reference(w, row, selector=None):
    """Bind one successful six-word pure call to the encoded input and result."""
    x, y = _pair(w)
    _require(_pair(row["row"]) == (x, y), "LP_ROW")
    ops = row["log"]
    _require(type(ops) is list and len(ops) == 1, "LP_CALL_COUNT")
    z = ops[0]
    _require(z["ok"] is True and z["logs"] == [], "LP_CALL_STATUS")
    data, ret = z["data"], z["ret"]
    _require(type(data) is str and re.fullmatch(r"0x[0-9a-fA-F]{136}", data),
             "LP_INPUT_ABI")
    if selector is not None:
        _require(data[:10].lower() == selector.lower(), "LP_SELECTOR")
    args = [int(data[i:i + 64], 16) for i in (10, 74)]
    _require(args == [x % (1 << 256), y % (1 << 256)], "LP_CALL_ARGS")
    _require(type(ret) is str and re.fullmatch(r"0x[0-9a-fA-F]{384}", ret),
             "LP_OUTPUT_ABI")
    words = [int(ret[i:i + 64], 16) for i in range(2, len(ret), 64)]
    got = row["result"]
    _require(type(got) is list and all(type(v) is int for v in got)
             and got == words and got[0] in (0, 1), "LP_OUTPUT_WORDS")
    _require(got[5] == 4 * got[3] + got[4], "LP_MARK")


def coverage(rows, outs):
    """Check observed coverage, disjointness, legal paths and exact optima."""
    _require(len(rows) == len(outs), "LP_OBSERVATION_COUNT")
    index = {_pair(w): o for w, o in zip(rows, outs, strict=True)}
    _require(len(index) == len(rows), "LP_DUPLICATE_ROW")
    grid = set(product(range(1, 5), range(16)))
    _require(grid <= index.keys(), "LP_GRID_GAP")
    for key in index.keys() - grid:
        _require(index[key] == [0] * 6, "LP_CONTROL_OUTPUT")
    strata = [set(group) for group in _plan()]
    sizes = [len(group & index.keys()) for group in strata]
    _require(sizes == [32] * 4 and len(set.union(*strata)) == 128,
             "LP_STRATUM_GAP")
    ordinary = set()
    profile = [0] * 4
    for i, j, k in product(range(1, 5), repeat=3):
        key = (i, 4 * (j - 1) + k - 1)
        moving = i != 2 and i != j and j != k and k != 2
        extrema = min(i, j, k) == 1 and max(i, j, k) == 4
        profile[2 * int(moving) + int(extrema)] += 1
        _require(index[key][0] == int(moving and extrema), "LP_LEGALITY")
        if moving and extrema:
            ordinary.add(key)
    _require(profile == [35, 8, 11, 10], "LP_PATH_PROFILE")
    for column, value, winner in ((3, 3945, (1, 12)), (4, 15777, (4, 3)),
                                  (5, 28402, (1, 12))):
        best = max(index[w][column] for w in ordinary)
        achievers = {w for w in ordinary if index[w][column] == best}
        _require(best == value and achievers == {winner}, "LP_OPTIMUM")
    return sizes
