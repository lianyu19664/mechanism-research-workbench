'use strict'
const fs = require('node:fs')
const path = require('node:path')
const crypto = require('node:crypto')
const assert = require('node:assert/strict')
const metadata = require('./lock.json')

// Source texts are local, pre-pinned inputs to this adapter. No fetching at runtime.
function source(id) {
  const entry = metadata.find(s => s.id === id)
  const bytes = fs.readFileSync(path.join(__dirname, '..', id + '.sol'))
  assert.equal(bytes.length, entry.bytes)
  assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'), entry.raw_sha256)
  return bytes.toString('utf8')
}
function library(id, name) {
  const text = source(id)
  const index = text.indexOf('library ' + name + ' {')
  assert.ok(index >= 0)
  return text.slice(index)
}
function optionBands() {
  const src = source('OCX02').split('\n')
  const lines = (a, b) => src.slice(a - 1, b).join('\n')
  const fpi = library('OCX03', 'FixedPointInt256').replace('library FixedPointInt256 {', 'library FPI {')
  const fullMethods = [[529,559], [572,592], [870,894], [927,942], [1107,1114],
    [1134,1164], [1172,1190], [1198,1214], [1241,1249]].map(([a,b]) => lines(a,b)).join('\n')
  return `pragma solidity =0.7.6;
pragma experimental ABIEncoderV2;
${library('OCX06', 'SignedSafeMath')}
${library('OCX07', 'SafeMath')}
${library('OCX08', 'SignedConverter')}
${fpi}
library MarginVault {
    struct Vault {
        address[] shortOtokens;
        address[] longOtokens;
        address[] collateralAssets;
        uint256[] shortAmounts;
        uint256[] longAmounts;
        uint256[] collateralAmounts;
    }
}
contract OptionBandsRef {
    using FPI for FPI.FixedPointInt;
    ${lines(28,28)}
    ${lines(34,54)}
    ${lines(60,60)}
    ${lines(595,601)}
    address constant U = address(1);
    address constant Q = address(2);
    uint constant T = 1699948800;
    uint internal price;
    OptionBandsRef internal oracle;
    constructor() { oracle = this; }
    function getExpiryPrice(address asset, uint expiry) external view returns (uint, bool) {
        require((asset == U || asset == Q) && expiry == T);
        return (asset == U ? price : 100000000, true);
    }
    function _getVaultDetails(MarginVault.Vault memory v, uint kind)
        internal pure returns (VaultDetails memory d)
    {
        d.shortUnderlyingAsset = U;
        d.longUnderlyingAsset = U;
        d.shortCollateralAsset = U;
        d.longCollateralAsset = U;
        d.shortStrikeAsset = Q;
        d.longStrikeAsset = Q;
        d.shortExpiryTimestamp = T;
        d.longExpiryTimestamp = T;
        d.shortStrikePrice = uint256(uint160(v.shortOtokens[0]));
        d.longStrikePrice = uint256(uint160(v.longOtokens[0]));
        d.shortCollateralDecimals = 18;
        d.longCollateralDecimals = 18;
        d.collateralDecimals = 18;
        d.hasShort = true;
        d.hasLong = true;
        d.hasCollateral = v.collateralAssets.length != 0;
        d.vaultType = kind;
    }
    ${fullMethods}
    ${lines(610,635)}
        require(block.timestamp >= otokenDetails.otokenExpiry);
        ${lines(722,758)}
    }
    function side(uint ks, uint kl, uint deposit) internal view returns (uint) {
        MarginVault.Vault memory v;
        v.shortOtokens = new address[](1);
        v.longOtokens = new address[](1);
        v.shortOtokens[0] = address(uint160(ks));
        v.longOtokens[0] = address(uint160(kl));
        v.shortAmounts = new uint[](1);
        v.longAmounts = new uint[](1);
        v.shortAmounts[0] = 1e8;
        v.longAmounts[0] = 1e8;
        uint n = deposit == 0 ? 0 : 1;
        v.collateralAssets = new address[](n);
        v.collateralAmounts = new uint[](n);
        if (n == 1) {
            v.collateralAssets[0] = U;
            v.collateralAmounts[0] = deposit;
        }
        (uint pay, bool ok) = getExcessCollateral(v, 0);
        require(ok);
        return pay;
    }
    function pair(uint lo, uint hi, uint locked) internal view returns (uint,uint) {
        FPI.FixedPointInt memory one = FPI.fromScaledUint(1e8, 8);
        FPI.FixedPointInt memory low = FPI.fromScaledUint(lo, 8);
        FPI.FixedPointInt memory high = FPI.fromScaledUint(hi, 8);
        require(_getCallSpreadMarginRequired(one, one, high, low).isEqual(ZERO));
        require(_getCallSpreadMarginRequired(one, one, low, high).isEqual(FPI.fromScaledUint(locked, 18)));
        return (side(hi, lo, 0), side(lo, hi, locked));
    }
    function settle(int h, int l) external returns (uint[13] memory out) {
        require(h >= -99375 && h <= 87500 && l >= -80000 && l < 80000);
        price = uint(16000000000 + 160000*h + l);
        require(price >= 1e8 && price <= 300e8);
        (uint a, uint r) = pair(60e8, 100e8, 4e17);
        (uint b, uint s) = pair(160e8, 200e8, 2e17);
        require(a+r <= 4e17 && b+s <= 2e17);
        require(a+r+1 >= 4e17 && b+s+1 >= 2e17);
        out[0] = price;
        out[1] = a / 1e9; out[2] = a % 1e9;
        out[3] = b / 1e9; out[4] = b % 1e9;
        out[5] = (a+b) / 1e9; out[6] = (a+b) % 1e9;
        out[7] = r / 1e9; out[8] = r % 1e9;
        out[9] = s / 1e9; out[10] = s % 1e9;
        out[11] = 6e17 - (a+b+r+s);
        out[12] = a+b >= 3e17 ? 1 : 0;
    }
}`
}
module.exports = {optionBands}
