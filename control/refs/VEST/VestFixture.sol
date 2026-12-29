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
        escrow.approve(address(v), 200e18);
        pair.approve(address(v), 2000e18);
    }

    function cumulativeRewards(address) external pure returns (uint256) { return 100e18; }
    function averageStakedAmounts(address) external pure returns (uint256) { return 1000e18; }

    function start() external {
        require(startTime == 0 && block.timestamp > 0, "START");
        startTime = block.timestamp;
        v.deposit(100e18);
    }

    function checkpoint(uint256 t, uint256 z) external {
        require(startTime > 0 && !acted && !done, "PHASE");
        require(t >= 1 && t <= 50 && z <= 100, "DOMAIN");
        require(block.timestamp == startTime + 315360 * t, "CLOCK");
        acted = true;
        if (z == 0) {
            v.claim();
        } else {
            v.withdraw();
            if (z < 100) v.deposit((100 - z) * 1e18);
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

    function finish() external {
        require(startTime > 0 && !done && block.timestamp == startTime + 365 days, "END");
        done = true;
        if (v.getTotalVested(address(this)) > 0) v.withdraw();
    }
}
