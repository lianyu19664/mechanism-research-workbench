"""Decode the six returned ABI words and cross-check their original wei event fields."""
from common import require


def decode_wq(op, row):
    def uints(raw, n):
        require(isinstance(raw, str) and raw.startswith('0x') and len(raw) == 2 + n * 64, 'WQ_ABI_LENGTH')
        return [int(raw[i:i+64], 16) for i in range(2, len(raw), 64)]

    start, unit, lot = 1700000000, 10**17, 100 * 10**18
    require(op['ok'] and int(op['who'], 16) == 4099 and op['t'] == 691200, 'WQ_CALL')
    require(op['data'].startswith('0x') and uints('0x' + op['data'][10:], 2) == list(row), 'WQ_INPUT')
    words = uints(op['ret'], 6)
    x, y, a, b, total, sufficient = words
    require([x, y] == list(row) and 990 <= x <= 1010 and 990 <= y <= 1010, 'WQ_RATE')
    require(a + b == total and sufficient == int(total >= 2002), 'WQ_TOTAL')
    logs = op['logs']
    require(len(logs) == 4 and all(addr == op['to'] for addr, _, _ in logs), 'WQ_LOGS')
    require([len(topics) for _, topics, _ in logs] == [1, 3, 2, 2], 'WQ_TOPICS')
    split = (x > 1001) != (y > 1001)
    batches = uints(logs[0][2], 4)
    require(batches == [2 if split else 1, 1 if split else 2, 2, 202 * 10**18 - total * unit], 'WQ_BATCHES')
    require([int(t, 16) for t in logs[1][1][1:]] == [1, 2], 'WQ_RANGE')
    now = start + op['t']
    require(uints(logs[1][2], 3) == [total * unit, 2 * lot, now], 'WQ_FINALIZED')
    require(logs[2][1][0] == logs[3][1][0], 'WQ_ENTITLEMENT_TOPIC')
    for i, k, claim, report, request in [(1, x, a, 86400, 90000), (2, y, b, 172800, 176400)]:
        _, topics, data = logs[i + 1]
        require(int(topics[1], 16) == i, 'WQ_REQUEST_ID')
        require(uints(data, 5) == [start + report, start + request, lot, k * unit, claim * unit], 'WQ_ENTITLEMENT')
    return words
