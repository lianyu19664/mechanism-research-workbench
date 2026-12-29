// SPDX-License-Identifier: MIT
pragma solidity 0.6.12;

// External environment only. Gauge, voting escrow and minter remain unmodified Vyper.
contract VeAsset {
    address internal owner;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint256 public totalSupply;
    uint8 public constant decimals = 18;
    string public constant symbol = "LP";

    constructor() public { owner = msg.sender; }

    function seed(address user, uint256 amount) external {
        require(msg.sender == owner && balanceOf[user] == 0, "SEED");
        balanceOf[user] = amount;
        totalSupply += amount;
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

contract VeReward is VeAsset {
    uint256 public constant rate = 55e12;
    address public minter;

    function setMinter(address m) external {
        require(msg.sender == owner && minter == address(0) && m != address(0), "MINTER");
        minter = m;
    }

    function future_epoch_time_write() external pure returns (uint256) { return 2000000000; }

    function mint(address user, uint256 amount) external returns (bool) {
        require(msg.sender == minter, "ISSUER");
        balanceOf[user] += amount;
        totalSupply += amount;
        return true;
    }
}

contract VeController {
    address private owner;
    address public voting_escrow;
    address public gauge;

    constructor(address escrow) public {
        owner = msg.sender;
        voting_escrow = escrow;
    }

    function add(address g) external {
        require(msg.sender == owner && gauge == address(0) && g != address(0), "ADD");
        gauge = g;
    }

    function gauge_types(address g) external view returns (int128) {
        require(g == gauge, "GAUGE");
        return 0;
    }

    function checkpoint_gauge(address g) external view {
        require(g == gauge && msg.sender == gauge, "GAUGE");
    }

    function gauge_relative_weight(address g, uint256 when) external view returns (uint256) {
        require(g == gauge && when % 604800 == 0, "WEIGHT");
        return 1e18;
    }
}

interface GaugeView {
    function balanceOf(address user) external view returns (uint256);
    function working_balances(address user) external view returns (uint256);
    function working_supply() external view returns (uint256);
    function integrate_fraction(address user) external view returns (uint256);
    function integrate_checkpoint_of(address user) external view returns (uint256);
    function integrate_inv_supply_of(address user) external view returns (uint256);
    function period() external view returns (int128);
}
interface MintView {
    function minted(address user, address gauge) external view returns (uint256);
}
interface VoteView {
    function balanceOf(address user) external view returns (uint256);
    function totalSupply() external view returns (uint256);
}

contract VeRead {
    GaugeView private g;
    MintView private m;
    VoteView private v;
    VeReward private r;
    VeAsset private lp;
    address private a;
    address private b;

    constructor(address gauge, address minter, address escrow, address reward,
                address token, address first, address other) public {
        g = GaugeView(gauge);
        m = MintView(minter);
        v = VoteView(escrow);
        r = VeReward(reward);
        lp = VeAsset(token);
        a = first;
        b = other;
    }

    function readState() external view returns (uint256[21] memory w) {
        w[0] = v.balanceOf(a);
        w[1] = v.totalSupply();
        w[2] = g.working_balances(a);
        w[3] = g.working_balances(b);
        w[4] = g.working_supply();
        w[5] = g.integrate_checkpoint_of(a);
        w[6] = g.integrate_fraction(a);
        w[7] = g.integrate_fraction(b);
        w[8] = m.minted(a, address(g));
        w[9] = m.minted(b, address(g));
        w[10] = r.balanceOf(a);
        w[11] = r.balanceOf(b);
        w[12] = r.balanceOf(address(v));
        w[13] = r.totalSupply();
        w[14] = g.balanceOf(a);
        w[15] = g.balanceOf(b);
        w[16] = lp.balanceOf(address(g));
        w[17] = g.integrate_inv_supply_of(a);
        w[18] = g.integrate_inv_supply_of(b);
        w[19] = uint256(g.period());
        w[20] = g.integrate_checkpoint_of(b);
    }
}
