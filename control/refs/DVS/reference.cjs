'use strict'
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
  return (lo,hi) => text.slice(lo-1,hi).join('\n')
}
function compileSource() {
  const s=lines('DVS01'), l=lines('DVS02'), storage=lines('DVS03'), dec=lines('DVS04')
  const gov=lines('DVS06'), events=lines('DVS07')
  const code=`// SPDX-License-Identifier: AGPL-3.0-only
pragma solidity =0.7.6;
pragma experimental ABIEncoderV2;

interface IERC20Metadata {
    function decimals() external pure returns (uint8);
    function safeTransfer(address,uint) external;
}
${storage(4,121)}
${dec(12,61)}
${l(58,59)}
    ${l(63,77)}
    ${l(113,117)}
    ${l(184,188)}
    ${l(205,214)}
    ${l(228,243)}
    ${l(256,272)}
    ${l(289,304)}
    ${l(316,335)}
    ${l(377,393)}
    ${l(407,425)}
    ${l(451,509)}
    ${l(745,797)}
    ${l(988,990)}
    ${l(1099,1121)}
}

contract ReportPairRef {
    ${events(93,98)}
    ${events(108,114)}
    ${events(119,123)}
    ${events(128,132)}
    ${gov(445,455)}
    ${s(115,205)}
    ${s(399,496)}
        } else { revert("outside scope"); }
    }

    address constant PRIMARY = address(0x1001);
    address constant FALLBACK_PROVIDER = address(0x1002);
    address constant BUYER = address(0x1004);
    address constant OTHER = address(0x1005);
    address constant TREASURY = address(0x1006);
    uint96 constant EXPIRY = 1700000000;
    bytes32 constant H = bytes32(uint256(1));
    bytes32 constant L = bytes32(uint256(2));
    mapping(address=>address) holder;
    mapping(address=>uint) balances;
    mapping(address=>uint) paid;
    mapping(address=>uint) received;
    mapping(bytes32=>uint) reporters;
    uint reserve;

    constructor() {
        _isValidFee(25e14);
        _isValidFee(5e14);
        _isValidPeriod(3 days);
        LibDIVAStorage.GovernanceStorage storage gs = LibDIVAStorage._governanceStorage();
        gs.treasury = TREASURY;
        gs.fallbackDataProvider = FALLBACK_PROVIDER;
        gs.fees.push(LibDIVAStorage.Fees(block.timestamp,25e14,5e14));
        gs.settlementPeriods.push(LibDIVAStorage.SettlementPeriods(
            block.timestamp,3 days,3 days,3 days,3 days));
        initializePool(H,true);
        initializePool(L,false);
        require(reserve == 200e6);
    }

    function initializePool(bytes32 pid,bool upper) private {
        LibDIVA.PoolParams memory f;
        f.referenceAsset = "Index";
        f.expiryTime = EXPIRY;
        f.floor = upper ? 150e18 : 50e18;
        f.inflection = upper ? 190e18 : 60e18;
        f.cap = upper ? 200e18 : 100e18;
        f.gradient = upper ? 800000 : 200000;
        f.collateralAmount = 100e6;
        f.capacity = 100e6;
        f.collateralToken = address(this);
        f.dataProvider = PRIMARY;
        f.longRecipient = upper ? BUYER : OTHER;
        f.shortRecipient = upper ? OTHER : BUYER;
        require(LibDIVA._validateInputParamsCreateContingentPool(f,6));
        LibDIVAStorage.Pool storage p = LibDIVAStorage._poolStorage().pools[pid];
        p.floor = f.floor;
        p.inflection = f.inflection;
        p.cap = f.cap;
        p.gradient = f.gradient;
        p.collateralBalance = f.collateralAmount;
        p.capacity = f.capacity;
        p.expiryTime = f.expiryTime;
        p.statusTimestamp = block.timestamp;
        p.collateralToken = f.collateralToken;
        p.dataProvider = f.dataProvider;
        p.referenceAsset = f.referenceAsset;
        p.longToken = upper ? address(0x2101) : address(0x2201);
        p.shortToken = upper ? address(0x2102) : address(0x2202);
        require(p.statusFinalReferenceValue == LibDIVAStorage.Status.Open);
        require(p.indexFees == 0 && p.indexSettlementPeriods == 0);
        holder[p.longToken] = f.longRecipient;
        holder[p.shortToken] = f.shortRecipient;
        balances[p.longToken] = f.collateralAmount;
        balances[p.shortToken] = f.collateralAmount;
        reserve += f.collateralAmount;
    }
    function decimals() external pure returns (uint8) { return 6; }
    function safeTransfer(address receiver,uint amount) external {
        require(msg.sender == address(this) && reserve >= amount);
        reserve -= amount;
        received[receiver] += amount;
    }
    function confirm(bytes32 pid,uint rawValue) external {
        require(rawValue <= 250e18 && rawValue % 1e16 == 0);
        _setFinalReferenceValue(pid,rawValue,false,LibDIVAStorage._poolStorage(),LibDIVAStorage._governanceStorage());
        reporters[pid] = msg.sender == PRIMARY ? 0 : msg.sender == FALLBACK_PROVIDER ? 1 : 2;
    }
    function redeem(bytes32 _poolId, address _positionToken) external {
        LibDIVAStorage.Pool storage _pool = LibDIVAStorage._poolStorage().pools[_poolId];
        LibDIVAStorage.GovernanceStorage storage _gs = LibDIVAStorage._governanceStorage();
        ${s(213,215)}
        ${s(231,239)}
        require(_pool.statusFinalReferenceValue == LibDIVAStorage.Status.Confirmed);
        ${s(292,292)}
        uint _amount = 100e6;
        require(holder[_positionToken] == msg.sender && balances[_positionToken] == _amount);
        balances[_positionToken] = 0;
        ${s(301,315)}
        paid[_positionToken] = _amountToReturn;
        ${s(317,328)}

    function summary(uint mode,uint quote) external view returns (uint[20] memory out) {
        require(mode < 16 && quote <= 25000);
        LibDIVAStorage.Pool storage a = LibDIVAStorage._poolStorage().pools[H];
        LibDIVAStorage.Pool storage b = LibDIVAStorage._poolStorage().pools[L];
        require(a.statusFinalReferenceValue == LibDIVAStorage.Status.Confirmed);
        require(b.statusFinalReferenceValue == LibDIVAStorage.Status.Confirmed);
        require(balances[a.longToken] == 0 && balances[a.shortToken] == 0);
        require(balances[b.longToken] == 0 && balances[b.shortToken] == 0);
        require(a.finalReferenceValue % 1e16 == 0 && b.finalReferenceValue % 1e16 == 0);
        out[0] = mode;
        out[1] = quote;
        out[2] = a.statusTimestamp - EXPIRY;
        out[3] = b.statusTimestamp - EXPIRY;
        out[4] = reporters[H];
        out[5] = reporters[L];
        out[6] = a.finalReferenceValue / 1e16;
        out[7] = b.finalReferenceValue / 1e16;
        out[8] = paid[a.longToken];
        out[9] = paid[a.shortToken];
        out[10] = paid[b.longToken];
        out[11] = paid[b.shortToken];
        out[12] = a.collateralBalance;
        out[13] = b.collateralBalance;
        out[14] = LibDIVA._getClaim(address(this),TREASURY);
        out[15] = LibDIVA._getClaim(address(this),PRIMARY);
        out[16] = LibDIVA._getClaim(address(this),FALLBACK_PROVIDER);
        out[17] = received[BUYER];
        out[18] = out[17] >= 150e6 ? 1 : 0;
        out[19] = out[17] / 10;
        require(out[17] == out[8] + out[11] && received[OTHER] == out[9] + out[10]);
        require(reserve == out[12] + out[13] + out[14] + out[15] + out[16]);
        require(reserve + received[BUYER] + received[OTHER] == 200e6);
    }
}`
  return code.replace(/unchecked\s*\{/g,'{')
    .replace(/revert ([A-Za-z0-9_]+)\(\);/g,'revert("$1");')
    .replace(/10\*\*_collateralTokenDecimals/g,'uint256(10)**_collateralTokenDecimals')
    .replace(/10\*\*\(18 - _collateralTokenDecimals\)/g,'uint256(10)**(18 - _collateralTokenDecimals)')
}
module.exports = {compileSource}
