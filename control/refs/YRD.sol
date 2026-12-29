// SPDX-License-Identifier: MIT
pragma solidity =0.7.6;

import "@openzeppelin/contracts/proxy/Clones.sol";
import "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import "@openzeppelin/contracts/math/SafeMath.sol";

interface YearnInit {
    function initialize(address, string calldata, string calldata, address, uint256) external;
}

contract YrdFactory {
    function create(address implementation, address token) external returns (address vault) {
        vault = Clones.clone(implementation);
        YearnInit(vault).initialize(token, "Sample vault", "YRD", msg.sender, 0);
    }
}

contract YrdAsset is ERC20 {
    constructor(address owner) ERC20("Sample asset", "CASH") {
        _setupDecimals(6);
        _mint(owner, 2200 * 10**6);
    }
}

// A single-allocation strategy fixture exposing the interfaces exercised by VaultV3.
contract YrdLeg is ERC20 {
    using SafeMath for uint256;
    IERC20 public immutable asset;
    address public immutable vault;
    address private immutable manager;
    constructor(address token, address parent) ERC20("Strategy", "LEG") {
        _setupDecimals(6);
        asset = IERC20(token);
        vault = parent;
        manager = msg.sender;
    }
    function maxDeposit(address receiver) external view returns (uint256) {
        return receiver == vault && totalSupply() == 0 ? 1000 * 10**6 : 0;
    }
    function deposit(uint256 n, address receiver) external returns (uint256) {
        require(msg.sender == vault && receiver == vault && totalSupply() == 0);
        require(n == 1000 * 10**6 && asset.transferFrom(msg.sender, address(this), n));
        _mint(receiver, n);
        return n;
    }
    function applyLoss(address sink) external {
        require(msg.sender == manager && asset.balanceOf(address(this)) == 1000 * 10**6);
        require(asset.transfer(sink, 100 * 10**6));
    }
    function maxRedeem(address owner) external view returns (uint256) {
        return balanceOf(owner);
    }
    function convertToAssets(uint256 shares) public view returns (uint256) {
        if (totalSupply() == 0) return shares;
        return shares.mul(asset.balanceOf(address(this))).div(totalSupply());
    }
    function previewWithdraw(uint256 n) external view returns (uint256) {
        uint256 assets = asset.balanceOf(address(this));
        if (totalSupply() == 0) return n;
        return n.mul(totalSupply()).add(assets.sub(1)).div(assets);
    }
    function redeem(uint256 shares, address receiver, address owner) external returns (uint256) {
        require(msg.sender == vault && owner == vault && receiver == vault);
        uint256 n = convertToAssets(shares);
        _burn(owner, shares);
        require(asset.transfer(receiver, n));
        return n;
    }
}
