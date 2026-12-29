"""YRD-GRID. Imported only by the frozen remote controller. No network access."""
from common import C, h, load, require
import random
import re

U = 10**6
TOTAL = 2200 * U
DEBT = 1000 * U
OWNER, SINK, MANAGER = 4097, 4098, 4099
ZERO_STATE = [0, 0, 200 * U, DEBT, DEBT]
MUTANTS = 'ORDER IDLE LOSS PREFIX STRICT GROSS ROLLBACK LIMIT WHOLE DEBT NOMINAL'
LOCKS = ('bootstrap.txt', 'requirements.txt', 'install.sh', 'lock.json')
REDEEM = 'redeem(uint256,address,address,uint256,address[])'
TRANSFER = 'Transfer(address,address,uint256)'
WITHDRAW = 'Withdraw(address,address,address,uint256,uint256)'
UPDATE = 'DebtUpdated(address,uint256,uint256)'
BALANCE = 'balanceOf(address)'
START = 1700000000


def boundaries(q):
    return 392 <= q <= 408 or 1992 <= q <= 2008


def generated(seed, domain):
    # Independent buckets, each with 40 new cases after all mandatory rows.
    rng = random.Random(int(seed, 16))
    first = list(map(tuple, domain['witness']))
    retained = set(first)
    first += [row for row in ((0, 1), (2201, 1), (400, 1), (201, 1), (1998, 0), (2001, 1)) if row not in retained]
    retained.update(first)
    groups = [[], [], [], []]
    for q in range(1, 2201):
        for order in (0, 1):
            w = (q, order)
            if w in retained:
                continue
            if q <= 200:
                groups[0].append(w)
            elif boundaries(q):
                groups[1].append(w)
            elif order == 0 and 409 <= q <= 1991:
                groups[2].append(w)
            elif q > 1200 and (order == 1 or q > 2008):
                groups[3].append(w)
    samples = [sorted(rng.sample(group, 40)) for group in groups]
    return first + [v for group in samples for v in group], [len(group) for group in samples]


def coverage(rows, outputs):
    counts = [0, 0, 0, 0]
    require(len({tuple(w) for w in rows}) == len(rows), 'YRD_DUPLICATE')
    for (q, order), (g, burned, paid, idle, da, db) in zip(rows, outputs, strict=True):
        if 1 <= q <= 200 and g == 0 and burned == paid == q * U and da == db == DEBT:
            counts[0] += 1
        elif boundaries(q) and g in (0, 1):
            counts[1] += 1
        elif 409 <= q <= 1991 and order == 0 and g == 1 and [burned, paid, idle, da, db] == ZERO_STATE:
            counts[2] += 1
        elif q > 1200 and g == 0 and da < DEBT and db < DEBT and idle == 0:
            counts[3] += 1
    require(min(counts) >= 40 and sum(counts) <= len(rows), 'YRD_ACTUAL_BUCKETS')
    return counts


def predict(w, mut=''):
    q, order = w
    require(type(q) is int and type(order) is int and 0 <= q <= 2201 and order in (0, 1), 'YRD_DOMAIN')
    require(not mut or mut in MUTANTS.split(), 'YRD_MUTANT')
    if q == 0:
        return [2] + ZERO_STATE
    if q > 2200 and mut != 'LIMIT':
        return [3] + ZERO_STATE
    order ^= int(mut == 'ORDER')
    idle = (0 if mut == 'IDLE' else 200) * U
    need = max(q * U - idle, 0)
    due = q * U
    debt = [DEBT, DEBT]
    for leg in (order, 1 - order):
        nominal = min(debt[leg], need)
        assets = (1000 if leg or mut == 'LOSS' else 900) * U
        value, rem = divmod(nominal * assets, debt[leg])
        loss = nominal - value + int(rem != 0 and value > 0)
        if mut == 'WHOLE':
            loss = loss // U * U
        due -= loss
        debt[leg] -= nominal - (loss if mut == 'DEBT' else 0)
        need -= nominal
        if mut == 'PREFIX' and q * U - due > (q * U - need) * 500 // 10000:
            return [1] + ZERO_STATE
    allowed = q * U * 500 // 10000
    if q * U - due > allowed or (mut == 'STRICT' and q * U - due == allowed):
        if mut == 'ROLLBACK':
            return [1, 0, 0, 0] + debt
        return [1] + ZERO_STATE
    burned = due if mut == 'NOMINAL' else q * U
    return [0, burned, q * U if mut == 'GROSS' else due, max(idle - q * U, 0)] + debt


def _words(data):
    require(data.startswith('0x') and len(data) % 64 == 2, 'YRD_WORD_LAYOUT')
    return [int(data[k:k + 64], 16) for k in range(2, len(data), 64)]


def _addr(ctx, name):
    return int(ctx[name], 16)


def _call(ctx, op, source, target, signature, args, outputs=None, view=False):
    selectors = ctx['selectors']
    if '(' not in signature:
        signature, = [s for s in selectors if s.startswith(signature + '(')]
    require(op['data'][:10] == selectors[signature] and _words('0x' + op['data'][10:]) == args, 'YRD_CALLDATA_' + signature)
    require(op['t'] == 0 and int(op['who'], 16) == source and int(op['to'], 16) == target, 'YRD_CALLER_' + signature)
    if outputs is not None:
        require(op['ok'] and _words(op['ret']) == outputs, 'YRD_RETURN_' + signature)
    if view:
        require(op['ok'] and not op['logs'], 'YRD_VIEW_' + signature)


def _event(ctx, address, signature, indexed, values):
    return (address, ctx['topics'][signature], indexed, values)


def _events(op):
    return [(int(address, 16), topics[0], [int(t, 16) for t in topics[1:]], _words(data))
            for address, topics, data in op['logs']]


def _state(ctx, ops):
    v, token, a, b = [_addr(ctx, name) for name in ('vault', 'token', 'legA', 'legB')]
    reads = [(v, BALANCE, [OWNER]), (token, BALANCE, [OWNER]), (v, 'totalIdle()', []),
             (v, 'strategies(address)', [a]), (v, 'strategies(address)', [b]),
             (token, BALANCE, [v]), (v, 'totalDebt()', []), (v, 'totalSupply()', []),
             (token, BALANCE, [a]), (token, BALANCE, [b])]
    data = []
    for op, (target, fn, args) in zip(ops, reads, strict=True):
        _call(ctx, op, MANAGER, target, fn, args, view=True)
        data.append(_words(op['ret']))
    (shares,), (paid,), (idle,), sa, sb, (loose,), (debt,), (supply,), (ca,), (cb,) = data
    require(sa == [START, START, sa[2], DEBT] and sb == [START, START, sb[2], DEBT], 'YRD_ACTIVATION')
    da, db = sa[2], sb[2]
    require(da <= DEBT and db <= DEBT and shares <= TOTAL, 'YRD_BOUNDS')
    require(loose == idle and da + db == debt and idle + debt == shares == supply, 'YRD_LEDGER')
    require(10 * ca == 9 * da and cb == db and ca + cb + loose + paid == 2100 * U, 'YRD_CASH')
    return [TOTAL - shares, paid, idle, da, db]


def check_setup(raw):
    files, programs, ops, ctx = raw['files'], raw['programs'], raw['setup'], raw['yrd']
    require(raw['fork'] == 'shanghai' and '0.7.6+' in raw['compiler'] and
            re.search(r'vyper 0\.3\.10(?:\+|$)', raw['compiler']), 'YRD_ENGINE')
    require(set(programs) == {'VaultV3', 'YrdFactory', 'YrdLeg', 'YrdAsset'}, 'YRD_PROGRAMS')
    require(raw['source'] == files['YRD.sol'] and len(files['VaultV3.abi']) == 64, 'YRD_FIXTURE')
    for name in ['YRD.sol', 'YRD01.vy', 'yearn.cjs', 'LICENSE.Yearn', 'package-lock.json'] + ['../toolchain/yrd/' + s for s in LOCKS]:
        require(h((C / 'refs' / name).read_bytes()) == files[name], 'YRD_LOCK_' + name)
    for part in load(C / 'toolchain/yrd/lock.json')['upstream']:
        require(part['sha256'] == files[part['filename']], 'YRD_UPSTREAM')
    require(len(ops) == 43 and all(op['t'] == 0 and op['ok'] for op in ops), 'YRD_BOOT')
    impl, factory, v, token, a, b = [_addr(ctx, key) for key in ('implementation', 'factory', 'vault', 'token', 'legA', 'legB')]
    require(len({impl, factory, v, token, a, b, OWNER, SINK, MANAGER, 0}) == 10, 'YRD_IDENTITIES')
    for i, name, arguments in [(0, 'VaultV3', []), (1, 'YrdFactory', []), (2, 'YrdAsset', [OWNER]),
                               (4, 'YrdLeg', [token, v]), (5, 'YrdLeg', [token, v])]:
        op = ops[i]
        body = op['data'][2:]
        tail = ''.join('%064x' % x for x in arguments)
        require(op['to'] == 'CREATE' and int(op['who'], 16) == MANAGER and body.endswith(tail), 'YRD_DEPLOY')
        require(h(body[:len(body) - len(tail)].encode('ascii')) == programs[name], 'YRD_BYTECODE_' + name)
    _call(ctx, ops[3], MANAGER, factory, 'create(address,address)', [impl, token], [v])
    _call(ctx, ops[6], MANAGER, v, 'set_role', [MANAGER, 449], [])
    _call(ctx, ops[7], MANAGER, v, 'set_deposit_limit(uint256,bool)', [TOTAL, 0], [])
    _call(ctx, ops[8], OWNER, token, 'approve(address,uint256)', [v, TOTAL], [1])
    _call(ctx, ops[9], OWNER, v, 'deposit(uint256,address)', [TOTAL, OWNER], [TOTAL])
    require(_event(ctx, token, TRANSFER, [OWNER, v], [TOTAL]) in _events(ops[9]), 'YRD_DEPOSIT')
    for k, leg in [(10, a), (13, b)]:
        _call(ctx, ops[k], MANAGER, v, 'add_strategy(address,bool)', [leg, 1], [])
        _call(ctx, ops[k + 1], MANAGER, v, 'update_max_debt_for_strategy(address,uint256)', [leg, DEBT], [])
        _call(ctx, ops[k + 2], MANAGER, v, 'update_debt(address,uint256,uint256)', [leg, DEBT, 0], [DEBT])
        logs = _events(ops[k + 2])
        require(_event(ctx, token, TRANSFER, [v, leg], [DEBT]) in logs and
                _event(ctx, v, UPDATE, [leg], [0, DEBT]) in logs, 'YRD_ALLOCATION')
    _call(ctx, ops[16], MANAGER, a, 'applyLoss(address)', [SINK], [])
    require(_events(ops[16]) == [_event(ctx, token, TRANSFER, [a, SINK], [100 * U])], 'YRD_LOSS_TRANSFER')
    initial = [(c, 'decimals()', [], 6) for c in (token, v, a, b)]
    initial += [(token, 'totalSupply()', [], TOTAL), (token, BALANCE, [SINK], 100 * U),
                (a, BALANCE, [v], DEBT), (b, BALANCE, [v], DEBT),
                (v, 'use_default_queue()', [], 0), (v, 'auto_allocate()', [], 0),
                (v, 'deposit_hook()', [], 0), (v, 'withdraw_hook()', [], 0),
                (v, 'profitMaxUnlockTime()', [], 0), (v, 'totalAssets()', [], TOTAL),
                (v, 'asset()', [], token), (v, 'role_manager()', [], MANAGER)]
    for op, (target, fn, args, val) in zip(ops[17:33], initial, strict=True):
        _call(ctx, op, MANAGER, target, fn, args, [val], view=True)
    require(_state(ctx, ops[33:]) == ZERO_STATE, 'YRD_SNAPSHOT')
    return ctx


def check_reference(w, row, ctx):
    ops = row['log']
    require(row['row'] == w and len(ops) == 11, 'YRD_CALL_COUNT')
    op = ops[0]
    q, order = w
    require(0 <= q <= 2201 and order in (0, 1), 'YRD_DOMAIN')
    v, token, a, b = [_addr(ctx, name) for name in ('vault', 'token', 'legA', 'legB')]
    legs = [a, b] if order == 0 else [b, a]
    _call(ctx, op, OWNER, v, REDEEM, [q * U, OWNER, OWNER, 500, 160, 2] + legs)
    state = _state(ctx, ops[1:])
    burned, paid, idle, da, db = state
    if op['ok']:
        guard = 0
        require(_words(op['ret']) == [paid] and burned == q * U, 'YRD_REDEEM_RESULT')
        events = []
        for leg in legs:
            new = da if leg == a else db
            delta = DEBT - new
            if delta:
                asset_amount = 9 * delta // 10 if leg == a else delta
                events.extend([_event(ctx, leg, TRANSFER, [v, 0], [delta]),
                               _event(ctx, token, TRANSFER, [leg, v], [asset_amount]),
                               _event(ctx, v, UPDATE, [leg], [DEBT, new])])
        events.extend([_event(ctx, v, TRANSFER, [OWNER, 0], [burned]),
                       _event(ctx, token, TRANSFER, [v, OWNER], [paid]),
                       _event(ctx, v, WITHDRAW, [OWNER, OWNER, OWNER], [paid, burned])])
        require(_events(op) == events, 'YRD_MOVEMENT_CHAIN')
    else:
        raw = bytes.fromhex(op['ret'][2:])
        require(not op['logs'] and raw[:4].hex() == '08c379a0' and int.from_bytes(raw[4:36], 'big') == 32, 'YRD_REVERT')
        size = int.from_bytes(raw[36:68], 'big')
        reasons = {b'too much loss': 1, b'no shares to redeem': 2, b'insufficient shares to redeem': 3}
        guard = reasons.get(raw[68:68 + size])
        require(guard is not None and len(raw) == 68 + 32 * ((size + 31) // 32) and not any(raw[68 + size:]), 'YRD_REASON')
        require(state == ZERO_STATE, 'YRD_ROLLBACK')
    require(row['result'] == [guard] + state, 'YRD_PROJECTION')


def check_evidence(rows, outputs, mandatory):
    actual = coverage(rows, outputs)
    require(len(rows) >= 192 and len(mandatory) == 26, 'YRD_SAMPLE_SIZE')
    by_input = {tuple(row): values for _, row, values in mandatory}
    checks = {
        (0, 0): [2] + ZERO_STATE, (2201, 0): [3] + ZERO_STATE,
        (200, 0): [0, 200 * U, 200 * U, 0, DEBT, DEBT],
        (201, 0): [0, 201 * U, 200900000, 0, 999 * U, DEBT],
        (399, 0): [0, 399 * U, 379100000, 0, 801 * U, DEBT],
        (400, 0): [0, 400 * U, 380 * U, 0, 800 * U, DEBT],
        (401, 0): [1] + ZERO_STATE, (1200, 0): [1] + ZERO_STATE,
        (1201, 0): [1] + ZERO_STATE, (1999, 0): [1] + ZERO_STATE,
        (2000, 0): [0, 2000 * U, 1900 * U, 0, 0, 200 * U],
        (2001, 0): [0, 2001 * U, 1901 * U, 0, 0, 199 * U],
        (2200, 0): [0, TOTAL, 2100 * U, 0, 0, 0],
        (401, 1): [0, 401 * U, 401 * U, 0, DEBT, 799 * U],
        (999, 1): [0, 999 * U, 999 * U, 0, DEBT, 201 * U],
        (1000, 1): [0, 1000 * U, 1000 * U, 0, DEBT, 200 * U],
        (1200, 1): [0, 1200 * U, 1200 * U, 0, DEBT, 0],
        (1201, 1): [0, 1201 * U, 1200900000, 0, 999 * U, 0],
        (1999, 1): [0, 1999 * U, 1919100000, 0, 201 * U, 0],
        (2200, 1): [0, TOTAL, 2100 * U, 0, 0, 0]
    }
    require(all(by_input.get(w) == expected for w, expected in checks.items()), 'YRD_ADVERSARIAL_REPLAY')
    return actual
