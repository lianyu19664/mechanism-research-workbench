"""Independent interval projections for the controller's remote GMX replay."""
import random
from common import C, h, load, require
import vest_diff as v

D = 365 * 86400
Q = D // 4
U = 10**18
FIELDS = ("elapsed freePairAtQuarter finalPairLocked hit49 paidHi paidLo balanceHi "
          "balanceLo cumulativeHi cumulativeLo walletEHi walletELo").split()
MUTANTS = ("AT_MATURITY BASE_DECAYS COALESCE ROUND_UP KEEP_ROUND "
           "SKIP_TOPUP PAIR_DECAYS GROSS_FREE NEVER_DEBIT_E")
LEVELS = (200, 242, 243, 250, 251, 252, 269, 270, 320, 321)


def _row(w):
    tag, cap = w
    require(type(tag) is int and 1 <= tag <= 16 and type(cap) is int and 200 <= cap <= 360,
            'VPR_DOMAIN')
    mode, index = divmod(tag - 1, 4)
    return mode, index + 1, cap


def _digits(amount):
    return list(divmod(amount, 10**9))


def predict(w, mut=''):
    mode, count, cap = _row(w)
    require(not mut or mut in MUTANTS.split(), 'VPR_MUTATION')
    start = cap * U // 10
    balance, cumulative, paid = start, 0, 100 * U * Q // D
    escrow = 100 * U - paid - balance
    locked = cap
    elapsed = Q
    for i in range(count):
        final = i == count - 1
        seconds = (D - Q) // count - int(final and mode != 3 and mut != 'AT_MATURITY')
        elapsed += seconds
        gaps = (1, seconds-1) if mode == 1 and mut != 'COALESCE' else (seconds,)
        for gap in gaps:
            base = balance if mut == 'BASE_DECAYS' else balance + cumulative
            amount = min(balance, (base * gap + (D-1 if mut == 'ROUND_UP' else 0)) // D)
            balance -= amount
            cumulative += amount
            paid += amount
        if mode == 2 and mut != 'KEEP_ROUND':
            escrow += balance
            balance = cumulative = locked = 0
        if not final and mut != 'SKIP_TOPUP':
            added = start - balance
            if mut != 'NEVER_DEBIT_E':
                escrow -= added
            balance += added
            locked = cap
    if mut == 'PAIR_DECAYS':
        locked = balance * 10 // U
    return [elapsed, 1000 if mut == 'GROSS_FREE' else 1000-cap, locked,
            int(paid >= 49*U), *_digits(paid), *_digits(balance),
            *_digits(cumulative), *_digits(escrow)]


def generated(seed, domain):
    rng = random.Random(int(seed, 16))
    rows = list(map(tuple, domain['witness']))
    require(set(rows) <= {(tag, cap) for tag in range(1, 17) for cap in LEVELS},
            'VPR_CORE_WITNESS')
    selected = set(LEVELS) | set(rng.sample([x for x in range(200, 361) if x not in LEVELS], 2))
    extra = [(tag, cap) for tag in range(1, 17) for cap in sorted(selected)]
    rng.shuffle(extra)
    return list(dict.fromkeys(rows + extra)), [4*len(selected)] * 4


def _visit(log, at, size, kind, prev):
    op, read = next(log), next(log)
    v._context(op, at, '0x414f826d' + v._word(size) + v._word(kind))
    require(op['ret'] == '0x', 'VPR_ACTION_RETURN')
    a = v._state(read, at, True, False)
    gain = a[0] - prev[0]
    delta = v.START + at - prev[8]
    require(gain == min(prev[2], prev[1]*delta//D) and gain > 0, 'VPR_BURN')
    left = prev[2] - gain
    if kind in (0, 3):
        logs = v._withdraw_logs(gain, prev[3], left, prev[5])
        if kind == 0:
            logs += v._deposit_logs(size, 10*size)
        require(a[3] == 0 and a[2] == (size if kind == 0 else 0), 'VPR_RESET')
    else:
        logs = v._claim_logs(gain)
        if kind == 1:
            topup = size - left
            require(0 < topup <= prev[7] and a[7] + topup == prev[7], 'VPR_FUNDED')
            logs.extend([v._event('Transfer', 0, int(v.OWNER, 16), topup),
                         v._event('Deposit', int(v.OWNER, 16), topup)])
        require(a[2] == (size if kind == 1 else left) and
                a[3] == prev[3]+gain and a[5] == prev[5], 'VPR_CLAIM')
    require(op['logs'] == logs and a[8] == (0 if kind == 3 else v.START+at)
            and a[5] == (0 if kind == 3 else 10*size), 'VPR_POSITION')
    return a


def check_reference(w, row):
    mode, n, cap = _row(w)
    require(row['row'] == w and len(row['log']) == 2*(1+n*(1+int(mode == 1))),
            'VPR_CALL_COUNT')
    log = iter(row['log'])
    size = cap*U//10
    # check_setup independently binds these nine initial values to the deployment.
    initial = [0, 100*U, 100*U, 0, 0, 1000*U, 0, 0, v.START]
    first = _visit(log, Q, size, 0, initial)
    require(first[0] == 25*U and first[7] == 75*U-size, 'VPR_QUARTER')
    a = first
    for i in range(1, n+1):
        left = Q + (i-1)*(D-Q)//n
        if mode == 1:
            a = _visit(log, left+1, size, 2, a)
        at = Q + i*(D-Q)//n - int(i == n and mode != 3)
        kind = (3 if i == n else 0) if mode == 2 else (2 if i == n else 1)
        a = _visit(log, at, size, kind, a)
    observed = [a[16]-v.START, first[6]//U, a[5]//U, int(a[0] >= 49*U),
                *_digits(a[0]), *_digits(a[2]), *_digits(a[3]), *_digits(a[7])]
    require(all(type(s) is int and 0 <= s < 2**53 for s in row['result'])
            and row['result'] == observed, 'VPR_EXACT_OBSERVATIONS')


def coverage(rows, outs):
    counts, records = [0]*4, {}
    for w, result in zip(rows, outs, strict=True):
        mode, n, cap = _row(w)
        key = tuple(w)
        require(key not in records and result[0] == D-int(mode != 3)
                and result[1] == 1000-cap and result[2] == (0 if mode == 2 else cap),
                'VPR_MODE')
        counts[mode] += 1
        records[key] = result
    require({(tag, cap) for tag in range(1, 17) for cap in LEVELS} <= records.keys(),
            'VPR_LADDER')
    for i, limit in enumerate((321, 270, 252, 243), start=1):
        require(records[i, limit-1][3] == 0 and records[i, limit][3] == 1,
                'VPR_NEIGHBORS')
    require(records[3, 250][3] == 0 and records[4, 250][3] == 1 and
            records[13, 320][4:6] == [49000000000, 0] and
            records[1, 320][3] == 0 and records[12, 250][3] == 0 and
            records[6, 270][10:] != records[2, 270][10:], 'VPR_CONTROLS')
    return counts


def check_sources(domain, raw):
    require(domain['observations'] == FIELDS and domain['entry'] == 'Vester'
            and domain['anchors'] == [f'VEST{i:02}' for i in range(1, 12)], 'VPR_BINDING')
    require(raw['fork'] == 'shanghai' and raw['compiler'].startswith('0.6.12+commit.27d51765'),
            'VPR_COMPILER')
    refs = C/'refs'
    anchors = {s['id']:s for s in load(C/'sources.json')}
    files = {'solc0612/soljson.js': v.COMPILER}
    for key in domain['anchors']:
        src = anchors[key]
        local = 'VEST/upstream/' + src['locator']
        data = (refs/local).read_bytes()
        require(src['url'] == 'https://raw.githubusercontent.com/gmx-io/gmx-contracts/' +
                v.REV + '/' + src['locator'] and len(data) == src['bytes']
                and h(data) == src['raw_sha256'], 'VPR_UPSTREAM')
        files[local] = h(data)
    for f in ('vpr-run.cjs', 'lead.json', 'VestFixture.sol'):
        files['VPR/'+f] = h((refs/'VPR'/f).read_bytes())
    require(raw['files'] == files and raw['source'] == files['VPR/VestFixture.sol'],
            'VPR_EXACT_PINS')
    lock = load(refs/'package-lock.json')['packages']
    solc = lock['node_modules/solc0612']
    require(load(refs/'package.json')['dependencies']['solc0612'] ==
            lock['']['dependencies']['solc0612'] == 'npm:solc@0.6.12'
            and solc['name'] == 'solc' and solc['version'] == '0.6.12'
            and solc['integrity'] == v.SRI, 'VPR_SOLC')
    lead = load(refs/'VPR/lead.json')
    edition = load(C/'editions/VPR-FREE.json')
    require(edition['formalizes'] == lead['id'] == 'VPR' and edition['lead_digest'] == h(lead)
            and edition['root'] == 'ROOT-VPR', 'VPR_LEAD')
    v.check_setup(raw)
