"""Exhaustive BA/WQ families for the pinned differential checker.

Delegate generated, predict and check_reference for these families, and merge
MUTANTS into diff.MUTANTS. The parent checker owns deduplication of prior seeds,
candidate assertions, mutation witnesses, trace digests and remote execution.
"""
import random
import re

from common import require


MUTANTS = {
    'BA': ('AGGREGATE_LIMIT ROUND_A OMIT_B REF_SCALE STRICT_DIRECTION '
           'OMIT_SIDE SINGLE_SIDE MERGE_RIVALS BYPASS_GATE WEAK_LOSS '
           'UNCONDITIONAL_HARM'),
    'WQ': ('CUMULATIVE UNCAP_FIRST UNCAP_SECOND RATE POOLED SWAP_PAYEES '
           'OMIT_SECOND GROSS_TEST STRICT_TARGET'),
}
_WIDTH = {'BA': 13, 'WQ': 6}


def generated(f, seed, domain):
    """Visit every ordered grid pair once. Seeds affect order only."""
    require(f in MUTANTS, 'UNKNOWN_EXTRA_FAMILY')
    groups = [[] for _ in range(4)]
    if f == 'BA':
        for total in range(291, 321):
            for ref in range(96, 106):
                # Invalid and first admissible total, remaining contested
                # scores, then guaranteed strict passes split by A's loss.
                if total <= 294:
                    group = 0
                elif total <= 301:
                    group = 1
                elif total < 3 * ref:
                    group = 2
                else:
                    group = 3
                groups[group].append((total, ref))
        expected_counts = [40, 70, 35, 155]
    else:
        for first in range(990, 1011):
            for second in range(990, 1011):
                # Equality belongs to the undiscounted side of each cap.
                group = 2 * int(first > 1001) + int(second > 1001)
                groups[group].append((first, second))
        expected_counts = [144, 108, 108, 81]

    counts = list(map(len, groups))
    require(counts == expected_counts, f + '_GRID_PARTITION')
    rng = random.Random(int(seed, 16))
    for group in groups:
        rng.shuffle(group)
    grid = [pair for group in groups for pair in group]
    require(len(set(grid)) == sum(counts), f + '_GRID_DUPLICATE')
    firm = list(map(tuple, domain['witness']))
    return list(dict.fromkeys(firm + grid)), counts


def _auction(total, ref, mut):
    if not (291 <= total <= 320 and 96 <= ref <= 105):
        return [0] * 13

    # Pay orders in ratio 1:2. Work in thirds so no fractional fill is
    # rounded away. The two limits are 95 and 196 in unscaled output units.
    pool = 3 * total
    a = pool // 3
    if mut == 'ROUND_A':
        a -= a % 3
    b = pool - a
    surplus_a, surplus_b = a - 3 * 95, b - 3 * 196
    valid = min(surplus_a, surplus_b) >= 0
    if mut == 'AGGREGATE_LIMIT':
        valid = surplus_a + surplus_b >= 0
    if not valid:
        return [0] * 13

    benchmark_a = 3 * ref
    direction = surplus_a + (0 if mut == 'OMIT_B' else surplus_b)
    benchmark_direction = benchmark_a - 3 * 95
    if mut == 'REF_SCALE':
        benchmark_direction //= 3

    side = 3 * 2
    score = direction + (0 if mut == 'OMIT_SIDE' else side)
    singles = benchmark_direction + (0 if mut == 'SINGLE_SIDE' else side)
    margin = direction - benchmark_direction
    tie = margin == 0
    passes = margin > 0 or (tie and mut != 'STRICT_DIRECTION')

    # The two separate opponents each have to be beaten. Their combined
    # score is an observation and is not a single competing bid.
    beats_both = score > benchmark_direction and score > side
    if mut == 'MERGE_RIVALS':
        beats_both = score > singles
    won = beats_both and (passes or mut == 'BYPASS_GATE')
    shortfall = benchmark_a - a
    worse = shortfall > 0 or (mut == 'WEAK_LOSS' and shortfall == 0)
    harm = shortfall if shortfall > 0 and (won or mut == 'UNCONDITIONAL_HARM') else 0
    return [1, a, b, benchmark_a, direction, benchmark_direction, score,
            singles, int(passes), int(tie), int(won), int(worse), harm]


def _withdrawal(first, second, mut):
    require(990 <= first <= 1010 and 990 <= second <= 1010, 'WQ_DOMAIN')
    # Recover amounts from consecutive cumulative queue checkpoints.
    cumulative = (0, first, first + second)
    gross_a = cumulative[1] - cumulative[0]
    gross_b = cumulative[2] - (0 if mut == 'CUMULATIVE' else cumulative[1])
    cap = 1000 if mut == 'RATE' else 1001
    cut_a = 0 if mut == 'UNCAP_FIRST' else max(0, gross_a - cap)
    cut_b = 0 if mut == 'UNCAP_SECOND' else max(0, gross_b - cap)
    paid_a, paid_b = gross_a - cut_a, gross_b - cut_b
    if mut == 'POOLED':
        # Mistakenly transfer unused capacity between requests in FIFO order.
        paid_a = gross_a
        paid_b = gross_b - max(0, gross_a + gross_b - 2 * cap)
    if mut == 'SWAP_PAYEES':
        paid_a, paid_b = paid_b, paid_a
    credited = paid_a + (0 if mut == 'OMIT_SECOND' else paid_b)
    available = cumulative[2] if mut == 'GROSS_TEST' else credited
    enough = available > 2002 if mut == 'STRICT_TARGET' else available >= 2002
    return [first, second, paid_a, paid_b, credited, int(enough)]


def predict(f, w, mut=''):
    require(f in MUTANTS, 'UNKNOWN_EXTRA_FAMILY')
    require(not mut or mut in MUTANTS[f].split(), 'UNKNOWN_' + f + '_MUTATION')
    require(len(w) == 2 and all(type(n) is int for n in w), f + '_INPUT')
    return (_auction if f == 'BA' else _withdrawal)(w[0], w[1], mut)


def check_reference(q, w, row):
    """Decode one successful fixed-width unsigned ABI result independently."""
    f = q['family']
    require(f in _WIDTH, 'UNKNOWN_EXTRA_FAMILY')
    require(row['row'] == w and len(row['log']) == 1, 'RAW_TRACE')
    op = row['log'][0]
    require(op['ok'] is True, f + '_UNEXPECTED_REVERT')
    raw = op['ret']
    require(isinstance(raw, str) and len(raw) == 2 + 64 * _WIDTH[f]
            and re.fullmatch(r'0x[0-9a-fA-F]+', raw), f + '_ABI_LAYOUT')
    words = [int(raw[i:i + 64], 16) for i in range(2, len(raw), 64)]
    require(row['result'] == words and all(type(n) is int for n in row['result']),
            'REFERENCE_PROJECTION')
