"""Independent fractional V3 projection and raw EVM trace checks, remote job only."""
from fractions import Fraction
from math import ceil, floor
from random import Random
import re
from common import C, h, load, require

REF = C / 'refs' / 'LFO'
REV = 'e3589b192d0be27e100cd0daaf6c97204fdb1899'
Q, H = 1 << 96, 1 << 128
L = 512 * 511 * 255
N = 16 * L
MUTANTS = ('DROP_SELF DROP_BACKGROUND COUNT_GROSS OUTPUT_MARK OLD_RATE '
           'FLOOR_FEE FREE_SIDE SKIP_GROWTH ONE_FLOOR FREE_CALLS WRONG_LIMIT')
FIELDS = ('rejected sideFirst retained mainPaid0 mainOut1 sidePaid0 sideOut1 ownFee0 '
          'principalDelta0Plus1 principalRemoved1 netDebit0 netGain1Plus4002 exitCalls').split()
WHO = '0x0000000000000000000000000000000000001003'
SINK = '0x0000000000000000000000000000000000000fee'
ZERO = '0x' + '0'*40


def _edges():
    ratio = H
    for c in [0xffe5caca7e10e4e61c3624eaa0941cd0, 0xffcb9843d60f6159c9db58835c926644,
              0xff973b41fa98c081472e6896dfb254c0, 0xff2ea16466c96a3843ec78b326b52861]:
        ratio = ratio*c >> 128
    return tuple(ceil(Fraction(z, 1 << 32)) for z in (ratio, (H*H-1)//ratio))


def _decode(w):
    u,k = w
    require(type(u) is int and 0 <= u < 100000 and type(k) is int and 0 <= k < 36,'LFO_CODE')
    if u <= 16:
        r = u*L
    else:
        unit = (u-15)//2
        r = N-unit if u%2 else unit
    mode,menu = divmod(k,9)
    return r, menu//3, menu%3, mode%2, int(mode>=2)


def _spot(i):
    return (512-i) << 87


def _principal(liquidity, price, mint=False):
    lo,hi = _edges()
    require(lo < price < hi, 'LFO_SINGLE_SEGMENT')
    rnd = ceil if mint else floor
    return (rnd(Fraction(liquidity*Q*(hi-price),hi*price)),rnd(Fraction(liquidity*(price-lo),Q)))


def _quote(liquidity, start, stop, rate, mut=''):
    low,high = sorted([start,stop])
    x = Fraction(liquidity*Q*(high-low),low*high)
    y = Fraction(liquidity*(high-low),Q)
    debit,out = (ceil(x),floor(y)) if start >= stop else (ceil(y),floor(x))
    fee = (floor if mut=='FLOOR_FEE' else ceil)(Fraction(debit*rate,1000000-rate))
    if not mut:
        require(debit+fee <= 5000000,'LFO_LIMIT')
    return debit+fee,out,fee,fee*H//liquidity


def _exit(w,mut=''):
    r,i,j,first,rejected = _decode(w)
    if mut=='WRONG_LIMIT':
        i = min(i,1)
    p,q = _spot(i),_spot(j)
    active = L+r
    if mut=='DROP_SELF':
        active = L
    if mut=='DROP_BACKGROUND':
        active = r or L
    a = _quote(active,Q,p,500 if mut=='OLD_RATE' else 3000,mut)
    b = _quote(L,Q,q,0 if mut=='FREE_SIDE' else 500,mut)
    earned = a[3]*r//H
    if mut=='COUNT_GROSS':
        earned = a[2]
    if mut=='SKIP_GROWTH':
        earned = 0
    if mut=='ONE_FLOOR':
        earned = a[2]*r//active
    x0,x1 = _principal(N-r,Q)
    y0,y1 = _principal(r,Q if mut=='OUTPUT_MARK' else p)
    return r,i,j,first,rejected,a,b,earned,(x0,x1),(y0,y1)


def predict(w,mut=''):
    require(not mut or mut in MUTANTS.split(),'LFO_MUTANT')
    r,i,j,first,rejected,m,s,earned,x,y = _exit(w,mut)
    u,v = _principal(N,Q)
    calls = 2*int(r<N)+2*int(r>0)+int(i>0)+int(j>0)
    cost = 0 if mut=='FREE_CALLS' else 1000*(calls-2)
    delta0 = x[0]+y[0]-u
    lost1 = v-x[1]-y[1]
    return [rejected,first,r,*m[:2],*s[:2],earned,delta0+1,lost1,
            m[0]+s[0]-delta0-earned,4002+m[1]+s[1]-lost1-cost,calls]


def _bucket(w):
    u,k = w
    if k >= 18:
        return 2
    if k >= 9:
        return 3
    if u > 16:
        return 1
    return 0


def generated(seed,dom):
    rng = Random(int(seed,16))
    rows = list(map(tuple,dom['witness']))
    # Admission 52624458196 and solve 52625022987 both detect ONE_FLOOR.
    # Replay both before randomized rows so its first witness is stable.
    rows.extend([(1,3),(1,4)])
    keys = [0,1,8,16,17,18,19,20,31,32]
    groups = [[(u,k) for u in (0,1,8,16) for k in range(9)],
              [(u,k) for u in (17,18,19,20) for k in range(9)],
              [(u,18+k) for u in (0,1,8,16) for k in range(9)],
              [(u,9+k) for u in (0,1,8,16) for k in range(9)]]
    for bucket,g in enumerate(groups):
        for _ in range(4):
            u = rng.choice(keys) if bucket>=2 else (rng.randrange(1,16) if bucket==0 else rng.randrange(21,99999))
            g.append((u,rng.randrange(9)+(0,0,18,9)[bucket]))
        rng.shuffle(g)
        rows.extend(g)
    rows = list(dict.fromkeys(rows))
    return rows,[sum(_bucket(w)==b for w in rows) for b in range(4)]


def coverage(rows,outs):
    records = {tuple(w):v for w,v in zip(rows,outs,strict=True)}
    require(len(records)==len(rows),'LFO_DUPLICATES')
    for u in (0,1,8,16):
        for k in range(9):
            require(records[u,k][2:]==records[u,k+9][2:]==records[u,k+18][2:],'LFO_ORDER_REVERT')
    require(records[1,3][7]==392 and records[16,6][3:5]==[4461128,4430370]
            and records[16,6][10:]==records[0,6][10:]==[262420,263612,3], 'LFO_SELF')
    require(records[0,4][10:]==[261579,262612,4] and records[0,2][10:]==[261763,263612,3],
            'LFO_FRONTIER')
    require(records[17,4][2]==N-1 and records[18,4][2]==1, 'LFO_LIQUIDITY')
    for (u,k),out in records.items():
        baseline = records[0,k%9]
        require(out[10]>=baseline[10] and out[11]+(out[12]-baseline[12])*1000<=baseline[11],
                'LFO_DOMINANCE')
    return [sum(_bucket(w)==b for w in rows) for b in range(4)]


def check_source(item,raw):
    path=item['locator']
    require(re.fullmatch(r'[A-Za-z0-9_/]+\.sol',path) and item['url']==
            f'https://raw.githubusercontent.com/Uniswap/v3-core/{REV}/contracts/'+path,'LFO_ORIGIN')
    content=(REF/'v3'/path).read_bytes()
    require(len(content)==item['bytes'] and item['raw_sha256']==h(content)==
            raw['files']['LFO/v3/'+path],'LFO_PIN')


def _word(x):
    if isinstance(x,str):
        x=int(x,16)
    return format(int(x)%(1<<256),'064x')


def _data(*xs):
    return '0x'+''.join(map(_word,xs))


def _event(ctx,contract,name,topics,*body):
    return [ctx['roles'][contract],[ctx['events'][name]]+[_data(t) for t in topics],_data(*body)]


def _send(ctx,token,source,dest,n):
    return _event(ctx,token,'Transfer',[source,dest],n)


def _op(ctx,op,who,t,method,args,returns,events,ok=True):
    require(op['who']==WHO and op['to']==ctx['roles'][who] and op['t']==t and op['ok'] is ok
            and op['data']==ctx['selectors'][method]+_data(*args)[2:] and int(op['gas'])>0,
            'LFO_CALL_'+method)
    want=_data(*returns) if ok else '0x08c379a0'+_data(32,2)[2:]+'4c53'+'0'*60
    require(op['ret']==want and op['logs']==events,'LFO_RECEIPT_'+method)


def _charge(ctx):
    return _send(ctx,'b',ctx['roles']['holder'],SINK,1000)


def _deposit(ctx,op,who,where,l):
    r=ctx['roles']
    x,y=_principal(l,Q,True)
    logs=[_charge(ctx)] if who=='holder' else []
    logs.extend([_send(ctx,'a',r[who],r[where],x),_send(ctx,'b',r[who],r[where],y),
                 _event(ctx,where,'Mint',[r[who],-120,120],r[who],l,x,y)])
    _op(ctx,op,who,1,'deposit',[where=='side',l],[x,y],logs)


def _pull(ctx,op,t,n,x,y,e0=0,e1=0):
    r=ctx['roles']
    a=r['holder']
    logs=[_charge(ctx),_event(ctx,'main','Burn',[a,-120,120],n,x,y),_charge(ctx)]
    if x+e0:
        logs.append(_send(ctx,'a',r['main'],a,x+e0))
    if y+e1:
        logs.append(_send(ctx,'b',r['main'],a,y+e1))
    logs.append(_event(ctx,'main','Collect',[a,-120,120],a,x+e0,y+e1))
    _op(ctx,op,'holder',t,'pull',[n],[x,y,x+e0,y+e1],logs)


def _trade(ctx,op,who,t,where,down,level,liquidity,quote):
    r=ctx['roles']
    a,b=quote[:2]
    p=_spot(level)
    tick=(0,-40,-79)[level]
    logs=[_charge(ctx)] if who=='holder' else []
    logs.extend([_send(ctx,'b' if down else 'a',r[where],r[who],b),
                 _send(ctx,'a' if down else 'b',r[who],r[where],a),
                 _event(ctx,where,'Swap',[r[who],r[who]],a if down else -b,-b if down else a,p,liquidity,tick)])
    _op(ctx,op,who,t,'trade',[where=='side',down,p],[a,b],logs)


def _snapshot(ctx,op,t,base):
    _op(ctx,op,'holder',t,'snapshot',[],base,[])


def _start():
    x,y=_principal(L,Q,True)
    u,v=_principal(N,Q,True)
    down=_quote(L+N,Q,_spot(1),3000)
    up=_quote(L+N,_spot(1),Q,3000)
    old0,old1=down[3]*N//H,up[3]*N//H
    start=[100000000-u+old0,100000000-v+old1-3000,3000,Q,Q,L+N,L,down[3],up[3],0,0,
           N,down[3],up[3],0,0,x+u+down[0]-up[1]-old0,y+v+up[0]-down[1]-old1,x,y]
    return start,down,up,old0,old1


def _end(start,r,i,j,m,s,e,x,y):
    a,b=x[0]+y[0]+e,x[1]+y[1]
    cost=1000*(2+2*int(0<r<N)+int(i>0)+int(j>0))
    return [start[0]+a-m[0]-s[0],start[1]+b+m[1]+s[1]-cost,start[2]+cost,
            _spot(i),_spot(j),L,L,start[7]+m[3],start[8],s[3],0,0,
            start[7]+(m[3] if r else 0),start[8],0,0,
            start[16]+m[0]-a,start[17]-m[1]-b,start[18]+s[0],start[19]-s[1]]


def _deployment(ctx,op,alias,program,raw,args=(),events=()):
    code=op['data'][2:]
    if args:
        suffix=_data(*args)[2:]
        require(code.endswith(suffix),'LFO_CONSTRUCTOR')
        code=code[:-len(suffix)]
    require(op['to']=='CREATE' and op['who']==WHO and op['t']==0 and op['ok']
            and len(op['ret'])>100 and h(code.encode())==raw['programs'][program]
            and h(op['ret'][2:].encode())==raw['programs']['lfoRuntime'+alias],
            'LFO_DEPLOYMENT')
    if events is not None:
        require(op['logs']==list(events),'LFO_DEPLOY_EVENTS')


def check_setup(raw,dom):
    require(raw['compiler'].startswith('0.7.6+commit.7338295f.') and raw['fork']=='shanghai'
            and dom['observations']==FIELDS and dom['entry']=='UniswapV3Pool','LFO_SCOPE')
    catalog={s['id']:s for s in load(C/'sources.json')}
    require(dom['anchors']==[f'LFO{i:02}' for i in range(1,34)],'LFO_ANCHORS')
    expected={}
    for key in dom['anchors']:
        src=catalog[key]
        check_source(src,raw)
        expected['LFO/v3/'+src['locator']]=src['raw_sha256']
    for p in ('Fixture.sol','lfo-run.cjs','lead.json','v3/LICENSE'):
        expected['LFO/'+p]=h((REF/p).read_bytes())
    require(len(expected)==37 and expected==raw['files'] and raw['source']==expected['LFO/Fixture.sol'],
            'LFO_SOURCE_SET')
    edition=load(C/'editions/LFO-EXIT.json')
    lead=load(REF/'lead.json')
    require(edition['lead_digest']==h(lead) and edition['formalizes']==lead['id']=='LFO'
            and edition['root']=='ROOT-LFO','LFO_LEAD')
    lock=load(C/'refs/package-lock.json')['packages']['node_modules/solc']
    require(lock['version']=='0.7.6' and lock['integrity']==
            'sha512-WsR/W7CXwh2VnmZapB4JrsDeLlshoKBz5Pz/zYNulB6LBsOEHI2Zj/GeKLMFcvv57OHiXHvxq5ZOQB+EdqxlxQ==',
            'LFO_LOCK')
    ops=raw['setup']
    require(len(ops)==19,'LFO_INIT_COUNT')
    ctx=ops[0]['lfo']
    r=ctx['roles']
    require(set(r)=={'factory','a','b','main','side','maker','holder'} and
            all(re.fullmatch('0x[0-9a-f]{40}',v) for v in r.values())
            and len(set(r.values())|{WHO,ZERO,SINK})==10 and r['a']<r['b'],'LFO_ACCOUNTS')
    require(set(ctx['selectors'])=={'createPool','initialize','deposit','pull','trade','snapshot'}
            and len(set(ctx['selectors'].values()))==6 and
            all(re.fullmatch('0x[0-9a-f]{8}',v) for v in ctx['selectors'].values()),'LFO_ABI')
    require(len(set(ctx['events'].values()))==7 and
            ctx['events']['Transfer']=='0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef',
            'LFO_EVENTS')
    _deployment(ctx,ops[0],'Factory','UniswapV3Factory',raw,events=None)
    _deployment(ctx,ops[1],'Coin0','LfoCoin',raw)
    _deployment(ctx,ops[2],'Coin1','LfoCoin',raw)
    require(ops[1]['ret']==ops[2]['ret'] and len(ops[0]['logs'])==4,'LFO_COIN_RUNTIME')
    for index,p,fee,spacing in [(3,'main',3000,60),(5,'side',500,10)]:
        _op(ctx,ops[index],'factory',0,'createPool',[r['a'],r['b'],fee],[r[p]],
            [_event(ctx,'factory','PoolCreated',[r['a'],r['b'],fee],spacing,r[p])])
        _op(ctx,ops[index+1],p,0,'initialize',[Q],[],[_event(ctx,p,'Initialize',[],Q,0)])
    for index,name in [(7,'maker'),(8,'holder')]:
        _deployment(ctx,ops[index],name.title(),'LfoAccount',raw,(r['main'],r['side'],name=='holder'),
                    [_send(ctx,t,ZERO,r[name],100000000) for t in ('a','b')])
    require(ops[7]['ret']==ops[8]['ret'],'LFO_ACCOUNT_RUNTIME')
    _deposit(ctx,ops[9],'maker','main',L)
    _deposit(ctx,ops[10],'maker','side',L)
    _deposit(ctx,ops[11],'holder','main',N)
    start,down,up,old0,old1=_start()
    _trade(ctx,ops[12],'maker',2,'main',True,1,L+N,down)
    _trade(ctx,ops[13],'maker',3,'main',False,0,L+N,up)
    _pull(ctx,ops[14],4,0,0,0,old0,old1)
    _snapshot(ctx,ops[15],4,start)
    full=_principal(N,Q)
    _pull(ctx,ops[16],5,N,*full)
    empty=(0,0,0,0)
    _snapshot(ctx,ops[17],5,_end(start,0,0,0,empty,empty,0,full,(0,0)))
    _snapshot(ctx,ops[18],4,start)
    return ctx,start


def check_reference(w,row,context):
    ctx,start=context
    r,i,j,first,rejected,m,s,e,x,y=_exit(w)
    require(row['row']==w and len(row['log'])==2+2*rejected+int(0<r<N)+int(i>0)+int(j>0),
            'LFO_TRACE_COUNT')
    it=iter(row['log'])
    if rejected:
        _op(ctx,next(it),'holder',5,'pull',[N+1],[],[],False)
        _snapshot(ctx,next(it),5,start)
    if first and j:
        _trade(ctx,next(it),'holder',5,'side',True,j,L,s)
    if r<N:
        _pull(ctx,next(it),5,N-r,*x)
    if i:
        _trade(ctx,next(it),'holder',5,'main',True,i,L+r,m)
    if r:
        _pull(ctx,next(it),5,r,*y,e)
    if not first and j:
        _trade(ctx,next(it),'holder',5,'side',True,j,L,s)
    end=_end(start,r,i,j,m,s,e,x,y)
    _snapshot(ctx,next(it),5,end)
    require(next(it,None) is None and all(type(n) is int and 0<=n<2**53 for n in row['result']),
            'LFO_OUTPUT')
    full=_principal(N,Q)
    require(row['result'][10:]==[start[0]+full[0]-end[0],
            end[1]+4002-(start[1]+full[1]-2000),(end[2]-start[2])//1000],'LFO_WALLET')
