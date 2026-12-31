"""Offline exhaustive and dimensional checks. No imports from the trusted controller."""
from collections import Counter
from fractions import Fraction as F
from itertools import product

def settlements(x, n=1000, m=1000, a=0, d=1, taker=3, v=3500, friday=True):
    # One futures face equals 100/K BTC at the reference strike, before fees.
    strike, unit, scale = 100000, F(1, 1000), 10000
    price = F(strike * v, v - x)
    calls = puts = n * unit / F(1, 100)
    assert calls.denominator == 1
    call = calls * F(1, 100) * max(price - strike, 0) / price
    put = puts * F(1, 100) * max(strike - price, 0) / price
    def exercise(lots, received):
        if not friday or not received:
            return 0
        return min(F(2, scale)*lots/100, F(taker, scale)*lots/100, F(7, 100)*received)
    synthetic = call - put - exercise(calls, call) - exercise(puts, put)
    future = 100 * m * (F(1, strike) - 1/price)
    # The FAQ gives the expiry rate but does not independently specify its base.
    # Keep the fixed and settlement-converted charge assumptions separate.
    future -= F(a, scale) * m * unit + F(d, scale) * 100 * m / price
    return synthetic, future

def empirical(n, m, g, c, t, r, a, d, v, w):
    """All integer book outcomes. The two sides are assessed leg by leg."""
    gaps = []
    for x in range(-w, w+1):
        payoff = 0
        for intrinsic, direction in [(x,1), (-x,-1)]:
            if intrinsic > 0:
                payoff += n * (direction*g*intrinsic - min(c*v, t*v, r*intrinsic))
        future = m * (g*v - g*(v-x)) - m * (a*v + d*(v-x))
        gaps.append(payoff - future)
    return gaps

def predict(n, m, g, c, t, r, a, d, v, w):
    atm = m*(a+d)*v
    loss = n * min(c*v, t*v, r*w)
    drift = abs(n*g - m*(g+d))*w
    return atm+atm-loss-min(loss, drift), drift+max(drift, loss)

if __name__ == '__main__':
    one = (1000, 1000, 10000, 2, 3, 700, 0, 1, 3500, 20)
    u, w = F(1, 1000*10000*3500), 20
    signs = {-1:0, 0:0, 1:0}
    for params in [one, (*one[:6],1,0,*one[8:]), (*one[:6],0,0,*one[8:]),
                   (1000,999,*one[2:]), (1000,1001,*one[2:])]:
        n,m,g,c,t,r,a,d,v,w = params
        grid = empirical(*params)
        for x,y in zip(range(-w, w+1),grid):
            options, delivery = settlements(x,n,m,a,d,t,v)
            assert u*y == options-delivery
            if params == one:
                signs[(y>0)-(y<0)] += 1
        b, e = predict(*params)
        assert b == max(grid)+min(grid) and e == max(grid)-min(grid)
        print(f'n={n} m={m} a={a} d={d} bestBTC={b*u/2} radiusBTC={e*u/2}')
    print('same-price, 1bp converted basis: signs',signs)
    for x in (-20,-10,-5,-4,0,4,5,10,20):
        options, delivery = settlements(x)
        print(f'x={x:3} net spread BTC={options-delivery} sat={float((options-delivery)*10**8):.3f}')
    # Non-Friday options are exercise-fee exempt. A constant futures charge then
    # admits an exact fixed correction in the matched book.
    for d in [0,1]:
        gaps = [a-b for x in range(-20,21)
                for a,b in [settlements(x,a=1-d,d=d,friday=False)]]
        print(f'non-Friday control d={d}: radiusBTC={(max(gaps)-min(gaps))/2}')
        assert (max(gaps)==min(gaps)) == (d==0)
    cuts, stats = Counter(), Counter()
    arrays = ([1,2,4],[1,2,4],[5,11],[1,3],[1,2,4],[1,2,4],[0,1],[0,1,2])
    for base in product(*arrays):
        for v in (2,5,9):
            for w in range(1,v):
                params = (*base,v,w)
                n,m,g,c,t,r,a,d,v,w = params
                seq = empirical(*params)
                best, radius = predict(*params)
                assert best == max(seq)+min(seq)
                assert radius == max(seq)-min(seq) > 0
                cuts[(r*w>min(c,t)*v)-(r*w<min(c,t)*v)] += 1
                # Independent competitors include negative, zero and one-tick perturbations.
                tests = set([best-1,best,best+1,0,1,-1,2*seq[0],2*seq[w],2*seq[-1]])
                for bias in tests:
                    errors = [abs(y+y-bias) for y in seq]
                    assert max(errors) == max(errors[0],errors[w],errors[-1]) == radius+abs(best-bias)
                    stats['competitors'] += 1
                    stats['price_offset_pairs'] += len(errors)
                stats['books'] += 1
                stats['miss_atm_if_only_wings'] += (max(seq[0],seq[-1])<max(seq))
    print('exercise cut below/equal/above',dict(sorted(cuts.items())))
    print(dict(stats))
