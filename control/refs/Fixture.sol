// SPDX-License-Identifier: GPL-2.0-or-later
pragma solidity =0.7.6;
pragma abicoder v2;
import "./staker/UniswapV3Staker.sol";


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
    // One static tuple ABI-encodes to the same twelve words as the manager.
    struct Position {
        uint96 nonce; address operator; address token0; address token1; uint24 fee;
        int24 lower; int24 upper; uint128 liquidity;
        uint256 growth0; uint256 growth1; uint128 owed0; uint128 owed1;
    }
    function positions(uint256 id) external pure returns(Position memory p){
        p.token0=address(11);p.token1=address(22);p.fee=3000;
        p.lower=-60;p.upper=60;p.liquidity=id==1?3:4;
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
