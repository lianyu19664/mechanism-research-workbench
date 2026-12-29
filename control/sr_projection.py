"""Independent fixed-point projection and raw EVM evidence checks for SR-SAFE."""
import hashlib
import random

WAD = 10**18
START = 1700000000
A, B, C = 4097, 4098, 4099
SR_TYPES = {
    'DROP': 'AMOUNT', 'CEIL': 'AMOUNT', 'WINDOW': 'TIME', 'RESET': 'STATE',
    'SPLIT': 'AMOUNT', 'LATE': 'TIME', 'PRINCIPAL': 'AMOUNT', 'DUPLICATE': 'ERROR',
    'ROUND': 'AMOUNT', 'RECIPIENT': 'RETURN', 'MIDPOINT': 'TIME', 'UNFUNDED': 'AMOUNT'
}
SR_MUTANTS = ' '.join(SR_TYPES)
JUMPS = (901, 1801, 2701, 3601, 4501, 5401, 6301)


def _bucket(t, u):
    if abs(u - 8*t) <= 2:
        return 1
    if u <= 16 and any(abs(t - start) <= 2 for start in JUMPS):
        return 2
    if t in (1, 2, 7198, 7199):
        return 3
    return 0


def sr_generated(seed, dom):
    r = random.Random(int(seed, 16))
    rows = list(map(tuple, dom['witness']))
    seen = set(rows)
    if len(seen) != len(rows):
        raise ValueError('SR_DUPLICATE_WITNESS')
    for group in range(4):
        count = 0
        for _ in range(15000):
            t = r.randint(1,7199)
            if group == 0:
                u = r.randint(1,72000)
            elif group == 1:
                u = 8*t + r.choice((-2,-1,0,1,2))
            elif group == 2:
                t, u = r.choice(JUMPS) + r.randint(-2,2), r.randint(1,16)
            else:
                t, u = r.choice((1,2,7198,7199)), r.randint(1,72000)
            if _bucket(t, u) == group and (t,u) not in seen:
                seen.add((t,u))
                rows.append((t,u))
                count += 1
                if count == 32:
                    break
        if count < 32:
            raise ValueError('SR_GENERATION_BUDGET')
    return rows, [32]*4


def sr_coverage(rows, outs, require):
    require(len(rows) == len(set(map(tuple,rows))), 'SR_DUPLICATE_ROW')
    counts = [0]*4
    for (t,u), o in zip(rows,outs,strict=True):
        require(o[:3] == [21600,36000,0] and o[3] == 57600+u and o[4] == t, 'SR_BASE')
        require((o[10] >= o[0]) == (u >= 8*t) and o[10] >= 14851, 'SR_THRESHOLD')
        require((o[10] == 14851) == (t in (2701,3601) and u <= 7), 'SR_MINIMUM')
        require(o[13] == 1 and o[9] == 3 and o[12] == o[15] == 5 and o[18:] == [0,0],
                'SR_EXIT_AND_ROLLBACK')
        require(o[6] == 7200+t and o[16] == o[8]+o[5]*t and o[10]+o[16]+o[17] == o[3],
                'SR_SEQUENCE')
        require(0 <= o[17] <= 7200 and o[17] - (8*(7200-t)+u)%7200 in (0,1), 'SR_DUST')
        counts[_bucket(t,u)] += 1
    require(min(counts) >= 32 and sum(counts) == len(rows), 'SR_OBSERVED_COUNTS')
    return counts


def sr_predict(w, mut=''):
    t, u = w
    if mut and mut not in SR_TYPES:
        raise ValueError('SR_MUTATION')
    if not (1 <= t < 7200 and 1 <= u <= 72000):
        raise ValueError('SR_DOMAIN')
    duration, initial = 7200, 57600
    a, b = 3, 5
    initial_speed = initial // duration
    def accrue(previous, seconds, speed, supply):
        return previous + seconds * speed * WAD // supply
    original = accrue(0,duration,initial_speed,a+b)
    original_a, original_b = a*original//WAD, b*original//WAD
    snapshot = 0 if mut == 'RESET' else accrue(0,t,initial_speed,a+b)
    carry = 0 if mut == 'DROP' else (duration-t)*initial_speed
    speed = (u+carry+(duration-1 if mut == 'CEIL' else 0))//duration
    end = duration if mut == 'WINDOW' else duration+t
    old_end_index = accrue(snapshot,duration-t,speed,a+b)
    quote_a = (a*old_end_index+(WAD-1 if mut == 'ROUND' else 0))//WAD
    quote_b = b*old_end_index//WAD
    paid_a = quote_a+(speed*t if mut == 'LATE' else 0)
    if mut == 'RECIPIENT':
        paid_a = 0
    final_index = accrue(old_end_index,end-duration,speed,a+b if mut == 'SPLIT' else b)
    paid_b = b*final_index//WAD
    if mut == 'MIDPOINT':
        paid_b = quote_b
    if mut == 'RECIPIENT':
        paid_b += quote_a
    funded = initial if mut == 'UNFUNDED' else initial+u
    return [original_a,original_b,initial-original_a-original_b,funded,snapshot//WAD,
            speed,end,quote_a,quote_b,0 if mut == 'PRINCIPAL' else a,paid_a,funded-paid_a,
            b,int(mut != 'DUPLICATE'),paid_b,b,paid_b,funded-paid_a-paid_b,0,0]


# Keccak-256 of the published ABI signatures. Selectors use the first four bytes.
SELECTORS = {
    'owner': '0x8da5cb5b',
    'rewardsDistribution': '0x3fc6df6e',
    'stakingToken': '0x72f702f3',
    'rewardsToken': '0xd1af0c7d',
    'paused': '0x5c975abb',
    'periodFinish': '0xebe2b12b',
    'balanceOf': '0x70a08231',
    'setRewardsDuration': '0xcc1a378f',
    'rewardsDuration': '0x386a9525',
    'approve': '0x095ea7b3',
    'stake': '0xa694fc3a',
    'transfer': '0xa9059cbb',
    'notifyRewardAmount': '0x3c6b16ab',
    'totalSupply': '0x18160ddd',
    'rewardRate': '0x7b0a47ee',
    'lastUpdateTime': '0xc8f33c91',
    'rewardPerTokenStored': '0xdf136d65',
    'userRewardPerTokenPaid': '0x8b876347',
    'rewards': '0x0700037d',
    'exit': '0xe9fad8ee',
    'getRewardForDuration': '0x1c1f78eb',
    'earned': '0x008cc262',
    'getReward': '0x3d18b912',
}
TOPICS = {
    'Transfer': '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef',
    'Approval': '0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925',
    'Staked': '0x9e71bc8eea02a63969f509818f2dafb9254532904319f9dbda79b67bd34a5f3d',
    'Withdrawn': '0x7084f5476618d8e60b11ef0d7d3f06914655adb8793e28ff7f018d4c76d505d5',
    'RewardPaid': '0xe2403640ba68fed3a2f88b7557551d1993f84b99bb10ff833f0cf8db0c5e0486',
    'RewardAdded': '0xde88a922e0d3b88b24e9623efeb464919c6bf9f66857a65e2bfcf2ce87a9433d',
    'RewardsDurationUpdated': '0xfb46ca5a5e06d4540d6387b930a7c978bce0db5f449ec6b3f5d07c6e1d44f2d3',
    'OwnerChanged': '0xb532073b38c83145e3e5135377a08bf9aab55bc0fd7c1179cd4fb995d2a5159c',
}


def _words(*values):
    return ''.join(f'{x:064x}' for x in values)


def _address(n):
    return f'0x{n:040x}'


def _event(contract, sig, indexed, *values):
    return [_address(contract), [TOPICS[sig], *['0x'+_words(i) for i in indexed]], '0x'+_words(*values)]


class _Trace:
    def __init__(self, ops, require):
        self.ops, self.require, self.n, self.t = ops, require, 0, 0

    def next(self, who, dest, ok=True):
        op = self.ops[self.n]
        self.n += 1
        self.require(op['who'] == _address(who) and op['to'] == dest and op['t'] == self.t
                     and op['value'] == '0' and op['ok'] is ok and int(op['gas']) > 0,
                     'SR_CONTEXT_'+str(self.n-1))
        return op

    def call(self, who, dest, name, args=(), ok=True):
        op = self.next(who, _address(dest), ok)
        self.require(op['data'] == SELECTORS[name]+_words(*args), 'SR_ABI_'+name)
        return op

    def read(self, dest, name, *args, expect=None):
        op = self.call(C, dest, name, args)
        value = int(op['ret'],16)
        self.require(not op['logs'] and op['ret'] == '0x'+_words(value)
                     and (expect is None or expect == value), 'SR_READ_'+name)
        return value

    def balance(self, dest, who, expect=None):
        return self.read(dest,'balanceOf',who,expect=expect)

    def write(self, who, dest, name, args, logs, returns_bool=False):
        op = self.call(who,dest,name,args)
        self.require(op['ret'] == ('0x'+_words(1) if returns_bool else '0x')
                     and op['logs'] == logs, 'SR_ACTION_'+name)

    def fund(self, reward, pool, amount):
        self.write(C,reward,'transfer',(pool,amount),
                   [_event(reward,'Transfer',(C,pool),amount)],True)

    def notify(self, pool, amount):
        self.write(C,pool,'notifyRewardAmount',(amount,),[_event(pool,'RewardAdded',(),amount)])

    def exit(self, actor, stake, reward, pool, principal):
        op = self.call(actor,pool,'exit')
        self.require(op['ret'] == '0x' and len(op['logs']) == 4, 'SR_EXIT_ABI')
        received = int(op['logs'][2][2],16)
        self.require(op['logs'] == [
            _event(stake,'Transfer',(pool,actor),principal),
            _event(pool,'Withdrawn',(actor,),principal),
            _event(reward,'Transfer',(pool,actor),received),
            _event(pool,'RewardPaid',(actor,),received)], 'SR_POSITION_OR_RECIPIENT')
        return received

    def done(self, expected):
        self.require(self.n == expected == len(self.ops), 'SR_CALL_COUNT')


def sr_setup(raw, require):
    p = raw['setup']
    require(len(p) == 40 and set(raw['programs']) == {'SRAsset','StakingRewards'}, 'SR_SETUP')
    stake, reward, pool = (int(z['created'],16) for z in p[:3])
    require(len({0,A,B,C,stake,reward,pool}) == 7, 'SR_ROLES')
    tr = _Trace(p,require)
    for name,args,logs in [
        ('SRAsset',(A,B,C,1),[]),
        ('SRAsset',(A,B,C,0),[]),
        ('StakingRewards',(C,C,reward,stake),[_event(pool,'OwnerChanged',(),0,C)])]:
        op = tr.next(C,'CREATE')
        tail = _words(*args)
        code = op['data'][2:-len(tail)]
        require(op['data'] == '0x'+code+tail and hashlib.sha256(code.encode()).hexdigest()
                == raw['programs'][name] and op['logs'] == logs and len(op['ret']) > 2
                and hashlib.sha256(op['ret'][2:].encode()).hexdigest() == raw['runtime'][name],
                'SR_CONSTRUCTOR')
    for method,value in [('owner',C),('rewardsDistribution',C),('stakingToken',stake),
                         ('rewardsToken',reward),('paused',0),('periodFinish',0)]:
        tr.read(pool,method,expect=value)
    tr.balance(reward,C,129600)
    tr.balance(stake,A,3)
    tr.balance(stake,B,5)
    tr.balance(reward,pool,0)
    tr.write(C,pool,'setRewardsDuration',(7200,),[_event(pool,'RewardsDurationUpdated',(),7200)])
    tr.read(pool,'rewardsDuration',expect=7200)
    for who,amount in ((A,3),(B,5)):
        tr.write(who,stake,'approve',(pool,amount),[_event(stake,'Approval',(who,pool),amount)],True)
        tr.write(who,pool,'stake',(amount,),[_event(stake,'Transfer',(who,pool),amount),
                                             _event(pool,'Staked',(who,),amount)])
        tr.balance(pool,who,amount)
        tr.balance(stake,who,0)
        tr.balance(reward,who,0)
    tr.balance(stake,pool,8)
    tr.fund(reward,pool,57600)
    tr.balance(reward,pool,57600)
    tr.notify(pool,57600)
    tr.read(pool,'totalSupply',expect=8)
    tr.read(pool,'rewardRate',expect=8)
    tr.read(pool,'periodFinish',expect=START+7200)
    tr.balance(reward,pool,57600)
    tr.balance(reward,C,72000)
    tr.read(pool,'lastUpdateTime',expect=START)
    tr.read(pool,'rewardPerTokenStored',expect=0)
    for key in ('userRewardPerTokenPaid','rewards'):
        for who in (A,B):
            tr.read(pool,key,who,expect=0)
    tr.done(40)
    for row in raw['raw']:
        ops = row['log']
        require(len(ops) == 62 and [ops[i]['to'] for i in (0,2,5)]
                == list(map(_address,(pool,reward,stake))), 'SR_SETUP_LINK')


def sr_trace(w, row, require):
    t, u = w
    p = row['log']
    require(row['row'] == w and len(p) == 62, 'SR_SEQUENCE')
    pool, reward, stake = (int(p[k]['to'],16) for k in (0,2,5))
    tr = _Trace(p,require)
    tr.t = 7200
    base_a = tr.exit(A,stake,reward,pool,3)
    base_b = tr.exit(B,stake,reward,pool,5)
    tr.balance(reward,A,base_a)
    tr.balance(reward,B,base_b)
    base_left = tr.balance(reward,pool)
    tr.balance(stake,A,3)
    tr.balance(stake,B,5)
    tr.read(pool,'totalSupply',expect=0)
    tr.balance(stake,pool,0)
    tr.balance(reward,C,72000)
    require(base_a+base_b+base_left == 57600, 'SR_BASE_LEDGER')

    # Restored post-initial-notice state. Bind the custody, sponsor and recipient balances.
    tr.t = t
    tr.balance(pool,A,3)
    tr.balance(pool,B,5)
    tr.balance(reward,A,0)
    tr.balance(reward,B,0)
    tr.balance(stake,pool,8)
    tr.balance(reward,pool,57600)
    tr.balance(reward,C,72000)
    tr.fund(reward,pool,u)
    total = tr.balance(reward,pool,57600+u)
    tr.balance(reward,C,72000-u)
    tr.notify(pool,u)
    index = tr.read(pool,'rewardPerTokenStored')
    rate = tr.read(pool,'rewardRate')
    finish = tr.read(pool,'periodFinish')
    tr.read(pool,'lastUpdateTime',expect=START+t)
    tr.read(pool,'getRewardForDuration',expect=rate*7200)
    require(index % WAD == 0 and finish == START+t+7200 and rate*7200 <= total, 'SR_NOTICE')

    tr.t = 7200
    earned_a = tr.read(pool,'earned',A)
    mid_b = tr.read(pool,'earned',B)
    tr.balance(pool,A,3)
    tr.balance(pool,B,5)
    reward_a = tr.exit(A,stake,reward,pool,3)
    return_a = tr.balance(stake,A,3)
    wallet_a = tr.balance(reward,A,reward_a)
    middle = tr.balance(reward,pool)
    active = tr.read(pool,'totalSupply',expect=5)
    tr.balance(reward,B,0)
    tr.balance(pool,A,0)
    tr.balance(pool,B,5)
    tr.balance(stake,pool,5)
    require(earned_a == wallet_a and wallet_a+middle == total, 'SR_A_WALLET')
    repeated = tr.call(A,pool,'exit',ok=False)
    reason = b'Cannot withdraw 0'
    revert_data = '0x08c379a0'+_words(32,len(reason))+reason.ljust(32,b'\0').hex()
    require(repeated['ret'] == revert_data and not repeated['logs'], 'SR_EMPTY_EXIT')
    tr.balance(stake,A,return_a)
    tr.balance(reward,A,wallet_a)
    tr.read(pool,'earned',A,expect=0)
    tr.balance(pool,A,0)
    tr.balance(pool,B,5)

    tr.t = t+7200
    earned_b = tr.read(pool,'earned',B)
    reward_b = tr.exit(B,stake,reward,pool,5)
    return_b = tr.balance(stake,B,5)
    wallet_b = tr.balance(reward,B,reward_b)
    left = tr.balance(reward,pool)
    live = tr.read(pool,'totalSupply',expect=0)
    remaining_stake = tr.balance(stake,pool,0)
    tr.balance(reward,C,129600-total)
    tr.write(A,pool,'getReward',(),[])
    tr.balance(reward,A,wallet_a)
    tr.read(pool,'rewards',A,expect=0)
    tr.read(pool,'rewards',B,expect=0)
    tr.balance(pool,A,0)
    tr.balance(pool,B,0)
    tr.balance(stake,A,return_a)
    tr.balance(reward,B,wallet_b)
    tr.balance(reward,pool,left)
    tr.done(62)
    require(earned_b == wallet_b and wallet_b+left == middle and return_a+return_b == 8,
            'SR_FINAL_LEDGER')
    out = [base_a,base_b,base_left,total,index//WAD,rate,finish-START,earned_a,mid_b,
           return_a,wallet_a,middle,active,int(not repeated['ok']),earned_b,return_b,
           wallet_b,left,live,remaining_stake]
    require(out == row['result'], 'SR_PROJECTION')


def sr_audit(dom, raw, evidence, require):
    """Bind the same timing experiment, all 14 minima and the one-atom budget cliff."""
    sr_setup(raw,require)
    expected = evidence['expected']
    require(len(evidence['rows']) >= 172 and len(dom['observations']) == 20
            and sr_coverage(evidence['rows'],expected,require) == evidence['coverage'],
            'SR_OBSERVED_COVERAGE')
    fixed = {tuple(row):obs for _,row,obs in evidence['mandatory']}
    minima = {(t,u) for t in (2701,3601) for u in range(1,8)}
    require({w for w,o in fixed.items() if o[10] == 14851} == minima, 'SR_ALL_MINIMA')
    for (t,u) in minima:
        o = fixed[t,u]
        require(o[5] == (4 if t == 2701 else 3) and o[16] == 35556 and o[17] == 7193+u,
                'SR_MINIMUM_LEDGER')
    # (elapsed, top-up) -> (rate, A wallet at original expiry, B final wallet, remainder)
    controls = {
        (1,7):(7,18900,31507,7200), (1,8):(8,21600,36008,0),
        (1,72000):(17,45896,76511,7193), (2701,8):(5,16538,41069,1),
        (3599,28800):(8,21600,64792,8), (3600,28799):(7,20250,58950,7199),
        (3600,28800):(8,21600,64800,0), (3601,28800):(7,20250,58957,7193),
        (3601,28808):(8,21600,64808,0), (6301,7):(0,18903,31505,7199),
        (7199,57591):(7,21599,86392,7200), (7199,57592):(8,21600,93592,0)
    }
    for w,values in controls.items():
        require(tuple(fixed[w][i] for i in (5,10,16,17)) == values, 'SR_TIMING_OR_FUNDS')
