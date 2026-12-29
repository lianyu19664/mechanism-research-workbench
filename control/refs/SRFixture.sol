// SPDX-License-Identifier: MIT
pragma solidity 0.5.16;
import "./sr/StakingRewards.sol";

// This token has no rewards or timing logic. Separate instances hold principal
// and rewards and all observed token movements emit their actual balance delta.
contract SRAsset {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint256 public totalSupply;
    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);

    constructor(address a, address b, address c, bool principal) public {
        if (principal) {
            balanceOf[a] = 3;
            balanceOf[b] = 5;
            totalSupply = 8;
        } else {
            balanceOf[c] = 129600;
            totalSupply = 129600;
        }
    }
    function approve(address spender, uint256 value) external returns (bool) {
        allowance[msg.sender][spender] = value;
        emit Approval(msg.sender,spender,value);
        return true;
    }
    function transfer(address to, uint256 value) external returns (bool) {
        return move(msg.sender,to,value);
    }
    function transferFrom(address from, address to, uint256 value) external returns (bool) {
        require(allowance[from][msg.sender] >= value);
        allowance[from][msg.sender] -= value;
        return move(from,to,value);
    }
    function move(address from, address to, uint256 value) private returns (bool) {
        require(to != address(0) && balanceOf[from] >= value);
        balanceOf[from] -= value;
        balanceOf[to] += value;
        emit Transfer(from,to,value);
        return true;
    }
}
