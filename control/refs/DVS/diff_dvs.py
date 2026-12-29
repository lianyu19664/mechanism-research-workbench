"""Remote-only DVS adapter. Slopes are derived separately from the Solidity interpolation."""
from pathlib import Path
import hashlib
import json
import random
import re

from common import require

ROOT = Path(__file__).resolve().parent
MUTANTS = ('JOINT_PRICE COUPLED LAST_SECOND PRIMARY_EDGE PROTOCOL_ONLY AFTER_FEE_TOTAL '
           'WHOLE_AMOUNT TREASURY_MISS MATCH_WRONG_LEG DROP_LOW CHARGE_AGAIN')
E = 1700000000
TIMES = (259200, 259201, 518400, 518401)
CALLERS = (0x1001, 0x1002, 0x1002, 0x1003)
METHODS = {'redeem', 'confirm', 'summary'}
CONFIRM = ['StatusChanged', 'FeeClaimAllocated', 'FeeClaimAllocated', 'ReservedClaimAllocated']
EVENTS = set(CONFIRM) | {'PositionTokenRedeemed'}
BREAKS = (5000, 6000, 10000, 15000, 19000, 20000)
NORMAL = (0, 1, 2, 4, 5, 6, 8, 9, 10)
MIXED = (3, 7, 11, 12, 13, 14)


def bucket(x, u, v):
    if u == v == 2:
        return 2
    if 2 in (u, v):
        edge = 6477 if u == 2 else 18523
        return 1 if abs(x - edge) <= 8 else 3
    return 1 if any(abs(x - edge) <= 6 for edge in BREAKS) else 0


def candidate(r, g):
    if g == 0:
        return r.choice(NORMAL), r.randint(0, 25000)
    if g == 1:
        if r.randrange(2):
            return r.choice(NORMAL), r.choice(BREAKS) + r.randint(-6, 6)
        m = r.choice(MIXED)
        return m, (6477 if m >= 12 else 18523) + r.randint(-8, 8)
    if g == 2:
        return 15, r.randint(0, 25000)
    return r.choice(MIXED), r.randint(0, 25000)


def generated(seed, domain):
    r = random.Random(int(seed, 16))
    rows = list(map(tuple, domain['witness']))
    seen = set(rows)
    require(len(rows) == len(seen), 'DVS_DUPLICATE_WITNESS')
    counts = []
    for g in range(4):
        group = set()
        for _ in range(15000):
            m, x = candidate(r, g)
            u, v = ((0, 1, 1, 2)[i] for i in divmod(m, 4))
            if bucket(x, u, v) != g or (m, x) in seen:
                continue
            seen.add((m, x))
            group.add((m, x))
            if len(group) == 32:
                break
        require(len(group) == 32, 'DVS_GENERATION_BUDGET')
        counts.append(len(group))
        rows.extend(sorted(group))
    return rows, counts


def predict(w, mut=''):
    m, x = w
    require(0 <= m < 16 and 0 <= x <= 25000, 'DVS_DOMAIN')
    k, l = divmod(m, 4)

    def recipient(slot):
        if slot == 2 and mut == 'LAST_SECOND':
            return 2
        if slot == 0 and mut == 'PRIMARY_EDGE':
            return 1
        if 3 in (k, l) and mut == 'COUPLED':
            return 2
        return (0, 1, 1, 2)[slot]

    u, v = recipient(k), recipient(l)
    a = 19000 if u == 2 and mut != 'JOINT_PRICE' else x
    b = 6000 if v == 2 and mut != 'JOINT_PRICE' else x

    def pay(price, start):
        # Both pieces in each 50-unit band have equal slope, 200 gross atoms per tick.
        gross = min(1000000, max(0, (price - start) * 200))

        def net(n):
            factor = 9975 if mut == 'PROTOCOL_ONLY' else 9970
            if mut == 'WHOLE_AMOUNT':
                return 100 * n * factor // 10000
            return 100 * (n * factor // 10000)
        return net(gross), net(1000000 - gross)

    ah, sh = pay(a, 15000)
    bl, sl = pay(b, 5000)
    fee = 49875 if mut == 'AFTER_FEE_TOTAL' else 50000
    claims = [0, 0, 500000]
    for account in (u, v):
        claims[0 if account == 2 and mut == 'TREASURY_MISS' else account] += fee
    joint = ah + (bl if mut == 'MATCH_WRONG_LEG' else 0 if mut == 'DROP_LOW' else sl)
    hurdle = 165000000 if mut == 'CHARGE_AGAIN' else 150000000
    return [m, x, TIMES[k], TIMES[l], u, v, a, b, ah, sh, bl, sl,
            99700000 - ah - sh, 99700000 - bl - sl, claims[2], claims[0], claims[1],
            joint, int(joint >= hurdle), joint // 10]


def packed(*values):
    return '0x' + ''.join(f'{n:064x}' for n in values)


def address(n):
    return f'0x{n:040x}'


def hexstr(v, size):
    return type(v) is str and re.fullmatch('0x[0-9a-f]{' + str(2 * size) + '}', v) is not None


def revert_data(name):
    msg = name.encode('ascii')
    return '0x08c379a0' + packed(32, len(msg))[2:] + msg.ljust(32, b'\x00').hex()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_source(n, record, raw):
    source = ROOT / (Path(record['url']).name + '.src')
    body = source.read_bytes()
    require(record['id'] == n and len(body) == record['bytes'] and
            digest(body) == record['raw_sha256'] == raw['files'][n], 'DVS_SOURCE_BODY')


def check_envelope(raw):
    sources = json.loads((ROOT / 'sources.json').read_bytes())
    require([s['id'] for s in sources] == [f'DVS0{i}' for i in range(1, 9)] and
            raw['family'] == 'DVS' and raw['entry'] == 'ReportPairRef' and raw['expiry'] == E and
            raw['fork'] == 'shanghai' and raw['compiler'].startswith('0.7.6+commit.7338295f.') and
            raw['files'] == {v['id']: v['raw_sha256'] for v in sources} and
            raw['source'] == digest(raw['fixture'].encode()) and
            raw['runner'] == digest((ROOT / 'run.cjs').read_bytes()) and
            raw['assembler'] == digest((ROOT / 'reference.cjs').read_bytes()), 'DVS_BINDING')
    for item in sources:
        check_source(item['id'], item, raw)
    selectors, topics = raw['selectors'], raw['topics']
    require(set(selectors) == METHODS and len(set(selectors.values())) == 3 and
            all(hexstr(v, 4) for v in selectors.values()) and set(topics) == EVENTS and
            len(set(topics.values())) == 4 and all(hexstr(t, 32) for t in topics.values()), 'DVS_ABI')
    require(len(raw['setup']) == 1, 'DVS_SETUP')
    z = raw['setup'][0]
    require(z['method'] == z['to'] == 'CREATE' and z['who'] == address(0x1003) and
            z['ok'] is True and z['t'] == -86400 and z['timestamp'] == E - 86400 and
            z['block'] == 17200000 - 86400 and z['logs'] == [] and
            0 < int(z['gas']) <= 18000000 and hexstr(z['created'], 20) and
            all(re.fullmatch('0x(?:[0-9a-f]{2})+', z[field]) for field in ('data', 'ret')) and
            raw['programs'] == {'ReportPairRef': digest(z['data'][2:].encode())}, 'DVS_DEPLOY')
    for row in raw['raw']:
        for j, op in enumerate(row['log']):
            expected = CONFIRM if j in (2, 5) else ['PositionTokenRedeemed'] if 7 <= j <= 10 else []
            require(op['to'] == z['created'] and op['method'] in METHODS and
                    op['data'][:10] == selectors[op['method']] and
                    [e[1][0] for e in op['logs']] == [topics[e] for e in expected], 'DVS_SIGNATURES')


def check_reference(w, row):
    require(type(w) is list and len(w) == 2 and all(type(v) is int for v in w)
            and row['row'] == w and len(row['log']) == 12, 'DVS_TRACE')
    m, x = w
    require(0 <= m < 16 and 0 <= x <= 25000, 'DVS_DOMAIN')
    ops, out = row['log'], row['result']
    require(type(out) is list and len(out) == 20 and all(type(v) is int and 0 <= v < 2**53 for v in out)
            and out[:2] == w and ops[-1]['ret'] == packed(*out), 'DVS_RESULT')

    def call(j, method, who, t, a, b, reason=None):
        op = ops[j]
        require(op['method'] == method and op['who'] == address(who) and op['t'] == t and
                op['timestamp'] == E + t and op['block'] == 17200000 + t and
                op['ok'] is (reason is None) and op['to'] == ops[0]['to'] and hexstr(op['to'], 20) and
                0 < int(op['gas']) <= 18000000 and hexstr(op['data'], 68) and
                op['data'][10:] == packed(a, b)[2:], 'DVS_CALL')
        if reason:
            require(op['ret'] == revert_data(reason) and op['logs'] == [], 'DVS_REVERT')
        elif method != 'summary':
            require(op['ret'] == '0x', 'DVS_EMPTY_RETURN')
        return op['logs']

    def event(log, topics, values):
        require(len(log) == 3 and log[0] == ops[0]['to'] and hexstr(log[1][0], 32) and
                log[1][1:] == [packed(t) for t in topics] and log[2] == packed(*values), 'DVS_EVENT')

    call(0, 'redeem', 0x1004, 0, 1, 0x2101, 'FinalReferenceValueNotSet')
    keys = sorted([(m // 4, 1), (m % 4, 2)])
    accounts = {0x1001: 0, 0x1002: 0, 0x1006: 0}
    for j, (slot, key) in zip((2, 5), keys, strict=True):
        t, actor = TIMES[slot], CALLERS[slot]
        route = 0 if t <= 259200 else 1 if t <= 518400 else 2
        beneficiary = 0x1006 if route == 2 else actor
        final = x if route != 2 else 19000 if key == 1 else 6000
        if route == 2:
            call(j - 1, 'redeem', 0x1004, t, key, 0x2101 if key == 1 else 0x2202,
                 'FinalReferenceValueNotSet')
        else:
            call(j - 1, 'confirm', 0x1002 if route == 0 else 0x1001, t, key, x * 10**16,
                 'NotDataProvider' if route == 0 else 'NotFallbackDataProvider')
        events = call(j, 'confirm', actor, t, key, x * 10**16)
        require(len(events) == 4 and out[key + 1] == t and out[key + 3] == route and
                out[key + 5] == final, 'DVS_STATUS')
        event(events[0], [3, actor, key], [final * 10**16])
        event(events[1], [key, 0x1006], [250000])
        event(events[2], [key, beneficiary], [50000])
        event(events[3], [key, beneficiary], [0])
        accounts[0x1006] += 250000
        accounts[beneficiary] += 50000
        call(j + 1, 'confirm', actor, t, key, x * 10**16, 'AlreadySubmittedOrConfirmed')
    for j, (who, key, token, index) in enumerate([
            (0x1004, 1, 0x2101, 8), (0x1004, 2, 0x2202, 11),
            (0x1005, 1, 0x2102, 9), (0x1005, 2, 0x2201, 10)], 7):
        events = call(j, 'redeem', who, 518402, key, token)
        require(len(events) == 1, 'DVS_REDEEM_COUNT')
        event(events[0], [key, token, who], [100000000, out[index]])
    require(call(11, 'summary', 0x1003, 518402, m, x) == [], 'DVS_SUMMARY')
    require(out[14:17] == [accounts[i] for i in (0x1006, 0x1001, 0x1002)]
            and out[8] + out[9] + out[12] == 99700000 and out[10] + out[11] + out[13] == 99700000
            and out[12] in (0, 100) and out[13] in (0, 100) and sum(out[8:17]) == 200000000,
            'DVS_CONSERVATION')
    joint = out[8] + out[11]
    require(out[17:] == [joint, int(joint >= 150000000), joint // 10], 'DVS_BUYER')
    a, b = divmod(m, 4)
    require(out[18] == int((a == 3 and b == 3) or (a == 3 and x <= 6477) or
                          (b == 3 and x >= 18523)), 'DVS_PRICE_EDGES')


def coverage(rows, outs, raw, domain):
    counts = [0] * 4
    seen = {}
    for w, out, rec in zip(rows, outs, raw['raw'], strict=True):
        require(rec['row'] == w and rec['result'] == out and tuple(w) not in seen, 'DVS_ROW_LINK')
        seen[tuple(w)] = out
        g = bucket(w[1], out[4], out[5])
        if g == 2:
            require(all(rec['log'][j]['method'] == 'redeem' and rec['log'][j]['t'] == 518401 and
                        rec['log'][j]['ret'] == revert_data('FinalReferenceValueNotSet') and
                        rec['log'][j]['ok'] is False for j in (1, 4)), 'DVS_OPEN_AFTER_EXPIRY')
        if g == 3:
            require(min(out[2:4]) < 518401 == max(out[2:4]), 'DVS_SEQUENCE')
        counts[g] += 1
    require(min(counts) >= 32 and sum(counts) == len(rows), 'DVS_BUCKETS')
    must = set(map(tuple, domain['witness']))
    require(must <= set(seen) and len(seen) >= len(must) + 128, 'DVS_MANDATORY')
    require({(s[2], s[3]) for s in outs} == {(i, j) for i in TIMES for j in TIMES}, 'DVS_CLOCKS')
    for m in range(16):
        defaults = int(m // 4 == 3) + int(m % 4 == 3)
        lo = (0, 79760000, 159520000)[defaults]
        hi = (99700000, 179460000, 159520000)[defaults]
        require({(m, 0), (m, 12500), (m, 20000)} <= must and seen[m, 12500][17] == lo and
                seen[m, 0 if m // 4 == 3 else 20000][17] == hi and
                all(lo <= s[17] <= hi for s in outs if s[0] == m), 'DVS_EXTREMA')
    for m in MIXED:
        fail, pass_ = (6478, 6477) if m >= 12 else (18522, 18523)
        require({(m, fail), (m, pass_)} <= must and
                seen[m, fail][17:] == [149988600, 0, 14998860] and
                seen[m, pass_][17:] == [150008600, 1, 15000860], 'DVS_MIXED_EDGE')
    require(all((0, x + d) in must for x in BREAKS for d in (-1, 0, 1)) and
            seen[15, 12500][8:17] == [79760000, 19940000, 19940000, 79760000,
                                     0, 0, 600000, 0, 0], 'DVS_PAYOUT_EDGES')
    return counts


def audit(job, domain, raw, evidence, kernel, spec):
    require(job['id'] == 'DVS-PAY' and spec['target'] == 'ReportPair.preserved' and
            spec['kind'] == 'FORALL' and domain['entry'] == 'ReportPairRef', 'DVS_SCOPE')
    check_envelope(raw)
    for w, rec in zip(evidence['rows'], raw['raw'], strict=True):
        check_reference(w, rec)
    require(coverage(evidence['rows'], evidence['expected'], raw, domain) == evidence['coverage'],
            'DVS_OBSERVED_COVERAGE')
    targets = {'Task.admit', 'Task.failureIff', 'Task.window', 'Task.execution', 'Task.schedules'}
    if job['meta']['phase'] != 'ADMIT':
        targets.update({'Task.combinations', 'Task.waterfall', 'Task.residue', 'Task.claims',
                        'Task.capital', 'Task.budget', 'Task.guarantee', 'Task.target', 'Task.refute'})
    require(targets <= set(kernel['targets']), 'DVS_REQUIRED_TARGETS')
