// SPDX-License-Identifier: GPL-2.0-or-later
pragma solidity =0.7.6;
pragma abicoder v2;
import "./staker/UniswapV3Staker.sol";
import "./RT02.sol";

// Only the position manager, ERC20 and flat pool oracle are synthetic.
// Reward computation, stake/unstake, transfer checks and ledger are the upstream implementation.
contract Fixture {
    mapping(address => uint256) public balanceOf;
    mapping(uint256 => bool) public deposited;
    constructor(){balanceOf[msg.sender]=96;}
    function transferFrom(address from,address to,uint256 n) external returns(bool){
        require(n<=balanceOf[from]); balanceOf[from]-=n;balanceOf[to]+=n;return true;
    }
    function transfer(address to,uint256 n) external returns(bool){
        require(n<=balanceOf[msg.sender]);balanceOf[msg.sender]-=n;balanceOf[to]+=n;return true;
    }
    function positions(uint256 id) external pure returns(uint96,address,address,address,uint24,int24,int24,uint128,uint256,uint256,uint128,uint128){
        return (0,address(0),address(11),address(22),3000,-60,60,id==1?3:4,0,0,0,0);
    }
    function pool() external view returns(address){
        return PoolAddress.computeAddress(address(this),PoolAddress.PoolKey(address(11),address(22),3000));
    }
    function deposit(address st,uint256 id) external {
        require((id==1||id==2)&&!deposited[id]);deposited[id]=true;
        UniswapV3Staker(st).onERC721Received(msg.sender,msg.sender,id,"");
    }
}
contract FlatPool {
    function snapshotCumulativesInside(int24,int24) external view returns(int56,uint160,uint32){
        return (0,uint160((block.timestamp << 128)/8),uint32(block.timestamp));
    }
}
contract Router {
    function out(uint256 x) external pure returns(uint256) {
        if(x==0)return 0; // no call to V2 for inactive legs
        return UniswapV2Library.getAmountOut(x,997,1440);
    }
}
