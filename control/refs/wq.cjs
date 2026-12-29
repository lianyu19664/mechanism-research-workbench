'use strict'
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { createHash } = require('node:crypto')

const WQ03_SHA256 = '68d8919f89198c3d39272b2259a3144bf87a4aa48c570624b025fd86da47d2bb'
const WQ_CONTRACT = 'WithdrawalQueueFixture'
const WQ_ABI = 'function measure(uint256 x,uint256 y) returns (uint256 k1,uint256 k2,uint256 clipped1,uint256 clipped2,uint256 total,uint256 sufficient)'
const FINAL = 691200
const UNIT = 10n ** 17n
const SHARES = 100n * 10n ** 18n
const BUDGET = 202n * 10n ** 18n

// WQ03.sol is the pinned WithdrawalQueueBase.sol from Lido v2.0.0.
// The only library dependency of these excerpts is a bytes32 storage slot access pair.
function withdrawalQueue(sourcePath = path.join(__dirname, 'WQ03.sol')) {
  const bytes = fs.readFileSync(sourcePath)
  assert.equal(createHash('sha256').update(bytes).digest('hex'), WQ03_SHA256, 'WQ03 source pin')
  const lines = bytes.toString('utf8').split('\n')
  const take = (lo, hi) => lines.slice(lo - 1, hi).join('\n')
  return [
    take(1, 5),
    `library UnstructuredStorage {
    function getStorageUint256(bytes32 position) internal view returns (uint256 value) {
        assembly { value := sload(position) }
    }
    function setStorageUint256(bytes32 position, uint256 value) internal {
        assembly { sstore(position, value) }
    }
}`,
    take(15, 15),
    take(17, 360),
    take(392, 453),
    take(482, 523),
    take(533, 560),
    take(573, 596),
    `contract WithdrawalQueueFixture is WithdrawalQueueBase {
    uint256 private constant LOT = 100 * 1e18;
    uint256 private constant UNIT = 1e17;
    uint256 private constant CAP = 1001 * 1e24;
    uint256 private constant BUDGET = 202 ether;
    uint256 private immutable start;

    event FixtureBatches(uint256 count, uint256 firstEnd, uint256 lastEnd, uint256 remainderWei);
    event FixtureEntitlement(uint256 indexed requestId, uint256 reportTime, uint256 requestTime,
        uint256 shares, uint256 nominalWei, uint256 claimableWei);

    constructor() {
        start = block.timestamp;
        _initializeQueue();
    }

    // A cumulative snapshot with a report between the two requests.
    function _seed(uint256 x, uint256 y) private {
        require(block.timestamp == start + 691200, "FINAL_TIME");
        require(getLastRequestId() == 0 && getLastCheckpointIndex() == 0, "QUEUE");
        require(x >= 990 && x <= 1010 && y >= 990 && y <= 1010, "RATE");
        _getQueue()[1] = WithdrawalRequest(
            uint128(x * UNIT), uint128(LOT), msg.sender,
            uint40(start + 90000), false, uint40(start + 86400)
        );
        _getQueue()[2] = WithdrawalRequest(
            uint128((x + y) * UNIT), uint128(2 * LOT), msg.sender,
            uint40(start + 176400), false, uint40(start + 172800)
        );
        _setLastRequestId(2);
        _setLastReportTimestamp(start + 172800);
    }

    function _settle() private {
        BatchesCalculationState memory state;
        state.remainingEthBudget = BUDGET;
        state = this.calculateFinalizationBatches(CAP, start + 604800, 2, state);
        require(state.finished && state.batchesLength >= 1 && state.batchesLength <= 2, "INCOMPLETE");
        uint256[] memory batches = new uint256[](state.batchesLength);
        for (uint256 i; i < batches.length; ++i) batches[i] = state.batches[i];
        uint256 last = batches[batches.length - 1];
        require(last == 2, "END");
        (uint256 locked, uint256 burned) = this.prefinalize(batches, CAP);
        require(burned == 2 * LOT && locked + state.remainingEthBudget == BUDGET, "BUDGET");
        emit FixtureBatches(batches.length, batches[0], last, state.remainingEthBudget);
        _finalize(last, locked, CAP);
        require(getLastFinalizedRequestId() == 2 && getLastCheckpointIndex() == 1, "FINAL");
    }

    function _entitlement(uint256 id) private returns (uint256, uint256) {
        WithdrawalRequest storage request = _getQueue()[id];
        WithdrawalRequestStatus memory status = _getStatus(id);
        require(status.isFinalized && !status.isClaimed && status.owner == msg.sender, "OWNER");
        uint256 hint = _findCheckpointHint(id, 1, getLastCheckpointIndex());
        uint256 amount = _calculateClaimableEther(request, id, hint);
        require(status.amountOfShares == LOT && status.amountOfStETH % UNIT == 0 && amount % UNIT == 0, "GRID");
        emit FixtureEntitlement(id, request.reportTimestamp, status.timestamp, status.amountOfShares, status.amountOfStETH, amount);
        return (status.amountOfStETH / UNIT, amount / UNIT);
    }

    function measure(uint256 x, uint256 y) external returns (
        uint256 k1, uint256 k2, uint256 clipped1, uint256 clipped2, uint256 total, uint256 sufficient
    ) {
        _seed(x, y);
        _settle();
        (k1, clipped1) = _entitlement(1);
        (k2, clipped2) = _entitlement(2);
        total = clipped1 + clipped2;
        require(total * UNIT == getLockedEtherAmount(), "LOCK");
        sufficient = total >= 2002 ? 1 : 0;
    }
}`
  ].join('\n')
}

// Return only ABI words. The independent event checks retain the original wei amounts.
function decodeWithdrawal(c, row, r) {
  assert.equal(r.ok, true)
  assert.equal(r.ret.length, 2 + 64 * 6)
  assert.equal(r.out.length, 6)
  const [a, b, p, q, total, sufficient] = r.out
  assert.deepEqual([a, b], row.map(BigInt))
  assert.equal(total, p + q)
  assert.equal(sufficient, total >= 2002n ? 1n : 0n)
  const events = r.logs.map(([address, topics, data]) => {
    assert.equal(address.toLowerCase(), c.address.toString().toLowerCase())
    return c.iface.parseLog({ topics, data })
  })
  assert.deepEqual(events.map(e => e.name), ['FixtureBatches', 'WithdrawalsFinalized', 'FixtureEntitlement', 'FixtureEntitlement'])
  const [batches, finalized, one, two] = events.map(e => Array.from(e.args))
  const split = (a > 1001n) !== (b > 1001n)
  assert.deepEqual(batches, [split ? 2n : 1n, split ? 1n : 2n, 2n, BUDGET - total * UNIT])
  assert.deepEqual(finalized.slice(0, 4), [1n, 2n, total * UNIT, 2n * SHARES])
  const start = finalized[4] - BigInt(FINAL)
  assert.deepEqual(one, [1n, start + 86400n, start + 90000n, SHARES, a * UNIT, p * UNIT])
  assert.deepEqual(two, [2n, start + 172800n, start + 176400n, SHARES, b * UNIT, q * UNIT])
  return r.out.map(v => {
    assert.ok(v >= 0n && v <= BigInt(Number.MAX_SAFE_INTEGER))
    return Number(v)
  })
}

async function withdrawalExecutor({deploy, call, C}) {
  const c = await deploy(WQ_CONTRACT)
  return async row => {
    assert.ok(Array.isArray(row) && row.length === 2 && row.every(k => Number.isInteger(k) && k >= 990 && k <= 1010))
    const r = await call(c, C, FINAL, 'measure', row)
    return decodeWithdrawal(c, row, r)
  }
}

module.exports = {WQ03_SHA256, WQ_CONTRACT, WQ_ABI, withdrawalQueue, withdrawalExecutor, decodeWithdrawal}
