"""Seal OCX-WINDOW against the original OCX-BANDS trace and the new budget boundary."""
from common import C, load, metadata, require
from refs.OCX import projection

PARENT = 'OCX-BANDS'
CLAIM = 'OCX-WINDOW'
TICK = 100000000
K = 333333333333333332


def verify_window(meta, dom, raw, evidence, kernel, lease):
    parent = metadata(PARENT)
    base = load(C / 'bindings' / (PARENT + '.json'))
    require(meta['id'] == lease['claim'] == CLAIM and meta['model'] == CLAIM
            and meta['family'] == parent['family'] == 'OCX'
            and meta['root'] == parent['root'] == 'ROOT-OCX'
            and meta['parent'] == PARENT and meta['relation'] == 'REVISION'
            and meta['requires'] == 'REFUTED' and meta['goal'] == 'PROVE'
            and meta['certificate'] == 'Task.prove' and meta.get('formalizes') is None
            and meta.get('lead_digest') is None, 'OCX_WINDOW_LINEAGE')
    require(lease['parent'] and any(r['claim'] == PARENT for r in lease['regressions']),
            'OCX_WINDOW_REPLAY')
    required = {'Task.admit', 'Task.negation', 'Task.joint', 'Task.failureIff'}
    if lease['phase'] != 'ADMIT':
        required.update(('Task.witness', 'Task.parent', 'Task.solvent', 'Task.bands', 'Task.third',
                         'Task.fit', 'Task.sharp', 'Task.maximin', 'Task.prove', 'Task.premium',
                         'Task.edge', 'Task.radius', 'Task.centres'))
    require(required.issubset(kernel['targets']), 'OCX_WINDOW_TARGETS')
    # Only the parent's source and trace interface are inherited. The new decision
    # and post-settlement ledger have their own domain and proof obligations.
    fields = ('name', 'versions', 'anchors', 'entry', 'units', 'roles', 'observations', 'witness')
    require(all(dom[k] == base[k] for k in fields) and meta['source'] == parent['source']
            and dom['controls'][:len(base['controls'])] == base['controls'],
            'OCX_WINDOW_REFERENCE_DOMAIN')
    projection.verify_release(parent, base, raw, evidence)

    # Read the actual two credit limbs. Column 13 tests 0.30 U and cannot
    # decide either of the two higher demands below.
    gross = {out[0]: out[5]*1000000000 + out[6] for out in evidence['expected']}
    ends = (90*TICK, 120*TICK, 180*TICK, 240*TICK)
    a,b,c,d = ends
    require({s+delta for s in ends for delta in (-1,0,1)} <= gross.keys(),
            'OCX_WINDOW_TICK_COVERAGE')
    for p,value in gross.items():
        require((value >= K) == (a <= p <= b or c <= p <= d), 'OCX_WINDOW_GROSS')
        require((value >= K+1) == (a <= p <= b or c <= p < d), 'OCX_WINDOW_ATOM')
    require((gross[a],gross[b],gross[c],gross[d]) == (K+1,K+1,K+1,K),
            'OCX_WINDOW_ASYMMETRY')
    require(gross[100*TICK] == gross[200*TICK] > K > gross[160*TICK]
            and gross[210*TICK] == 380952380952380952, 'OCX_WINDOW_GAP')
    # A full common price interval cannot cross 160. Tightness follows
    # from the two observed ranges and the inclusive highest endpoint.
    require(b-a < 60*TICK == d-c and c+30*TICK == d-30*TICK == 210*TICK,
            'OCX_WINDOW_WIDTH')
    first,last = 17142857143,26666666666
    r = 4761904761
    require({21904761903,21904761904,21904761905,21904761906} <= gross.keys()
            and (first+r,last-r) == (21904761904,21904761905)
            and first+r+1 > last-r-1 and gross[first-1] < 3*10**17 <= gross[first]
            and gross[last+1] < 3*10**17 <= gross[last], 'OCX_WINDOW_CENTRES')

    premium,fees,posted = 30000000000000000,1000000000000000,2000000000000000
    refund,charge = 2000000000000000,5333333333333332
    hurdle = 10*(premium+fees+posted) + charge
    require(0 < premium and 0 <= refund <= posted and
            hurdle == gross[d]+refund < hurdle+1 == gross[c]+refund,
            'OCX_WINDOW_NET_COST')
