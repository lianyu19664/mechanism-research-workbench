// SPDX-License-Identifier: GPL-3.0-only
pragma solidity 0.7.6;
import {RocketTokenRETH} from "./rp/contract/token/RocketTokenRETH.sol";
import {RocketDepositPool} from "./rp/contract/deposit/RocketDepositPool.sol";
import {RocketMinipoolQueue} from "./rp/contract/minipool/RocketMinipoolQueue.sol";

// Synthetic registry, settings, report and FIFO. No collateral or burn formulas here.
contract RPStore {
    mapping(bytes32 => address) public getAddress;
    mapping(bytes32 => uint256) public getUint;
    mapping(bytes32 => address[]) private lines;
    mapping(bytes32 => uint256) private head;
    uint256 private report;
    function register(string calldata name, address target) external {
        bytes32 key = keccak256(abi.encodePacked("contract.address", name));
        require(getAddress[key] == address(0) && target != address(0));
        getAddress[key] = target;
    }
    function addUint(bytes32 key, uint256 amount) external {
        getUint[key] += amount;
    }
    function subUint(bytes32 key, uint256 amount) external {
        require(getUint[key] >= amount);
        getUint[key] -= amount;
    }
    function getLength(bytes32 key) external view returns (uint256) {
        return lines[key].length - head[key];
    }
    function enqueueItem(bytes32 key, address next) external {
        lines[key].push(next);
    }
    function dequeueItem(bytes32 key) external returns (address) {
        require(head[key] < lines[key].length);
        return lines[key][head[key]++];
    }
    function publish() external {
        address token = getAddress[keccak256("contract.addressrocketTokenRETH")];
        require(RocketTokenRETH(payable(token)).totalSupply() == 100 ether);
        report = 100 ether;
    }
    function cash(address who) external view returns (uint256) { return who.balance; }
    function getTotalETHBalance() external view returns (uint256) { return report; }
    function getTotalRETHSupply() external view returns (uint256) { return report; }
    function getTargetRethCollateralRate() external pure returns (uint256) { return 0.1 ether; }
    function getVariableDepositAmount() external pure returns (uint256) { return 31 ether; }
    function getHalfDepositUserAmount() external pure returns (uint256) { return 16 ether; }
    function getFullDepositUserAmount() external pure returns (uint256) { return 16 ether; }
    function getDepositEnabled() external pure returns (bool) { return true; }
    function getMinimumDeposit() external pure returns (uint256) { return 0.01 ether; }
    function getMaximumDepositPoolSize() external pure returns (uint256) { return 160 ether; }
    function getDepositFee() external pure returns (uint256) { return 0; }
    function getAssignDepositsEnabled() external pure returns (bool) { return true; }
    function getMaximumDepositAssignments() external pure returns (uint256) { return 90; }
    function getMaximumDepositSocialisedAssignments() external pure returns (uint256) { return 2; }
}

// One registered depositor. ETH in the vault equals the sole credit.
contract RPVault {
    address private pool;
    function bind(address who) external {
        require(pool == address(0) && who != address(0));
        pool = who;
    }
    function balanceOf(string calldata name) external view returns (uint256) {
        require(keccak256(bytes(name)) == keccak256("rocketDepositPool"));
        return address(this).balance;
    }
    function depositEther() external payable { require(msg.sender == pool); }
    function withdrawEther(uint256 amount) external {
        require(msg.sender == pool && amount <= address(this).balance);
        RocketDepositPool(pool).receiveVaultWithdrawalETH{value: amount}();
    }
}

// A synthetic validator escrows its initial ETH. A completed example returns
// exactly the 24 ETH user tranche and retains its 8 ETH node capital.
contract RPMini {
    bool private assigned;
    bool private settled;
    constructor() payable { require(msg.value == 1 ether); }
    function getNodeTopUpValue() external pure returns (uint256) { return 7 ether; }
    function deposit() external payable {
        require(!assigned && msg.value == 31 ether);
        assigned = true;
    }
    function settle(address payable token) external {
        require(assigned && !settled && address(this).balance == 32 ether);
        settled = true;
        (bool sent,) = token.call{value: 24 ether}("");
        require(sent);
    }
}

contract RPNode {
    RPMini[] private minis;
    RocketDepositPool private pool;
    RocketMinipoolQueue private queue;
    constructor(address p, address q) {
        pool = RocketDepositPool(p);
        queue = RocketMinipoolQueue(q);
    }
    function join() external payable {
        require(msg.value == 8 ether);
        RPMini mini = new RPMini{value: 1 ether}();
        minis.push(mini);
        pool.nodeDeposit{value: 7 ether}(7 ether);
        queue.enqueueMinipool(address(mini));
        require(pool.maybeAssignDeposits());
    }
    function settleThree(address payable token) external {
        require(minis.length == 4);
        for (uint256 j = 0; j < 3; j++) minis[j].settle(token);
    }
}
