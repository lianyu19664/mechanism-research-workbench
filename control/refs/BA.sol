// SPDX-License-Identifier: MIT
pragma solidity =0.7.6;

// Finite, fee-free specialization of the documented CoW direction filter.
// Amounts and scores are in thirds of Y. No tokens move in this fixture.
contract FairAuction {
    uint256 private constant SCALE = 3;
    uint256 private constant XY = 1;
    uint256 private constant ZY = 2;
    uint256 private constant WINNER_LIMIT = 2;

    struct Bid {
        uint256 pairs;
        uint256 xy;
        uint256 zy;
    }

    // Each fill sells its entire signed amount, so the scaled buy limit
    // is the original minimum. The Y conversion into score is one for one.
    function sellScore(uint256 bought, uint256 limitBuy) private pure returns (uint256) {
        require(bought >= limitBuy, "LIMIT");
        return bought - limitBuy;
    }

    function total(Bid memory bid) private pure returns (uint256) {
        return bid.xy + bid.zy;
    }

    // BA05, arbitrator.rs line 106. Both baselines exist in this book.
    function clears(uint256 score, uint256 baseline) private pure returns (bool) {
        return score >= baseline;
    }

    // The two single-direction bids precede the bundle in this array.
    // A surviving bundle strictly outscores either singleton, so its
    // selection is independent of the relative order of tied singletons.
    function selected(Bid[3] memory book) private pure returns (bool) {
        uint256 covered = 0;
        for (uint256 slot = 0; slot < WINNER_LIMIT; slot++) {
            uint256 best = book.length;
            for (uint256 i = 0; i < book.length; i++) {
                if ((book[i].pairs & covered) != 0) continue;
                if (best == book.length || total(book[i]) > total(book[best])) best = i;
            }
            if (best == book.length) break;
            if (best == 2) return true;
            covered |= book[best].pairs;
        }
        return false;
    }

    // Static uint256[13] ABI, no offset or length words.
    function measure(uint256 T, uint256 ref) external pure returns (uint256[13] memory row) {
        if (T < 291 || T > 320 || ref < 96 || ref > 105) return row;

        uint256 pool = SCALE * T;
        uint256 a = pool / (1 + 2);
        uint256 b = pool - a;
        uint256 oldA = SCALE * ref;
        // A sells 1 X, B sells 2 X. The price and both limits must hold.
        if (2 * a != b || a < 95 * SCALE || b < 196 * SCALE) return row;

        Bid[3] memory book;
        book[0] = Bid(XY, sellScore(oldA, 95 * SCALE), 0);
        book[1] = Bid(ZY, 0, sellScore(52 * SCALE, 50 * SCALE));
        book[2] = Bid(
            XY | ZY,
            sellScore(a, 95 * SCALE) + sellScore(b, 196 * SCALE),
            sellScore(52 * SCALE, 50 * SCALE)
        );

        bool fair = clears(book[2].xy, book[0].xy) && clears(book[2].zy, book[1].zy);
        bool won = fair && selected(book);
        row[0] = 1;
        row[1] = a;
        row[2] = b;
        row[3] = oldA;
        row[4] = book[2].xy;
        row[5] = book[0].xy;
        row[6] = total(book[2]);
        row[7] = total(book[0]) + total(book[1]);
        row[8] = fair ? 1 : 0;
        row[9] = book[2].xy == book[0].xy ? 1 : 0;
        row[10] = won ? 1 : 0;
        row[11] = a < oldA ? 1 : 0;
        row[12] = won && a < oldA ? oldA - a : 0;
    }
}
