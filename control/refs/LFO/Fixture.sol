// SPDX-License-Identifier: GPL-2.0-or-later
pragma solidity =0.7.6;

import "LFO/v3/UniswapV3Factory.sol";
import "LFO/v3/interfaces/IUniswapV3Pool.sol";

// Synthetic no-tax atoms. Funding is available exactly once per fixture account.
contract LfoCoin {
    mapping(address => uint256) public balanceOf;
    mapping(address => bool) private funded;
    event Transfer(address indexed from, address indexed to, uint256 amount);
    function fund() external {
        require(!funded[msg.sender]);
        funded[msg.sender] = true;
        balanceOf[msg.sender] = 100000000;
        emit Transfer(address(0),msg.sender,100000000);
    }
    function transfer(address to, uint256 amount) external returns (bool) {
        require(balanceOf[msg.sender] >= amount);
        balanceOf[msg.sender] -= amount;
        balanceOf[to] += amount;
        emit Transfer(msg.sender,to,amount);
        return true;
    }
}

contract LfoAccount {
    address private owner;
    IUniswapV3Pool private main;
    IUniswapV3Pool private side;
    LfoCoin private cash0;
    LfoCoin private cash1;
    bool private charged;
    address private constant SINK = address(0xfee);

    constructor(address a,address b,bool paying) {
        owner = msg.sender;
        main = IUniswapV3Pool(a);
        side = IUniswapV3Pool(b);
        cash0 = LfoCoin(main.token0());
        cash1 = LfoCoin(main.token1());
        require(main.fee() == 3000 && side.fee() == 500);
        require(side.token0() == address(cash0) && side.token1() == address(cash1));
        charged = paying;
        cash0.fund();
        cash1.fund();
    }

    function pay() private {
        require(msg.sender == owner);
        if (charged) require(cash1.transfer(SINK,1000));
    }
    function deposit(bool second,uint128 amount) external returns (uint256,uint256) {
        pay();
        IUniswapV3Pool pool = second ? side : main;
        return pool.mint(address(this),-120,120,amount,"");
    }
    function pull(uint128 amount) external returns (uint256 a,uint256 b,uint128 c,uint128 d) {
        pay();
        (a,b) = main.burn(-120,120,amount);
        pay();
        (c,d) = main.collect(address(this),-120,120,uint128(-1),uint128(-1));
    }
    function trade(bool second,bool down,uint160 limit) external returns (uint256,uint256) {
        pay();
        IUniswapV3Pool pool = second ? side : main;
        require((down ? cash0 : cash1).balanceOf(address(this)) >= 5000000);
        (int256 d0, int256 d1) = pool.swap(address(this),down,5000000,limit,"");
        (uint160 spot,,,,,,) = pool.slot0();
        require(spot == limit);
        if (down) return (uint256(d0),uint256(-d1));
        return (uint256(d1),uint256(-d0));
    }
    function uniswapV3MintCallback(uint256 x,uint256 y,bytes calldata) external {
        require(msg.sender == address(main) || msg.sender == address(side));
        if (x > 0) require(cash0.transfer(msg.sender,x));
        if (y > 0) require(cash1.transfer(msg.sender,y));
    }
    function uniswapV3SwapCallback(int256 x,int256 y,bytes calldata) external {
        require(msg.sender == address(main) || msg.sender == address(side));
        if (x > 0) require(cash0.transfer(msg.sender,uint256(x)));
        if (y > 0) require(cash1.transfer(msg.sender,uint256(y)));
    }
    function snapshot() external view returns (uint256[20] memory v) {
        v[0] = cash0.balanceOf(address(this));
        v[1] = cash1.balanceOf(address(this));
        v[2] = cash1.balanceOf(SINK);
        (v[3],,,,,,) = main.slot0();
        (v[4],,,,,,) = side.slot0();
        v[5] = main.liquidity();
        v[6] = side.liquidity();
        v[7] = main.feeGrowthGlobal0X128();
        v[8] = main.feeGrowthGlobal1X128();
        v[9] = side.feeGrowthGlobal0X128();
        v[10] = side.feeGrowthGlobal1X128();
        bytes32 key = keccak256(abi.encodePacked(address(this),int24(-120),int24(120)));
        (v[11],v[12],v[13],v[14],v[15]) = main.positions(key);
        v[16] = cash0.balanceOf(address(main));
        v[17] = cash1.balanceOf(address(main));
        v[18] = cash0.balanceOf(address(side));
        v[19] = cash1.balanceOf(address(side));
    }
}
