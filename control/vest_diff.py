"""Remote VEST-CAP evidence bindings and a separate integer ledger projection."""
from dataclasses import dataclass, replace
import hashlib
import random
import re

from common import C, h, load, require

UNIT = 10**18
CENT = UNIT // 100
DURATION = 365 * 86400
SLOT = DURATION // 100
MUTANTS = "BALANCE_BASE CARRY_CREDIT SHORTEN GROSS_RELEASE NO_ROLLBACK WITHDRAW_EVENT REBASE_PAIR ZERO_DEPOSIT WHOLE_REWARD DOUBLE_TIME DISCARD_ESCROW"


@dataclass
class Account:
    escrow: int = 100 * UNIT
    pair: int = 1000 * UNIT
    collected: int = 0
    balance: int = 0
    cumulative: int = 0
    claimed: int = 0
    reserved: int = 0
    last: int = 0


def _deposit(a, amount, now):
    if amount == 0:
        raise ValueError("ZERO")
    if not 0 < amount <= a.escrow:
        raise ValueError("BALANCE")
    a.escrow -= amount
    a.balance += amount
    target = a.balance * (1000 * UNIT) // (100 * UNIT)
    extra = max(0, target - a.reserved)
    if extra > a.pair or a.balance + a.cumulative > 100 * UNIT:
        raise ValueError("SCOPE")
    a.pair -= extra
    a.reserved += extra
    a.last = now


def _claim(a, now, term, mut):
    base = a.balance if mut == "BALANCE_BASE" else a.balance + a.cumulative
    released = min(a.balance, base * (now - a.last) // term)
    a.balance -= released
    a.cumulative += released
    a.last = now
    payment = a.cumulative - a.claimed
    a.collected += payment
    a.claimed += payment


def _withdraw(a, now, term, mut):
    _claim(a, now, term, mut)
    if a.balance + a.cumulative == 0:
        raise ValueError("EMPTY")
    event = a.cumulative
    a.pair += a.reserved
    a.escrow += a.balance
    a.reserved = a.balance = a.cumulative = a.claimed = a.last = 0
    return event


def _scale(v, unit=CENT):
    n, rem = divmod(v, unit)
    if n < 0 or rem:
        raise ValueError("PRECISION")
    return n


def predict(w, mut=""):
    t, z = w
    if not (type(t) is int and type(z) is int and 1 <= t <= 50 and 0 <= z <= 100):
        raise ValueError("VEST_DOMAIN")
    if mut and mut not in MUTANTS.split():
        raise ValueError("VEST_MUTATION")
    a = Account()
    _deposit(a, 100 * UNIT, 0)
    before = replace(a)
    at, term, failed = t * SLOT * (2 if mut == "DOUBLE_TIME" else 1), DURATION, 0
    transient = a.pair
    if z == 0:
        _claim(a, at, DURATION, mut)
        if mut == "REBASE_PAIR":
            a.reserved = a.balance * 10
            a.pair = 1000 * UNIT - a.reserved
    else:
        prior = _withdraw(a, at, DURATION, mut)
        transient = a.pair
        if z != 100 or mut == "ZERO_DEPOSIT":
            try:
                _deposit(a, (100 - z) * UNIT, at)
            except ValueError as exc:
                if str(exc) != "BALANCE" and not (str(exc) == "ZERO" and mut == "ZERO_DEPOSIT"):
                    raise
                failed = 1
                if mut != "NO_ROLLBACK":
                    a = before
            else:
                if mut == "DISCARD_ESCROW":
                    a.escrow = 0
                if mut == "CARRY_CREDIT":
                    a.cumulative = a.claimed = prior
                if mut == "SHORTEN":
                    term -= at
    mid = replace(a)
    event = 0
    if a.balance + a.cumulative:
        event = _withdraw(a, DURATION, term, mut)
    last = event if mut == "WITHDRAW_EVENT" else a.collected - mid.collected
    if mut == "WHOLE_REWARD":
        last = last // UNIT * UNIT
    free = transient if mut == "GROSS_RELEASE" and not failed else mid.pair
    return [
        failed, _scale(mid.collected), _scale(mid.balance + mid.cumulative),
        _scale(mid.balance), _scale(mid.cumulative), _scale(mid.claimed),
        _scale(mid.reserved, UNIT), _scale(free, UNIT), _scale(mid.escrow),
        _scale(last), _scale(mid.collected + last), _scale(a.escrow), _scale(a.pair, UNIT)
    ]


START = 1700000000
CALLER = '0x0000000000000000000000000000000000001003'
# The first CREATE by CALLER and the fourth CREATE by its new contract.
OWNER = '0x11ec24a407a007edf98efc05684210398b9f65f7'
VESTER = '0xb36ce74c4e75ed77ebc30e0fe3b10ef472837643'
MAX = 100 * UNIT
PAIR = 1000 * UNIT
STRATA = [50, 50, 97, 244]
FIELDS = ('reverted firstTransfer midBase midBalance midCumulative midClaimed '
          'midPairLocked midPairFree midEscrowWallet lastTransfer totalTransfer '
          'finalEscrowWallet finalPairWallet').split()
REV = 'fe55c4ba8911ae2378b50bfb9bece5ee50cf2af8'
COMPILER = '3e1956c550ca48e289044c7c0bd892403081b4b5e17e77ce707c815ce6c4228f'
SRI = 'sha512-Lm0Ql2G9Qc7yPP2Ba+WNmzw2jwsrd3u4PobHYlSOxaut3TtUbj9+5ZrT6f4DUpNPEoBaFUOEg9Op9C0mk7ge9g=='
# Ethereum Keccak-256 of canonical signatures, not FIPS SHA3-256.
TOPIC = {
    'Transfer': '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef',
    'PairTransfer': '0x659523c479d006050ebc0d0e48fea36d1b2c5d45b2f31402ac6f8671fc84cc04',
    'Withdraw': '0xf279e6a1f5e320cca91135676d9cb6e44ca8a08c0b88342bcdb1144f6511b568',
    'Claim': '0x47cee97cb7acd717b3c0aa1435d004cd5b3c8c57d70dbceb4e4458bbd60e39d4',
    'Deposit': '0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c'
}


def _buckets():
    # z=0 keeps the old position. z=t redeposits all returned E.
    normal = {(t, 0) for t in range(1, 51)}
    edge = {(t, t) for t in range(1, 51)}
    rollback = {(t, z) for t in range(2, 51) for z in (1, t-1)}
    sequence = {(t, z) for t in range(1, 51)
                for z in (100, t+1, 50, 2*t) if t < z <= 100}
    sequence.update((50, z) for z in range(51, 101))
    sequence.add((25, 40))
    return normal, edge, rollback, sequence


def generated(seed, domain):
    groups = _buckets()
    require(list(map(len, groups)) == STRATA, 'VEST_PARTITION')
    mandatory = list(map(tuple, domain['witness']))
    universe = set.union(*groups)
    require(len(universe) == sum(STRATA) and set(mandatory) <= universe, 'VEST_MANDATORY')
    rng = random.Random(int(seed, 16))
    rows = mandatory.copy()
    for group in groups:
        chunk = sorted(group)
        rng.shuffle(chunk)
        rows.extend(chunk)
    return list(dict.fromkeys(rows)), STRATA.copy()


def _hex(raw, count=None):
    require(isinstance(raw, str) and re.fullmatch(r'0x(?:[0-9a-f]{2})+', raw), 'VEST_HEX')
    if count is not None:
        require(len(raw) == 2 + 64 * count, 'VEST_WIDTH')
    return raw[2:]


def _word(n):
    require(type(n) is int and 0 <= n < 2**256, 'VEST_WORD')
    return format(n, '064x')


def _data(*args):
    return '0x' + ''.join(map(_word, args))


def _event(name, *args):
    topics = [TOPIC[name]]
    if name in ('Transfer', 'PairTransfer'):
        topics += [_data(args[0]), _data(args[1])]
        args = args[2:]
    return [VESTER, topics, _data(*args)]


def _deposit_logs(amount, locked):
    owner = int(OWNER, 16)
    return [_event('Transfer', 0, owner, amount),
            _event('PairTransfer', 0, owner, locked),
            _event('Deposit', owner, amount)]


def _claim_logs(amount):
    owner = int(OWNER, 16)
    return [_event('Transfer', owner, 0, amount), _event('Claim', owner, amount)]


def _withdraw_logs(receipt, previous, leftover, locked):
    owner = int(OWNER, 16)
    # _burn emits Transfer even for an exhausted balance of zero.
    return _claim_logs(receipt) + [
        _event('PairTransfer', owner, 0, locked),
        _event('Transfer', owner, 0, leftover),
        _event('Withdraw', owner, previous + receipt, leftover)
    ]


def _context(op, at, data, success=True, dest=OWNER):
    require(op['who'] == CALLER and op['to'] == dest and op['t'] == at and
            op['data'] == data and op['ok'] is success and
            re.fullmatch(r'[1-9][0-9]*', op['gas']) and int(op['gas']) <= 18000000,
            'VEST_CALL_CONTEXT')


def _state(op, at, did_act, done):
    _context(op, at, '0x2778c334')
    require(op['logs'] == [], 'VEST_READ_LOG')
    body = _hex(op['ret'], 22)
    a = [int(body[j:j+64], 16) for j in range(0, len(body), 64)]
    require(a[14:19] == [DURATION, START, START+at, int(did_act), int(done)], 'VEST_CLOCK')
    require(a[19:21] == [MAX, PAIR] and a[21]*a[19] == a[2]*a[20], 'VEST_TRACKER')
    require(a[5] == a[9] == a[10] and a[5]+a[6] == PAIR, 'VEST_PAIR_CUSTODY')
    require(a[1] == a[2]+a[3] and a[3] == a[4] and a[2] == a[11] == a[12], 'VEST_BASE')
    require(a[0]+a[13] == MAX and a[0]+a[2]+a[7] == MAX, 'VEST_ASSET_FLOW')
    return a


def check_setup(raw):
    require(len(raw['setup']) == 4, 'VEST_SETUP_SIZE')
    deploy, lookup, begin, read = raw['setup']
    _context(deploy, 0, deploy['data'], dest='CREATE')
    _context(lookup, 0, '0x7c2efcba')
    _context(begin, 0, '0xbe9a6555')
    require(deploy['logs'] == lookup['logs'] == [] and
            lookup['ret'] == _data(int(VESTER, 16)), 'VEST_NESTED_ADDRESS')
    nested = deploy['nested']
    require(nested['address'] == VESTER, 'VEST_RUNTIME_OWNER')
    codes = {'VestFixture': deploy['data'], 'VestFixtureRuntime': deploy['ret'],
             'Vester': nested['init'], 'VesterRuntime': nested['runtime']}
    require(raw['programs'] == {k: hashlib.sha256(_hex(v).encode('ascii')).hexdigest()
                               for k,v in codes.items()}, 'VEST_BYTECODE_DIGEST')
    require(begin['ret'] == '0x' and begin['logs'] == _deposit_logs(MAX, PAIR), 'VEST_DEPOSIT')
    a = _state(read, 0, False, False)
    require(a[:9] == [0, MAX, MAX, 0, 0, PAIR, 0, 0, START], 'VEST_INITIAL')


def check_reference(w, row):
    t, z = w
    require(type(t) is int and type(z) is int and 1 <= t <= 50 and 0 <= z <= 100, 'VEST_DOMAIN')
    require(row['row'] == w and len(row['log']) == 4, 'VEST_TRACE')
    action, middle, finish, terminal = row['log']
    at = t * SLOT
    ok = not 0 < z < t
    _context(action, at, '0x414f826d' + _word(t) + _word(z), ok)
    _context(finish, DURATION, '0xd56b2889')
    m = _state(middle, at, ok, False)
    n = _state(terminal, DURATION, ok, True)
    if not ok:
        balance_error = '0x08c379a0' + _word(32) + _word(7) + b'BALANCE'.hex().ljust(64, '0')
        require(action['ret'] == balance_error and not action['logs'], 'VEST_REVERT_BYTES')
        require(m[:9] == [0, MAX, MAX, 0, 0, PAIR, 0, 0, START], 'VEST_ROLLBACK')
    else:
        require(action['ret'] == '0x' and m[8] == (0 if z == 100 else START+at), 'VEST_LAST_TIME')
        if z == 0:
            logs = _claim_logs(m[0])
            require(m[5] == PAIR and m[5] > m[21] and m[0] == m[3], 'VEST_CLAIM_ONLY')
        else:
            require(m[2] == (100-z)*UNIT and m[3] == m[4] == 0 and m[5] == m[21], 'VEST_REDEPOSIT')
            logs = _withdraw_logs(m[0], 0, MAX-m[0], PAIR)
            if z < 100:
                logs += _deposit_logs(m[2], m[5])
        require(action['logs'] == logs, 'VEST_MID_EVENTS')
    require(n[1:6] == [0]*5 and n[6] == PAIR and n[8] == 0, 'VEST_CLOSED')
    last = n[0] - m[0]
    if m[1] == 0:
        require(z == 100 and last == 0 and m[7] == n[7], 'VEST_NO_SECOND_EXIT')
        logs = []
    else:
        require(last > 0 and last+n[7]-m[7] == m[2], 'VEST_CLOSE_LEDGER')
        logs = _withdraw_logs(last, m[3], n[7]-m[7], m[5])
    require(finish['ret'] == '0x' and finish['logs'] == logs, 'VEST_CLOSE_EVENTS')
    out = [int(not ok), *map(_scale, m[:5]), _scale(m[5], UNIT), _scale(m[6], UNIT),
           _scale(m[7]), _scale(last), _scale(n[0]), _scale(n[7]), _scale(n[6], UNIT)]
    require(all(type(v) is int for v in row['result']) and out == row['result'], 'VEST_RAW_FIELDS')


def coverage(rows, outs):
    seen = {}
    counts = [0,0,0,0]
    for w, out in zip(rows, outs, strict=True):
        t,z = w
        key = (t,z)
        require(key not in seen, 'VEST_DUPLICATE')
        seen[key] = out
        actual = 2 if out[0] else 0 if out[7] == 0 else 1 if out[8] == 0 else 3
        expected = 0 if z == 0 else 1 if z == t else 2 if z < t else 3
        require(actual == expected, 'VEST_OBSERVED_BUCKET')
        counts[actual] += 1
    require(set.union(*_buckets()).issubset(seen) and
            all(a >= b for a,b in zip(counts, STRATA, strict=True)), 'VEST_CORE_GRID')
    # These are observations of the replayed schedules only. The Lean target
    # quantifies over every feasible alternative, including unexecuted rows.
    for r in range(1,101):
        hit = seen[min(r,50), r]
        feasible = [o[10] for o in seen.values() if not o[0] and o[7] >= 10*r]
        require(not hit[0] and hit[7] == 10*r and
                hit[10] == max(feasible) == 10000 - r*(100-min(r,50)), 'VEST_ATTAINMENT')
    require([seen[w][10] for w in [(1,1),(49,49),(50,50),(50,51),(50,100)]] ==
            [9901,7501,7500,7450,5000], 'VEST_KINK')
    require(seen[50,0][1] == seen[50,50][1] == 5000 and
            seen[50,0][7] == 0 and seen[50,50][7] == 500 and
            seen[50,0][10] == 10000 and seen[50,49][0] == 1 and
            seen[50,49][10] == 10000, 'VEST_ALTERNATIVES')
    return counts


def check_sources(domain, raw):
    require(domain['observations'] == FIELDS and domain['entry'] == 'Vester', 'VEST_FIELD_ORDER')
    require(raw['fork'] == 'shanghai' and raw['compiler'].startswith('0.6.12+commit.27d51765'),
            'VEST_COMPILER')
    require(domain['anchors'] == [f'VEST{i:02}' for i in range(1,12)], 'VEST_ANCHORS')
    anchors = {v['id']:v for v in load(C/'sources.json')}
    refs = C/'refs'
    files = {'solc0612/soljson.js': COMPILER}
    for name in ('VestFixture.sol','vest-run.cjs','lead.json'):
        files['VEST/'+name] = h((refs/'VEST'/name).read_bytes())
    for key in domain['anchors']:
        source = anchors[key]
        locator = source['locator']
        require(source['url'] == 'https://raw.githubusercontent.com/gmx-io/gmx-contracts/' +
                REV + '/' + locator, 'VEST_SOURCE_URI')
        relative = 'VEST/upstream/' + locator
        content = (refs/relative).read_bytes()
        require(len(content) == source['bytes'] and h(content) == source['raw_sha256'],
                'VEST_SOURCE_BODY')
        files[relative] = source['raw_sha256']
    require(raw['files'] == files and raw['source'] == files['VEST/VestFixture.sol'], 'VEST_INPUT_PINS')
    lock = load(refs/'package-lock.json')['packages']
    package = lock['node_modules/solc0612']
    require(load(refs/'package.json')['dependencies']['solc0612'] ==
            lock['']['dependencies']['solc0612'] == 'npm:solc@0.6.12' and
            package['name'] == 'solc' and package['version'] == '0.6.12' and
            package['integrity'] == SRI, 'VEST_PACKAGE_LOCK')
    lead = load(refs/'VEST'/'lead.json')
    edition = load(C/'editions'/'VEST-CAP.json')
    require(edition['formalizes'] == lead['id'] == 'VEST' and
            edition['lead_digest'] == h(lead) and edition['root'] == 'ROOT-VEST',
            'VEST_LEAD')
    check_setup(raw)
