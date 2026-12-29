'use strict'
// Compile named upstream function bodies verbatim within explicitly scoped contexts.
// No adapter is a deployed protocol instance. Price feeds, account roles and clocks are supplied.
const fs=require('node:fs')
function section(s,a,b){const i=s.indexOf(a),j=s.indexOf(b,i+a.length);if(i<0||j<=i)throw Error('unmapped upstream block');return s.slice(i,j)}
function funding(){
 const src=fs.readFileSync('PF02.sol','utf8')
 const methods=section(src,'function _proportionalSkew()', 'function _proportionalElapsed()')+
  section(src,'function _currentFundingVelocity()', '/*\n     * The new entry')
 return `pragma solidity =0.7.6;
 library Signed {
  function multiplyDecimal(int x,int y) internal pure returns(int){return x*y/1e18;}
  function divideDecimal(int x,int y) internal pure returns(int){return x*1e18/y;}
  function add(int x,int y) internal pure returns(int){return x+y;}
 }
 contract Funding {
  using Signed for int; int constant _UNIT = 1e18;
  Funding marketState; int public marketSkew; int public fundingRateLastRecomputed;
  function _min(int x,int y) private pure returns(int){return x<y?x:y;}
  function _max(int x,int y) private pure returns(int){return x>y?x:y;}
  function _marketKey() private pure returns(bytes32){return bytes32(0);}
  function _skewScale(bytes32) private pure returns(uint){return 1000000e18;}
  function _maxFundingVelocity(bytes32) private pure returns(uint){return 3e18;}
  function _proportionalElapsed() private pure returns(int){return 1e18;}
  ${methods}
  function paths(int s,int p) external returns(int,int,int,int){
    marketState=this; marketSkew=s*1e18; fundingRateLastRecomputed=0;
    int f1=_unrecordedFunding(uint(p*1e18));int mid=_currentFundingRate();
    fundingRateLastRecomputed=mid;marketSkew=-s*1e18;
    int f2=_unrecordedFunding(2000e18);
    return(mid/1e12,_currentFundingRate()/1e12,-10*f1/5e11,-10*(f1+f2)/5e11);
  }
 }`
}
function liquidation(){
 const src=fs.readFileSync('LQ02.sol','utf8')
 const constants=['DEFAULT_LIQUIDATION_CLOSE_FACTOR','CLOSE_FACTOR_HF_THRESHOLD','MIN_BASE_MAX_CLOSE_FACTOR_THRESHOLD','MIN_LEFTOVER_BASE'].map(v=>src.match(new RegExp('uint256 (?:public|internal) constant '+v+' = [^;]+;'))[0]).join('\n')
 const close=section(src,'uint256 maxLiquidatableDebt = vars.userReserveDebt;', 'vars.actualDebtToLiquidate = params.debtToCover')
 const dust=section(src,'if (\n      vars.actualDebtToLiquidate < vars.userReserveDebt', '// If the collateral being liquidated is equal')
 return `pragma solidity =0.7.6;
 library Errors { string internal constant MUST_NOT_LEAVE_DUST="DUST"; }
 library BPS {function percentMul(uint x,uint r) internal pure returns(uint){return (x*r+5000)/10000;}}
 contract Liquid {
 using BPS for uint;
 ${constants}
 struct Context {uint userReserveDebt;uint userReserveCollateralInBaseCurrency;uint userReserveDebtInBaseCurrency;uint healthFactor;uint totalDebtInBaseCurrency;uint debtAssetUnit;uint debtAssetPrice;uint userCollateralBalance;uint actualDebtToLiquidate;uint actualCollateralToLiquidate;uint liquidationProtocolFeeAmount;uint collateralAssetPrice;uint collateralAssetUnit;}
 function closeCap(Context memory vars) private pure returns(uint) {
  ${close}
  return maxLiquidatableDebt;
 }
 function checkDust(Context memory vars) private pure {${dust}}
 function exit(uint d,uint z) external pure returns(uint,uint,uint,uint,uint){
  Context memory v;v.debtAssetUnit=1e6;v.debtAssetPrice=1e8;v.collateralAssetUnit=1e8;v.collateralAssetPrice=1e8;
  v.userReserveDebt=d*1e6;v.userReserveDebtInBaseCurrency=d*1e8;v.totalDebtInBaseCurrency=d*1e8;
  v.userCollateralBalance=d*109e6;v.userReserveCollateralInBaseCurrency=v.userCollateralBalance;v.healthFactor=981e15;
  uint first=closeCap(v);v.actualDebtToLiquidate=first;v.actualCollateralToLiquidate=(first*100).percentMul(10800);checkDust(v);
  v.userReserveDebt-=first;v.userReserveDebtInBaseCurrency=v.userReserveDebt*100;v.totalDebtInBaseCurrency=v.userReserveDebtInBaseCurrency;
  v.userCollateralBalance-=v.actualCollateralToLiquidate;v.userReserveCollateralInBaseCurrency=v.userCollateralBalance;
  v.healthFactor=v.userCollateralBalance.percentMul(9000)*1e18/v.totalDebtInBaseCurrency;
  uint cap=closeCap(v);require(z*1e6<=cap,"CAP");v.actualDebtToLiquidate=z*1e6;v.actualCollateralToLiquidate=(z*1e8).percentMul(10800);
  checkDust(v);uint r=v.userReserveDebt-z*1e6;uint c=v.userCollateralBalance-v.actualCollateralToLiquidate;
  return(first/1e6,r/1e6,c/1e6,(r==0||c.percentMul(9000)>=r*100)?1:0,(first/1e6+z)*8);
 }
 }`
}
module.exports={funding,liquidation}
