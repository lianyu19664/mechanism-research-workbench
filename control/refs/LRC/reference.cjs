'use strict'
// Controller-owned excerpts. The original seven source bodies remain byte-for-byte pinned.
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const crypto = require('node:crypto')
const sources = require('./sources.json')
function lines(id) {
  const item = sources.find(x => x.id === id)
  const raw = fs.readFileSync(path.join(__dirname,path.basename(item.url)+'.src'))
  assert.equal(raw.length,item.bytes)
  assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),item.raw_sha256)
  const text = raw.toString('utf8').split('\n')
  return (lo,hi=lo) => {
    assert.ok(0 < lo && lo <= hi && hi <= text.length)
    return text.slice(lo-1,hi).join('\n')
  }
}

function compileSource() {
  const tm=lines('LRC01'), sp=lines('LRC02'), base=lines('LRC03'), math=lines('LRC04')
  const safe=lines('LRC05'), bo=lines('LRC06')
  const plain = text => text.replace(/\boverride\b/g,'')
  const asOwner = (lo,hi) => sp(lo,hi).replaceAll('msg.sender','owner')
  // L991 is outside the excerpt. No actual pool receives ETH or invokes a token.
  assert.equal(sp(991).trim(),'StabilityPoolETHBalanceUpdated(ETH);')
  return `// SPDX-License-Identifier: MIT
pragma solidity =0.7.6;
${safe(21,161)}
${math(8,113)}
interface IActivePool {}
interface IDefaultPool {}
contract RecoveryOrderRef {
    using SafeMath for uint;
    ${lines('LRC07')(6)}
    ${base(19,36)}
    ${base(47,58)}
    ${base(74,92)}
    ${tm(48)}
    ${tm(64,83)}
    ${tm(99,109)}
    ${tm(122,168)}
    ${tm(212)}
    ${tm(214,215)}
    ${tm(222,229)}
    ${tm(467,489)}
    ${tm(779,794)}
    ${plain(tm(1036,1051))}
    ${plain(tm(1099,1124))}
    ${plain(tm(1138,1154))}
    ${tm(1162,1166)}
    ${tm(1244,1257)}
    ${tm(1259)}
    ${tm(1287,1323)}
    ${tm(1336,1348)}
    ${tm(1418,1423)}
    ${tm(1433,1435)}
    ${bo(535,537)}
    ${bo(547,553)}
    ${sp(153,185)}
    ${sp(193,198)}
    ${sp(205)}
    ${sp(214)}
    ${sp(219,220)}
    ${sp(224,225)}
    ${sp(236,239)}
    ${sp(244,249)}
    ${sp(495,507).replace('external view override','internal view')}
    ${sp(531,626)}
    ${sp(641,646)}
    ${plain(sp(655,682))}
    ${plain(sp(753,819))}
    ${sp(872,918)}
    ${sp(951,962)}
    ${sp(973,980)}

    address constant A = address(0x2001);
    address constant B = address(0x2002);
    address constant C = address(0x2003);
    address constant OBS = address(0x3001);
    address constant OTHER = address(0x3002);
    uint initialColl;
    uint initialDebt;
    uint afterFirst;
    mapping(address => uint) surplus;

    function getEntireSystemColl() internal view returns (uint) { return initialColl; }
    function getEntireSystemDebt() internal view returns (uint) { return initialDebt; }
    function _requireMoreThanOneTroveInSystem(uint length) private view {
        // The fixture has one owner per active trove and no separate sorted list.
        require(length == TroveOwners.length && length > 1);
    }
    function _liquidateNormalMode(IActivePool,IDefaultPool,address,uint)
        internal pure returns (LiquidationValues memory) { revert("outside scope"); }

    ${tm(349,370)}
        require(_ICR >= MCR && vars.pendingDebtReward == 0 && vars.pendingCollReward == 0);
        ${tm(405).replace('} else if','if')}
            ${tm(407,412)}
            surplus[_borrower] = surplus[_borrower].add(singleLiquidation.collSurplus);
        ${tm(417,426)}

    ${tm(688,732)}
                if (vars.i == 0) afterFirst = LiquityMath._computeCR(vars.entireSystemColl,vars.entireSystemDebt,_price);
    ${tm(733,745)}

    function exactMilli(uint value) private pure returns (uint) {
        require(value % 1e15 == 0);
        return value / 1e15;
    }
    function openOne(address who,uint debt,uint coll) private returns (uint drawn) {
        require(!_checkRecoveryMode(150e18) && Troves[who].status == Status.nonExistent);
        uint net = _getNetDebt(debt);
        drawn = net.sub(net.div(201));
        uint fee = _calcBorrowingFee(_calcBorrowingRate(0),drawn);
        _requireUserAcceptsFee(fee,drawn,BORROWING_FEE_FLOOR);
        _requireAtLeastMinNetDebt(drawn.add(fee));
        require(_getCompositeDebt(drawn.add(fee)) == debt);
        _requireICRisAboveMCR(LiquityMath._computeCR(coll,debt,150e18));
        initialColl = initialColl.add(coll);
        initialDebt = initialDebt.add(debt);
        _requireNewTCRisAboveCCR(_getTCR(150e18));
        Troves[who] = Trove(debt,coll,coll,Status.active,0);
        _addTroveOwnerToArray(who);
        totalStakes = totalStakes.add(coll);
    }
    function deposit(address owner,uint _amount) private {
        address _frontEndTag = address(0);
        _requireUserHasNoDeposit(owner);
        ${asOwner(317,319)}
        ${asOwner(321,321)}
        ${asOwner(328,330)}
        ${asOwner(333,333)}
        ${asOwner(337,340)}
        ${sp(826,828)}
        ${asOwner(344,348)}
        require(depositorETHGain == 0 && LUSDLoss == 0);
    }
    function seed(uint order,uint h) private returns (address[] memory list) {
        require((order == 1 || order == 2) && h >= 13500 && h < 15900);
        uint drawn = openOne(C,9000e18,h*1e16);
        drawn = drawn.add(openOne(A,3000e18,36e18));
        drawn = drawn.add(openOne(B,6000e18,75e18));
        require(initialDebt == 18000e18 && initialColl == 111e18 + h*1e16 && drawn >= 12000e18);
        require(TroveOwners[0] == C && TroveOwners[1] == A && TroveOwners[2] == B);
        deposit(OBS,4000e18);
        deposit(OTHER,8000e18);
        require(getMaxAmountToOffset() == 11999e18);
        list = new address[](2);
        list[0] = order == 1 ? A : B;
        list[1] = order == 1 ? B : A;
    }
    function offsetOnce(uint _debtToOffset, uint _collToAdd) private returns (uint) {
        ${sp(516)}
        require(totalLUSD != 0 && _debtToOffset != 0);
        ${sp(521,524)}
        ${sp(633)}
        // Account only for the collateral assigned by the batch. External receipt is assumed.
        ETH = ETH.add(_collToAdd);
        return ETHGainPerUnitStaked;
    }
    function withdraw(address owner,uint _amount) private returns (uint,uint) {
        ${asOwner(365,366)}
        ${asOwner(372,376)}
        ${asOwner(379,379)}
        ${asOwner(383,386)}
        require(LUSDtoWithdraw > 0);
        _decreaseLUSD(LUSDtoWithdraw);
        ${asOwner(392,396)}
        uint newETH = ETH.sub(depositorETHGain);
        ${sp(834,835)}
        return (LUSDtoWithdraw,depositorETHGain);
    }
    function distribute(LiquidationTotals memory totals, uint[19] memory out) private {
        uint d = totals.totalDebtToOffset;
        uint c = totals.totalCollToSendToSP;
        require(d > 0 && totals.totalDebtInSequence == d && d % 1e18 == 0);
        require(totals.totalCollInSequence == c + totals.totalCollGasCompensation + totals.totalCollSurplus);
        require(totals.totalDebtToRedistribute == 0 && totals.totalCollToRedistribute == 0);
        require(surplus[A] + surplus[B] == totals.totalCollSurplus && surplus[C] == 0);
        require(totalStakes + totals.totalCollInSequence == initialColl);
        out[7] = d / 1e18;
        out[8] = exactMilli(c);
        out[9] = exactMilli(totals.totalCollGasCompensation);
        out[10] = exactMilli(totals.totalCollSurplus);
        uint ethUnit = offsetOnce(d,c);
        require(currentScale == 0 && scaleToSum[0] == ethUnit * 1e18);
        require(lastETHError_Offset == 0 && lastLUSDLossError_Offset == 12000e18);
        ${tm(650)}
        ${tm(676,678)}
        out[11] = totalLUSDDeposits / 1e18;
        out[12] = ethUnit;
        out[13] = P / 1e9;
        out[14] = P % 1e9;
        (uint returned,uint reward) = withdraw(OBS,4000e18);
        require(reward > 0 && reward <= c && returned <= 4000e18);
        require(getCompoundedLUSDDeposit(OBS) == 0 && getDepositorETHGain(OBS) == 0);
        require(getCompoundedLUSDDeposit(OTHER) + 12000 == totalLUSDDeposits);
        require(ETH == getDepositorETHGain(OTHER));
        out[15] = returned / 1e9;
        out[16] = returned % 1e9;
        out[17] = exactMilli(reward);
        out[18] = (40020e18 - returned + reward - 1) / reward;
    }
    function batch(uint order,uint h) external returns (uint[19] memory out) {
        address[] memory list = seed(order,h);
        uint start = _getTCR(100e18);
        uint otherICR = getCurrentICR(list[1],100e18);
        require(start < CCR && getCurrentICR(list[0],100e18) < start);
        require(getCurrentICR(list[0],100e18) >= MCR && otherICR >= MCR);
        LiquidationTotals memory totals = _getTotalFromBatchLiquidate_RecoveryMode(
            IActivePool(address(0)), IDefaultPool(address(0)), 100e18, getMaxAmountToOffset(), list);
        require(Troves[list[0]].status == Status.closedByLiquidation);
        require((Troves[list[1]].status == Status.closedByLiquidation) == (afterFirst < CCR));
        require(Troves[C].status == Status.active && TroveOwners[0] == C);
        for (uint j = 0; j < TroveOwners.length; j++) {
            require(Troves[TroveOwners[j]].arrayIndex == j && getCurrentICR(TroveOwners[j],100e18) >= MCR);
        }
        require(afterFirst > otherICR);
        out[0] = order;
        out[1] = h;
        out[2] = start / 1e9;
        out[3] = start % 1e9;
        out[4] = afterFirst / 1e9;
        out[5] = afterFirst % 1e9;
        out[6] = afterFirst < CCR ? 1 : 0;
        distribute(totals,out);
    }
}`
}
module.exports = {compileSource}
