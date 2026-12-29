// SPDX-License-Identifier: MIT
pragma solidity 0.6.12;

import "./VEST/upstream/contracts/staking/Vester.sol";

contract VestAsset {
    mapping (address => uint256) public balanceOf;
    mapping (address => mapping (address => uint256)) public allowance;
    uint8 public constant decimals = 18;

    constructor(uint256 quantity) public {
        balanceOf[msg.sender] = quantity;
    }

    function approve(address spender, uint256 quantity) external returns (bool) {
        allowance[msg.sender][spender] = quantity;
        return true;
    }

    function transfer(address receiver, uint256 quantity) external returns (bool) {
        move(msg.sender, receiver, quantity);
        return true;
    }

    function transferFrom(address sender, address receiver, uint256 quantity) external returns (bool) {
        require(allowance[sender][msg.sender] >= quantity, "ALLOWANCE");
        allowance[sender][msg.sender] -= quantity;
        move(sender, receiver, quantity);
        return true;
    }

    function move(address sender, address receiver, uint256 quantity) private {
        require(balanceOf[sender] >= quantity, "BALANCE");
        balanceOf[sender] -= quantity;
        balanceOf[receiver] += quantity;
    }

    function burn(address owner, uint256 quantity) external {
        require(msg.sender == owner && balanceOf[owner] >= quantity, "BURN");
        balanceOf[owner] -= quantity;
    }
}

contract VestFixture {
    VestAsset public escrow;
    VestAsset public pair;
    VestAsset public reward;
    Vester public v;
    uint256 public startTime;
    bool public acted;
    bool public done;

    constructor() public {
        escrow = new VestAsset(100e18);
        pair = new VestAsset(1000e18);
        reward = new VestAsset(100e18);
        v = new Vester("Vested", "V", 365 days, address(escrow), address(pair), address(reward), address(this));
        reward.transfer(address(v), 100e18);
        escrow.approve(address(v), 600e18);
        pair.approve(address(v), 6000e18);
    }

    function cumulativeRewards(address) external pure returns (uint256) { return 100e18; }
    function averageStakedAmounts(address) external pure returns (uint256) { return 1000e18; }

    function start() external {
        require(startTime == 0 && block.timestamp > 0, "START");
        startTime = block.timestamp;
        v.deposit(100e18);
    }

    // 0 withdraw and restart, 1 claim then refill, 2 claim, 3 final withdrawal.
    function checkpoint(uint256 size, uint256 kind) external {
        require(startTime > 0 && !done && kind <= 3, "PHASE");
        require(block.timestamp >= startTime + 365 days / 4 && block.timestamp <= startTime + 365 days, "CLOCK");
        require(size > 0 && size <= 36e18, "SIZE");
        acted = true;
        if (kind == 0) {
            v.withdraw();
            v.deposit(size);
        } else if (kind == 1) {
            v.claim();
            uint256 balance = v.balances(address(this));
            require(balance < size, "TOPUP");
            v.deposit(size - balance);
        } else if (kind == 2) {
            v.claim();
        } else {
            v.withdraw();
        }
    }

    function readState() external view returns (uint256[22] memory a) {
        address owner = address(this);
        a[0] = reward.balanceOf(owner);
        a[1] = v.getVestedAmount(owner);
        a[2] = v.balances(owner);
        a[3] = v.cumulativeClaimAmounts(owner);
        a[4] = v.claimedAmounts(owner);
        a[5] = v.pairAmounts(owner);
        a[6] = pair.balanceOf(owner);
        a[7] = escrow.balanceOf(owner);
        a[8] = v.lastVestingTimes(owner);
        a[9] = pair.balanceOf(address(v));
        a[10] = v.pairSupply();
        a[11] = escrow.balanceOf(address(v));
        a[12] = v.totalSupply();
        a[13] = reward.balanceOf(address(v));
        a[14] = v.vestingDuration();
        a[15] = startTime;
        a[16] = block.timestamp;
        a[17] = acted ? 1 : 0;
        a[18] = done ? 1 : 0;
        a[19] = v.getMaxVestableAmount(owner);
        a[20] = v.getCombinedAverageStakedAmount(owner);
        a[21] = v.getPairAmount(owner, a[2]);
    }

}
