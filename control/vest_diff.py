"""Shared GMX source pins and receipt parsing used by VPR-FREE."""
import hashlib
import re
from common import require

UNIT = 10**18
DURATION = 365 * 86400
START = 1700000000
CALLER = '0x0000000000000000000000000000000000001003'
# The first CREATE by CALLER and the fourth CREATE by its new contract.
OWNER = '0x11ec24a407a007edf98efc05684210398b9f65f7'
VESTER = '0xb36ce74c4e75ed77ebc30e0fe3b10ef472837643'
MAX = 100 * UNIT
PAIR = 1000 * UNIT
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
