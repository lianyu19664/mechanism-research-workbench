"""RP-BURN: independent integer model and raw EVM trace checks for the remote controller."""
from random import Random
from common import C, h, load, require

ETH = 10**18
CENT = ETH // 100
START = 1700000000
WHEN = 1000000
A, B, CALLER = 4097, 4098, 4099
MUTANTS = 'QUEUE TOPUP BUFFER HOLD SIZE EQUAL ROLLBACK VAULT ABANDON MINT PARTIAL'


def generated(seed, domain):
    rng = Random(int(seed, 16))
    mandatory = [tuple(v) for v in domain['witness']]
    used = set(mandatory)
    require(len(used) == len(mandatory) == 24, 'RP_FIXED_INPUTS')
    groups = [[] for _ in range(4)]

    def take(g, n, lo, hi, number):
        choices = [q for q in range(lo, hi + 1) if (n, q) not in used]
        picked = [(n, q) for q in rng.sample(choices, number)]
        groups[g].extend(picked)
        used.update(picked)

    for n, end in enumerate((7600, 5200, 2800, 1000)):
        first = 7200 if n else 7600
        take(0, n, 2, 950, 8)  # both pay from the token's cash
        for limit in (first, end):
            take(1, n, limit - 8, limit, 2)
            take(1, n, limit + 1, limit + 8, 2)
        take(2, n, first + 9, 10000, 8)  # both actually revert
        if n:
            take(3, n, end + 9, first - 9, 8)  # recycle, match, fail
        else:
            take(3, n, 7209, 7591, 8)  # same payment, different draw
    require(len(used) == len(mandatory) + 128, 'RP_STRATA')
    return mandatory + [w for g in groups for w in g], list(map(len, groups))


def predict(w, mut=''):
    n, q = w
    if not (0 <= n <= 3 and 1 <= q <= 10000):
        raise ValueError('RP_DOMAIN')
    require(not mut or mut in MUTANTS.split(), 'RP_MUTANT')
    deposited = 100 * ETH
    issued = deposited - (ETH if mut == 'MINT' else 0)
    amount = q * CENT
    report = 100 * ETH
    quote = amount * report // deposited
    pocket = 3 * 24 * ETH
    node = (8 if mut == 'TOPUP' else 7) * ETH
    top = 31 * ETH
    balance = deposited + 4 * (7 * ETH - top) + n * node
    def burn(v, d, length):
        reserved = length * (0 if mut == 'QUEUE' else top)
        cap = d + max(0, v - reserved)
        accept = quote < cap if mut == 'EQUAL' else quote <= cap
        accept = accept and amount <= issued
        paid = quote if accept else 0
        if mut == 'PARTIAL' and not accept:
            accept, paid = True, cap
        debit = amount if accept or mut == 'ROLLBACK' else 0
        if mut == 'PARTIAL':
            debit = paid
        draw = max(0, paid - d) if mut != 'VAULT' else 0
        return [v//CENT, length*node//CENT, reserved//CENT, cap//CENT, int(accept),
                paid//CENT, (issued-debit)//CENT, draw//CENT], d+draw-paid, v-draw
    before, _, _ = burn(balance, pocket, n)
    ratio = ETH * pocket // report
    target = ETH // (5 if mut == 'BUFFER' else 10)
    retained = pocket * target // ratio
    recycle = 0 if mut == 'HOLD' else pocket - retained
    balance += recycle
    count = min(n, balance // top, 90, 2 + recycle // top)
    if mut == 'SIZE':
        count = min(count, 1)
    balance -= count * top
    remaining = n if mut == 'ABANDON' else n - count
    after, current, final = burn(balance, pocket-recycle, remaining)
    return before + [recycle//CENT, count] + after + [current//CENT, final//CENT]


def _address(addr):
    return '0x%040x' % addr if isinstance(addr, int) else addr


def _words(*values):
    return ''.join('%064x' % (int(w, 16) if isinstance(w, str) else w) for w in values)


def _call(op, dest, method, args=(), *, sender=CALLER, time=WHEN, value=0, tail=''):
    require(op['to'] == dest and op['who'] == _address(sender) and op['t'] == time
            and op['value'] == str(value) and int(op['gas']) > 0, 'RP_CALL_CONTEXT')
    require(op['method'] == method and len(op['data']) >= 10 and op['data'].startswith('0x')
            and op['data'][10:] == _words(*args) + tail, 'RP_CALL_DATA')
    require(type(op['ok']) is bool and len(op['events']) == len(op['logs']), 'RP_LOG_COUNT')


def _read(op, dest, method, args=(), time=WHEN):
    _call(op, dest, method, args, time=time)
    require(op['ok'] and not op['logs'] and len(op['ret']) == 66
            and op['ret'].startswith('0x'), 'RP_READ')
    return int(op['ret'], 16)


def _written(op, count):
    require(op['ok'] and op['ret'] == '0x' and len(op['logs']) == count, 'RP_WRITE')


def _event(op, index, emitter, signature, indexed, values):
    address, topics, data = op['logs'][index]
    require(op['events'][index] == signature and address == emitter and len(topics[0]) == 66
            and topics[1:] == ['0x' + _words(x) for x in indexed]
            and data == '0x' + _words(*values), 'RP_EVENT_' + signature)


QUEUED = 'MinipoolEnqueued(address,bytes32,uint256)'
DEQUEUED = 'MinipoolDequeued(address,bytes32,uint256)'
ASSIGNED = 'DepositAssigned(address,uint256,uint256)'
TRANSFER = 'Transfer(address,address,uint256)'
RECEIVED = 'EtherDeposited(address,uint256,uint256)'


def _join(op, node, queue, time, initial=False):
    _call(op, node, 'join()', sender=B, time=time, value=8*ETH)
    _written(op, 3 if initial else 1)
    mini, key = [int(x, 16) for x in op['logs'][0][1][1:]]
    require(0 < mini < 2**160 and key != 0, 'RP_MINIPOOL')
    _event(op, 0, queue, QUEUED, (mini, key), (START+time,))
    return mini, key


def _setup(raw):
    ops = raw['setup']
    require(len(ops) == 60 and all(op['ok'] for op in ops), 'RP_SETUP')
    creates = [(0, 'RPStore', []), (1, 'RPVault', []), (2, 'RocketTokenRETH', [0]),
               (3, 'RocketMinipoolQueue', [0]), (12, 'RocketDepositPool', [0]),
               (15, 'RPNode', [12, 3])]
    require(set(raw['programs']) == {program for _, program, _ in creates}, 'RP_BYTECODE_SET')
    for i, program, args in creates:
        op = ops[i]
        require(op['to'] == 'CREATE' and op['who'] == _address(CALLER) and op['t'] == 0
                and op['value'] == '0' and op['program'] == program and not op['logs']
                and len(op['ret']) > 2, 'RP_DEPLOYMENT')
        suffix = _words(*(ops[j]['created'] for j in args))
        data = op['data'][2:]
        require(data.endswith(suffix) and h(data[:len(data)-len(suffix)].encode()) ==
                raw['programs'][program], 'RP_CREATION_CODE')
    store, vault, token, queue, pool, node = [ops[i]['created'] for i, _, _ in creates]
    require(len({store, vault, token, queue, pool, node, _address(A), _address(B),
                 _address(CALLER)}) == 9, 'RP_DEPLOYED_ROLES')
    registry = [(4, 'rocketNetworkBalances', store), (5, 'rocketDAOProtocolSettingsNetwork', store),
                (6, 'rocketDAOProtocolSettingsDeposit', store),
                (7, 'rocketDAOProtocolSettingsMinipool', store), (8, 'addressQueueStorage', store),
                (9, 'rocketTokenRETH', token), (10, 'rocketVault', vault),
                (11, 'rocketMinipoolQueue', queue), (13, 'rocketDepositPool', pool),
                (16, 'rocketNodeDeposit', node)]
    for i, key, address in registry:
        tail = key.encode().hex().ljust(64*((len(key)+31)//32), '0')
        _call(ops[i], store, 'register(string,address)', (64, address, len(key)), time=0, tail=tail)
        _written(ops[i], 0)
    _call(ops[14], vault, 'bind(address)', (pool,), time=0)
    _written(ops[14], 0)

    def view(i, target, method, amount, args=(), time=0):
        require(_read(ops[i], target, method, args, time) == amount, 'RP_SETUP_' + method)

    view(17, store, 'cash(address)', 100*ETH, (A,))
    view(18, store, 'cash(address)', 56*ETH, (B,))
    view(19, token, 'totalSupply()', 0)
    view(20, token, 'balanceOf(address)', 0, (A,))
    view(21, store, 'getTotalETHBalance()', 0)
    view(22, store, 'getTotalRETHSupply()', 0)
    mint = ops[23]
    _call(mint, pool, 'deposit()', sender=A, time=0, value=100*ETH)
    _written(mint, 3)
    _event(mint, 0, token, TRANSFER, (0, A), (100*ETH,))
    _event(mint, 1, token, 'TokensMinted(address,uint256,uint256,uint256)', (A,),
           (100*ETH, 100*ETH, START))
    _event(mint, 2, pool, 'DepositReceived(address,uint256,uint256)', (A,), (100*ETH, START))
    view(24, store, 'cash(address)', 0, (A,))
    view(25, token, 'balanceOf(address)', 100*ETH, (A,))
    view(26, token, 'totalSupply()', 100*ETH)
    view(27, pool, 'getBalance()', 100*ETH)

    minis, keys = [], set()
    for j, i in enumerate(range(28, 48, 5), 1):
        mini, key = _join(ops[i], node, queue, j, initial=True)
        minis.append(mini)
        keys.add(key)
        _event(ops[i], 1, queue, DEQUEUED, (mini, key), (START+j,))
        _event(ops[i], 2, pool, ASSIGNED, (mini,), (31*ETH, START+j))
        view(i+1, store, 'cash(address)', 32*ETH, (mini,), j)
        view(i+2, pool, 'getBalance()', (100-24*j)*ETH, time=j)
        view(i+3, pool, 'getNodeBalance()', 0, time=j)
        view(i+4, queue, 'getLength()', 0, time=j)
    require(len(keys) == 1 and len(set(minis)) == 4, 'RP_INITIAL_QUEUE')
    _call(ops[48], node, 'settleThree(address)', (token,), sender=B, time=WHEN-2)
    _written(ops[48], 3)
    for j, mini in enumerate(minis):
        if j < 3:
            _event(ops[48], j, token, RECEIVED, (mini,), (24*ETH, START+WHEN-2))
        view(49+j, store, 'cash(address)', (8 if j < 3 else 32)*ETH, (mini,), WHEN-2)
    _call(ops[53], store, 'publish()', time=WHEN-1)
    _written(ops[53], 0)
    view(54, store, 'cash(address)', 72*ETH, (token,), WHEN-1)
    view(55, token, 'getCollateralRate()', 72*CENT, time=WHEN-1)
    view(56, token, 'getExchangeRate()', ETH, time=WHEN-1)
    view(57, store, 'getTotalETHBalance()', 100*ETH, time=WHEN-1)
    view(58, store, 'getTotalRETHSupply()', 100*ETH, time=WHEN-1)
    view(59, store, 'cash(address)', 24*ETH, (B,), WHEN-1)
    for row in raw['raw']:
        n = row['row'][0]
        p = row['log'][n:]
        require([p[k]['to'] for k in (0, 2, 3, 4)] == [pool, queue, token, store]
                and p[9]['data'][10:] == _words(vault), 'RP_SETUP_LINK')
        for pending in row['log'][:n]:
            mini, key = _join(pending, node, queue, WHEN)
            require(mini not in minis and key in keys, 'RP_FRESH_NODE')


def check_reference(w, row):
    n, q = w
    ops = row['log']
    require(row['row'] == w and len(ops) == 42 + 2*n <= 64, 'RP_SEQUENCE')
    p = ops[n:]
    pool, queue, token, store = [p[i]['to'] for i in (0, 2, 3, 4)]
    vault = int(p[9]['data'][10:], 16)
    pending = [_join(op, ops[0]['to'], queue, WHEN) for op in ops[:n]]
    require(len({mini for mini, key in pending}) == n, 'RP_NODE_REUSE')
    require(all(p[k]['data'] == p[k+21]['data'] for k in range(20)), 'RP_PAIRED_CALLS')

    def units(op, to, method, args=()):
        amount = _read(op, to, method, args)
        require(amount % CENT == 0, 'RP_CENT')
        return amount // CENT

    def branch(z):
        v = units(z[0], pool, 'getBalance()')
        credit = units(z[1], pool, 'getNodeBalance()')
        cap = units(z[2], queue, 'getEffectiveCapacity()')
        liquid = units(z[3], token, 'getTotalCollateral()')
        direct = units(z[4], store, 'cash(address)', (token,))
        shares = units(z[5], token, 'balanceOf(address)', (A,))
        quote = units(z[6], token, 'getEthValue(uint256)', (q*CENT,))
        wallet = units(z[7], store, 'cash(address)', (A,))
        supply = units(z[8], token, 'totalSupply()')
        actual = units(z[9], store, 'cash(address)', (vault,))
        excess = units(z[10], pool, 'getExcessBalance()')
        require(shares == supply == 10000 and quote == q and wallet == 0, 'RP_OPEN')
        require(actual == v and excess == max(0, v-cap) and liquid == direct+excess,
                'RP_WITHDRAWABLE')
        burn = z[11]
        _call(burn, token, 'burn(uint256)', (q*CENT,), sender=A)
        paid = units(z[12], store, 'cash(address)', (A,)) - wallet
        left = units(z[13], token, 'balanceOf(address)', (A,))
        total = units(z[14], token, 'totalSupply()')
        current = units(z[15], store, 'cash(address)', (token,))
        final = units(z[16], pool, 'getBalance()')
        held = units(z[17], store, 'cash(address)', (vault,))
        require(units(z[18], pool, 'getNodeBalance()') == credit and
                units(z[19], queue, 'getEffectiveCapacity()') == cap, 'RP_QUEUE_RETAINED')
        draw = actual - held
        require(total == left and final == held and paid+left == shares and paid >= 0
                and draw == max(0, paid-direct) <= excess and direct+draw == current+paid,
                'RP_CUSTODY')
        if burn['ok']:
            _written(burn, 4 if draw else 2)
            require(paid == q and q <= liquid, 'RP_SETTLE')
            _event(burn, 0, token, TRANSFER, (A, 0), (q*CENT,))
            if draw:
                _event(burn, 1, token, RECEIVED, (pool,), (draw*CENT, START+WHEN))
                _event(burn, 2, pool, 'ExcessWithdrawn(address,uint256,uint256)', (token,),
                       (draw*CENT, START+WHEN))
            _event(burn, -1, token, 'TokensBurned(address,uint256,uint256,uint256)', (A,),
                   (q*CENT, paid*CENT, START+WHEN))
        else:
            reason = b'Insufficient ETH balance for exchange'
            reason_data = '0x08c379a0' + _words(32, len(reason)) + reason.ljust(64, b'\x00').hex()
            require(burn['ret'] == reason_data and not burn['logs'] and q > liquid,
                    'RP_REVERT')
            require(paid == draw == 0 and total == shares and current == direct, 'RP_NO_BURN')
        return [v, credit, cap, liquid, int(burn['ok']), paid, left, draw], direct, current, final

    before, old_cash, _, _ = branch(p[:20])
    after, new_cash, current, final = branch(p[21:41])
    recycle = p[20]
    _call(recycle, token, 'depositExcessCollateral()')
    count = len(recycle['logs'])//2
    _written(recycle, 1+2*count)
    sent = old_cash-new_cash
    require(old_cash == 7200 and sent == 6200 and count <= n, 'RP_SWEEP')
    _event(recycle, 0, pool, 'DepositRecycled(address,uint256,uint256)', (token,),
           (sent*CENT, START+WHEN))
    for j, (mini, key) in enumerate(pending):
        if j < count:
            _event(recycle, 1+j, queue, DEQUEUED, (mini, key), (START+WHEN,))
            _event(recycle, 1+count+j, pool, ASSIGNED, (mini,), (31*ETH, START+WHEN))
        require(units(p[41+j], store, 'cash(address)', (mini,)) == (3200 if j < count else 100),
                'RP_MATCHED_FUNDS')
    require(units(p[41+n], store, 'cash(address)', (B,)) == 2400-800*n, 'RP_BONDS')
    require(before[0]+sent == after[0]+3100*count and before[1] == after[1]+700*count
            and before[2] == after[2]+3100*count, 'RP_NODE_FUNDS')
    require(all(type(v) is int for v in row['result']) and
            row['result'] == before+[sent, count]+after+[current, final], 'RP_PROJECTION')


def coverage(rows, outs, dom, raw):
    _setup(raw)
    require(rows[:24] == dom['witness'] and len(rows) >= 152 and
            len(set(map(tuple, rows))) == len(rows), 'RP_WITNESS_AND_STRATA')
    groups = []
    for g in range(4):
        start = 24 + 32*g
        bucket = rows[start:start+32]
        require([sum(n == k for n, q in bucket) for k in range(4)] == [8]*4, 'RP_BALANCE')
        for (n, q), o in zip(bucket, outs[start:start+32], strict=True):
            if g == 0:
                require(2 <= q <= 950 and o[5] == o[15] == q and o[7] == o[17] == 0,
                        'RP_NORMAL')
            elif g == 1:
                require(min(abs(o[3]-q), abs(o[13]-q)) <= 8 and
                        o[4] == int(q <= o[3]) and o[14] == int(q <= o[13]), 'RP_BOUNDARY')
            elif g == 2:
                require(q > o[3]+8 and o[4] == o[14] == 0 and o[6] == o[16] == 10000,
                        'RP_DUAL_REVERT')
            elif n == 0:
                require(o[5] == o[15] == q and 0 < o[7] < o[17] and o[9] == 0, 'RP_DRAW_PAIR')
            else:
                require(o[5] == q and o[15] == 0 and o[9] > 0 and o[16] == 10000,
                        'RP_SETTLEMENT_REVERSAL')
        groups.append(len(bucket))
    fixed = {tuple(w): result for w, result in zip(rows[:24], outs[:24], strict=True)}
    for n, limit in enumerate((7600, 5200, 2800, 1000)):
        equal, higher = fixed[n, limit], fixed[n, limit+1]
        require(equal[13] == equal[15] == limit and higher[14] == higher[15] == 0
                and higher[16] == 10000, 'RP_TIGHT_LIMIT')
    require(fixed[3, 7200] == [2500, 2100, 9300, 7200, 1, 7200, 2800, 0, 6200, 2,
                               2500, 700, 3100, 1000, 0, 0, 10000, 0, 1000, 2500],
            'RP_REPLAY')
    return groups


def audit_sources(dom, src, raw):
    root = C/'refs'/'RP'
    path = root/'rp-imports.json'
    lock = load(path)
    require(h(path.read_bytes()) == raw['registryDigest'] and lock['family'] == 'RP'
            and lock['claim'] == 'RP-BURN' and lock['formalizes'] == 'RP-SWEEP'
            and lock['solc'] == 'solc' and lock['version'] == '0.7.6'
            and raw['compiler'].startswith('0.7.6+'), 'RP_LOCK')
    compiled = lock['sources']
    fixture = compiled[lock['entry']]
    by_id = {v['id']: v for unit, v in compiled.items() if unit != lock['entry']}
    contexts = lock['context']
    require(len(by_id) == 26 and set(contexts) == {'RP24', 'RP25', 'RP26', 'RP27'}
            and not by_id.keys() & contexts.keys() and dom['anchors'] == ['RP%02d'%n for n in range(1, 31)]
            and set(dom['anchors']) == by_id.keys() | contexts.keys(), 'RP_SOURCE_SET')
    for key, record in (by_id | contexts).items():
        require(src[key]['raw_sha256'] == record['sha256'] and src[key]['url'] == record['url']
                and src[key]['bytes'] == record['bytes'], 'RP_ANCHOR_' + key)
    for record in [*compiled.values(), *contexts.values(), *lock['licenses']]:
        body = (root / record['path']).read_bytes()
        require(len(body) == record['bytes'] and h(body) == record['sha256'], 'RP_BODY')
    expected = {k: v['sha256'] for k, v in compiled.items() if k != lock['entry']}
    require(raw['files'] == expected and raw['source'] == fixture['sha256'] and
            raw['context'] == {k: v['sha256'] for k, v in contexts.items()}, 'RP_EXECUTABLE_SOURCES')
