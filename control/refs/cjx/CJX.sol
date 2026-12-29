// SPDX-License-Identifier: MIT
pragma solidity =0.8.10;

// The fixture models external authorization only. All interest arithmetic,
// index bookkeeping, reserve handling and repayment run in Compound contracts.
contract CjxPolicy {
    bool public constant isComptroller = true;
    address public immutable lender;
    address public immutable borrower;

    constructor(address a, address b) {
        lender = a;
        borrower = b;
    }

    function mintAllowed(address market, address who, uint amount) external view returns (uint) {
        return msg.sender == market && who == lender && amount == 1250000e6 ? 0 : 1;
    }

    function borrowAllowed(address market, address who, uint amount) external view returns (uint) {
        return msg.sender == market && who == borrower && amount == 1000000e6 ? 0 : 1;
    }

    function repayBorrowAllowed(address market, address payer, address who, uint amount) external view returns (uint) {
        return msg.sender == market && payer == who && who == borrower && amount == type(uint).max ? 0 : 1;
    }
}

contract CjxCash {
    uint8 public constant decimals = 6;
    uint public constant totalSupply = 1550000e6;
    mapping(address => uint) public balanceOf;
    mapping(address => mapping(address => uint)) public allowance;
    event Transfer(address indexed from, address indexed to, uint amount);
    event Approval(address indexed from, address indexed to, uint amount);

    constructor(address a, address b) {
        require(a != b && b != msg.sender && a != msg.sender);
        balanceOf[a] = 1250000e6;
        balanceOf[b] = 100000e6;
        balanceOf[msg.sender] = 200000e6;
        emit Transfer(address(0), a, balanceOf[a]);
        emit Transfer(address(0), b, balanceOf[b]);
        emit Transfer(address(0), msg.sender, balanceOf[msg.sender]);
    }

    function approve(address spender, uint amount) external returns (bool) {
        allowance[msg.sender][spender] = amount;
        emit Approval(msg.sender, spender, amount);
        return true;
    }

    function transfer(address to, uint amount) external returns (bool) {
        return move(msg.sender, to, amount);
    }

    function transferFrom(address from, address to, uint amount) external returns (bool) {
        uint permitted = allowance[from][msg.sender];
        require(permitted >= amount, "ALLOWANCE");
        if (permitted != type(uint).max) allowance[from][msg.sender] = permitted - amount;
        return move(from, to, amount);
    }

    function move(address from, address to, uint amount) private returns (bool) {
        require(balanceOf[from] >= amount, "BUDGET");
        balanceOf[from] -= amount;
        balanceOf[to] += amount;
        emit Transfer(from, to, amount);
        return true;
    }
}
