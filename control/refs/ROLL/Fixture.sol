// SPDX-License-Identifier: MIT
pragma solidity 0.6.12;
pragma experimental ABIEncoderV2;

import "./CvxLockerV2.sol";

// Two fresh, independent mock ledgers. Only the prelude uses seed().
contract RollToken {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint8 public constant decimals = 18;

    function seed(address user, uint256 amount) external {
        require(balanceOf[user] == 0 && amount > 0, "SEED");
        balanceOf[user] = amount;
    }

    function approve(address spender, uint256 amount) external returns (bool) {
        allowance[msg.sender][spender] = amount;
        return true;
    }

    function transfer(address to, uint256 amount) external returns (bool) {
        move(msg.sender, to, amount);
        return true;
    }

    function transferFrom(address from, address to, uint256 amount) external returns (bool) {
        require(allowance[from][msg.sender] >= amount, "AUTH");
        allowance[from][msg.sender] -= amount;
        move(from, to, amount);
        return true;
    }

    function move(address from, address to, uint256 amount) private {
        require(balanceOf[from] >= amount && to != address(0), "FUNDS");
        balanceOf[from] -= amount;
        balanceOf[to] += amount;
    }
}

// All principal transferred to this proxy stays liquid and earns nothing.
contract RollProxy {
    address public locker;
    RollToken public asset;

    constructor(address l, address token) public {
        locker = l;
        asset = RollToken(token);
    }

    function stake() external view {
        require(msg.sender == locker && asset.balanceOf(address(this)) > 0, "STAKE");
    }

    function getBalance() external view returns (uint256) {
        return asset.balanceOf(address(this));
    }

    function withdraw(uint256 amount) external {
        require(msg.sender == locker, "LOCKER");
        require(asset.transfer(locker, amount), "RETURN");
    }
}

// Reads only. Date, amount, and rate conversions happen outside the EVM.
contract RollRead {
    CvxLockerV2 private l;
    RollToken private cvx;
    RollToken private r;
    address private a;
    address private b;
    address private distributor;

    constructor(address locker, address token, address first, address second) public {
        l = CvxLockerV2(locker);
        cvx = RollToken(address(l.stakingToken()));
        r = RollToken(token);
        a = first;
        b = second;
        distributor = msg.sender;
    }

    function readState() external view returns (uint256[28] memory v) {
        bool boosted;
        (boosted,v[0],v[1],v[2],v[3]) = l.rewardData(address(r));
        require(!boosted, "BOOST");
        v[4] = l.userRewardPerTokenPaid(a, address(r));
        v[5] = l.rewards(a, address(r));
        v[6] = cvx.balanceOf(a);
        v[7] = l.lockedBalanceOf(a);
        v[8] = l.balanceOf(a);
        v[9] = l.pendingLockOf(a);
        (,v[10],,) = l.lockedBalances(a);
        if (v[7] != 0) {
            (,,uint32 idx) = l.balances(a);
            (,,v[11]) = l.userLocks(a, idx);
        }
        v[12] = r.balanceOf(a);
        v[13] = r.balanceOf(b);
        v[14] = r.balanceOf(address(l));
        v[15] = r.balanceOf(distributor);
        v[16] = cvx.balanceOf(l.stakingProxy());
        v[17] = cvx.balanceOf(address(l));
        v[18] = l.lockedSupply();
        v[19] = l.boostedSupply();
        v[20] = l.lockedBalanceOf(b);
        v[21] = l.balanceOf(b);
        v[22] = l.userRewardPerTokenPaid(b, address(r));
        v[23] = l.rewards(b, address(r));
        v[24] = l.rewardWeightOf(a);
        v[25] = l.rewardWeightOf(b);
        v[26] = l.claimableRewards(a)[0].amount;
        v[27] = l.claimableRewards(b)[0].amount;
    }
}
