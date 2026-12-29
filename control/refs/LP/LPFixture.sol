// SPDX-License-Identifier: GPL-2.0-or-later
pragma solidity =0.7.6;

import './lp/SwapMath.sol';

/// Four independent exact-input steps at the specified target prices.
/// Fee observations are gross input-token amounts before any pool accounting.
contract LPJoint {
    uint128 private constant LIQUIDITY = 1 << 20;
    int256 private constant BUDGET = 16777216;
    uint24 private constant FEE_PIPS = 3000;

    struct Totals {
        uint256 tv;
        uint256 tvh;
        uint256 fee0;
        uint256 fee1;
        bool low;
        bool high;
        bool flat;
    }

    function height(uint256 s) private pure returns (uint256) {
        if (s == 1) return 0;
        if (s == 2) return 9;
        if (s == 3) return 14;
        return 18;
    }

    function leg(Totals memory t, uint256 a, uint256 b) private pure {
        uint160 target = uint160(b << 96);
        (uint160 reached, uint256 amountIn, , uint256 fee) =
            SwapMath.computeSwapStep(uint160(a << 96), target, LIQUIDITY, BUDGET, FEE_PIPS);
        require(reached == target, 'LP_TARGET');
        require(amountIn <= uint256(BUDGET) && fee <= uint256(BUDGET) - amountIn, 'LP_BUDGET');

        if (b == 1) t.low = true;
        if (b == 4) t.high = true;
        if (a > b) {
            t.tv += a - b;
            t.tvh += height(a) - height(b);
            t.fee0 += fee;
        } else if (a < b) {
            t.tv += b - a;
            t.tvh += height(b) - height(a);
            t.fee1 += fee;
        } else {
            require(amountIn == 0 && fee == 0, 'LP_FLAT');
            t.flat = true;
        }
    }

    function trace(uint256 a, uint256 b) external pure returns
        (uint160 reached, uint256 amountIn, uint256 amountOut, uint256 fee) {
        require(a >= 1 && a <= 4 && b >= 1 && b <= 4, "GRID");
        return SwapMath.computeSwapStep(uint160(a << 96), uint160(b << 96), LIQUIDITY, BUDGET, FEE_PIPS);
    }

    function measure(uint256 x, uint256 y)
        external
        pure
        returns (
            uint256 legal,
            uint256 tv,
            uint256 tvh,
            uint256 fee0,
            uint256 fee1,
            uint256 value
        )
    {
        if (x < 1 || x > 4 || y > 15) return (0, 0, 0, 0, 0, 0);
        Totals memory t;
        uint256 j = 1 + y / 4;
        uint256 k = 1 + y % 4;
        leg(t, 2, x);
        leg(t, x, j);
        leg(t, j, k);
        leg(t, k, 2);
        legal = t.low && t.high && !t.flat ? 1 : 0;
        return (legal, t.tv, t.tvh, t.fee0, t.fee1, 4 * t.fee0 + t.fee1);
    }
}
