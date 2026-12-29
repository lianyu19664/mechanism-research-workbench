// SPDX-License-Identifier: MIT
pragma solidity 0.8.10;
import "./ct/CErc20Immutable.sol";
import "./ct/JumpRateModel.sol";

contract AssetFixture {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint256 public constant totalSupply = 1000000;
    event Transfer(address indexed from, address indexed to, uint256 amount);
    constructor(address a, address b) {
        balanceOf[a] = 190000;
        balanceOf[b] = 810000;
    }
    function approve(address spender, uint256 amount) external returns (bool) {
        allowance[msg.sender][spender] = amount;
        return true;
    }
    function transferFrom(address from, address to, uint256 amount) external returns (bool) {
        allowance[from][msg.sender] -= amount;
        return move(from, to, amount);
    }
    function transfer(address to, uint256 amount) external returns (bool) {
        return move(msg.sender, to, amount);
    }
    function move(address from, address to, uint256 amount) private returns (bool) {
        balanceOf[from] -= amount;
        balanceOf[to] += amount;
        emit Transfer(from, to, amount);
        return true;
    }
}

contract ControllerFixture {
    bool public constant isComptroller = true;
    function mintAllowed(address, address, uint256) external pure returns (uint256) { return 0; }
    function borrowAllowed(address, address, uint256) external pure returns (uint256) { return 0; }
    function redeemAllowed(address, address, uint256) external pure returns (uint256) { return 0; }
    function redeemVerify(address, address, uint256, uint256) external pure {}
}
