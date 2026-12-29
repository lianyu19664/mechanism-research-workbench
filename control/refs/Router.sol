pragma solidity =0.6.6;
import "./RT02.sol";
contract Router {
    function out(uint256 x) external pure returns(uint256) {
        if(x==0)return 0; // no call to V2 for inactive legs
        return UniswapV2Library.getAmountOut(x,997,1440);
    }
}
