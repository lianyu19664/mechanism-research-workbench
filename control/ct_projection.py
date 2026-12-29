"""Compound CT-LIQ hooks. No network or contract execution on import."""
import hashlib
import json
import random
import re
from pathlib import Path

REFS=Path(__file__).resolve().parent/'refs'
A,B,C=4097,4098,4099
WAD=10**18
PPM=10**6
DT=10**6
YEAR=2102400
FACTOR=WAD//4
MUTANTS='LINEAR RESERVE REPORT DELTA CEIL EQUAL SKIP ROLLBACK CASHUNIT BOOK RESERVEUP'
ABI={s.split('(')[0]:v for s,v in json.loads((REFS/'ct-abi.json').read_bytes()).items()}

def require(p,code):
    if not p:
        raise ValueError('CT_'+code)

def inputs(w):
    require(len(w)==2 and all(type(z)==int for z in w),'ROW_TYPE')
    d,r=w
    require(0<=d<=810000 and 0<=r<190000,'DOMAIN')
    return 810000-d,190000-r

def predict(w,mut=''):
    """Closed integer projection, independent of ABI and EVM state."""
    b,q=inputs(w)
    require(not mut or mut in MUTANTS.split(),'UNKNOWN_MUTATION')
    cash=PPM-b
    rate=50000*b+450000*max(0,b-800000)
    if mut=='LINEAR':
        rate=50000*b
    share=rate if mut=='RESERVE' else (3*rate)//4
    quote=rate if mut=='REPORT' else b*share//PPM
    interest=rate*b*(DT-int(mut=='DELTA'))//WAD
    reserve=0 if mut=='RESERVE' else (interest+3*int(mut=='RESERVEUP'))//4
    net=PPM+interest-reserve
    requested=190000 if mut=='BOOK' else q
    amount=(net*requested+(PPM-1)*int(mut=='CEIL'))//PPM
    ok=(amount<cash if mut=='EQUAL' else amount<=cash) or mut=='SKIP'
    paid=amount if ok else 0
    left=190000-q if ok or mut=='ROLLBACK' else 190000
    return [cash//100 if mut=='CASHUNIT' else cash,rate,quote,interest,reserve,net,amount,int(ok),paid,left]

def _largest_request(b):
    # For generation alone, floor(Nq/10^6) <= C iff Nq <= (C+1)*10^6-1.
    rate=40000000000+(b-800000)*500000
    interest=rate*b//10**12
    assets=PPM+interest-interest//4
    return min(190000,((PPM-b+1)*PPM-1)//assets)

def generated(seed,domain):
    rng=random.Random(int(seed,16))
    firm=list(map(tuple,domain['witness']))
    firm.extend((810000-b,0) for b in range(805104,805120))
    normal=[(810000-b,rng.randrange(1,190000)) for b in rng.sample(range(1,799999),32)]
    # A mix of below, at and above the kink, each with a positive redeem size.
    boundary=[(10001-i%3,r) for i,r in enumerate(rng.sample(range(1,190000),32))]
    failures=[]
    successes=[]
    for b in rng.sample(range(805122,810000),32):
        q=_largest_request(b)
        require(1<=q<190000,'GENERATED_LIMIT')
        failures.append((810000-b,190000-q-1))
        successes.append((810000-b,190000-q))
    groups=normal,boundary,failures,successes
    sampled=[w for group in groups for w in group]
    require(len(set(sampled))==128 and not set(firm).intersection(sampled),'BUCKET_OVERLAP')
    return firm+sampled,list(map(len,groups))

def coverage(rows,outputs):
    """Count distinct observed samples, including any replays and appended controls."""
    ledger={tuple(w):out for w,out in zip(rows,outputs,strict=True)}
    require(len(ledger)==len(rows)>=128,'ROW_CARDINALITY')
    buckets=[0]*4
    peaks=set()
    for (d,r),out in ledger.items():
        b,q=inputs((d,r))
        cash,rate,quote,interest,reserve,exchange,amount,ok,paid,left=out
        require(ok in [0,1] and paid==(amount if ok else 0),'RECEIPT')
        if not ok:
            require(cash<amount and left==190000,'FAILURE_CONTROL')
            buckets[2]+=1
        elif r>0 and (d,r-1) in ledger and ledger[d,r-1][7]==0:
            nxt=ledger[d,r-1]
            require(out[:6]==nxt[:6] and amount<=cash<nxt[6] and left==r,'ADJACENT')
            buckets[3]+=1
        elif 799999<=b<=800001 or 805104<=b<=805119:
            buckets[1]+=1
        else:
            buckets[0]+=1
        if ok and paid==194882:
            peaks.add((b,q))
        require(paid<=194882,'GLOBAL_BOUND')
    require(min(buckets)>=32 and sum(buckets)==len(rows),'OBSERVED_COVERAGE')
    require(peaks=={(b,190000) for b in range(805105,805119)},'PEAK_INTERVAL')
    for key,want in ANCHORS.items():
        require(ledger.get(key)==want,'MANDATORY_EDGE_'+str(key))
    return buckets

# Hand-derived regression controls independent of the random input stream.
ANCHORS={
    (810000,0):[1000000,0,0,0,0,1000000,190000,1,190000,0],
    (10000,0):[200000,40000000000,24000000000,32000,8000,1024000,194560,1,194560,0],
    (4896,0):[194896,42552000000,25694089056,34258,8564,1025694,194881,1,194881,0],
    (4895,0):[194895,42552500000,25694422884,34259,8564,1025695,194882,1,194882,0],
    (4882,0):[194882,42559000000,25698762721,34265,8566,1025699,194882,1,194882,0],
    (4881,0):[194881,42559500000,25699096560,34265,8566,1025699,194882,0,0,190000],
    (4879,0):[194879,42560500000,25699764240,34266,8566,1025700,194883,0,0,190000],
    (4879,2):[194879,42560500000,25699764240,34266,8566,1025700,194880,0,0,190000],
    (4879,3):[194879,42560500000,25699764240,34266,8566,1025700,194879,1,194879,3],
    (0,5055):[190000,45000000000,27337500000,36450,9112,1027338,190001,0,0,190000],
    (0,5056):[190000,45000000000,27337500000,36450,9112,1027338,189999,1,189999,5056],
    (0,189999):[190000,45000000000,27337500000,36450,9112,1027338,1,1,1,189999]
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def address(n):
    return '0x'+format(n,'040x')

def pack(*values):
    return ''.join(format(v,'064x') for v in values)

def event(contract,kind,*data):
    return [contract,[ABI[kind]],'0x'+pack(*data)]

def transfer(contract,src,dst,amount):
    return [contract,[ABI['Transfer'],'0x'+pack(src),'0x'+pack(dst)],'0x'+pack(amount)]

def ret(op):
    require(op['ok'] is True and re.fullmatch('0x[0-9a-f]{64}',op['ret']),'RETURN_WORD')
    return int(op['ret'],16)

def context(op,caller,to,t):
    require(op['who']==address(caller) and op['to']==to and op['value']=='0','CALL_BINDING')
    require(type(op['t'])==int and op['t']==t and op['height']==str(17200000+t),'CLOCK_BLOCK')
    require(op['timestamp']==str(1700000000+12*t),'CLOCK_SECONDS')
    require(type(op['ok'])==bool and re.fullmatch('[1-9][0-9]*',op['gas']) and int(op['gas'])<=18000000,'STATUS_GAS')

def call(op,caller,to,t,method,args=()):
    context(op,caller,to,t)
    require(op['data']==ABI[method]+pack(*args),'CALLDATA_'+method)

def source_pin(raw,source):
    registry=json.loads((REFS/'ct-imports.json').read_bytes())
    pairs=[(unit,item) for unit,item in registry['sources'].items() if item.get('id')==source['id']]
    require(len(pairs)==1,'ANCHOR_ID')
    unit,item=pairs[0]
    data=(REFS/item['path']).read_bytes()
    require(unit==item['path'] and item['url']==source['url'],'SOURCE_URI')
    require(len(data)==item['bytes']==source['bytes'],'SOURCE_LENGTH')
    require(sha(data)==item['sha256']==raw['files'][unit]==source['raw_sha256'],'SOURCE_BODY')

def check_setup(raw):
    registry=json.loads((REFS/'ct-imports.json').read_bytes())
    require(registry['claim']=='CT-LIQ' and registry['family']=='CT' and registry['entry']=='Fixture.sol','REGISTRY')
    require(raw['fork']=='shanghai' and raw['compiler'].startswith('0.8.10+commit.fc410830.'),'COMPILER')
    expected={unit:m['sha256'] for unit,m in registry['sources'].items() if unit!='Fixture.sol'}
    require(len(expected)==11 and raw['files']==expected,'IMPORT_CLOSURE')
    require(sha((REFS/'CTFixture.sol').read_bytes())==raw['source']==registry['sources']['Fixture.sol']['sha256'],'FIXTURE')
    for m in [*registry['sources'].values(),*registry['licenses']]:
        data=(REFS/m['path']).read_bytes()
        require(len(data)==m['bytes'] and sha(data)==m['sha256'],'PIN')
    ops=raw['setup']
    require(len(ops)==17,'SETUP_SIZE')
    deployed=[op['created'] for op in ops[:4]]
    require(len(set(deployed))==4 and all(re.fullmatch('0x[0-9a-f]{40}',z) and int(z,16) not in (0,A,B,C) for z in deployed),'DEPLOYED_ADDRESSES')
    token,ctrl,irm,market=deployed
    aToken,aCtrl,aIrm,aMarket=map(lambda a:int(a,16),deployed)
    def dynamic(s):
        return pack(len(s))+s.encode('ascii').hex().ljust(64,'0')
    args=[pack(A,B),'',pack(0,50000000000*YEAR,500000000000*YEAR,8*10**17),
          pack(aToken,aCtrl,aIrm,WAD,256,320,8,C)+dynamic('Fixture supply')+dynamic('cF')]
    programs=['AssetFixture','ControllerFixture','JumpRateModel','CErc20Immutable']
    logs=[[],[],[event(irm,'NewInterestParams',0,50000000000,500000000000,8*10**17)],
          [event(market,'NewComptroller',0,aCtrl),event(market,'NewMarketInterestRateModel',0,aIrm)]]
    require(set(raw['programs'])==set(raw['runtime'])==set(programs),'PROGRAM_SET')
    for op,program,arg,expected_logs in zip(ops[:4],programs,args,logs,strict=True):
        context(op,C,'CREATE',0)
        require(op['ok'] and op['logs']==expected_logs,'CONSTRUCTOR_EVENTS')
        require(op['data'].endswith(arg) and re.fullmatch(r'0x(?:[0-9a-f]{2})+',op['data']),'CONSTRUCTOR_ARGUMENTS')
        bytecode=op['data'][2:len(op['data'])-len(arg)]
        require(sha(bytecode.encode())==raw['programs'][program],'CONSTRUCTOR_CODE')
        require(re.fullmatch(r'0x(?:[0-9a-f]{2})+',op['ret']) and sha(op['ret'][2:].encode())==raw['runtime'][program],'DEPLOYED_CODE')
    def expect(i,caller,to,method,params,wanted,events=()):
        op=ops[i]
        call(op,caller,to,0,method,params)
        require(ret(op)==wanted and op['logs']==list(events),'SETUP_'+method)
    expect(4,C,market,'_setReserveFactor',[FACTOR],0,[event(market,'NewReserveFactor',0,FACTOR)])
    for i,who,amount in [(5,A,190000),(9,B,810000)]:
        expect(i,who,token,'approve',[aMarket,amount],1)
        mint=[transfer(token,who,aMarket,amount),event(market,'Mint',who,amount,amount),transfer(market,aMarket,who,amount)]
        expect(i+1,who,market,'mint',[amount],0,mint)
        expect(i+2,C,market,'balanceOf',[who],amount)
        expect(i+3,C,token,'balanceOf',[who],0)
    for i,(method,wanted) in enumerate([('totalSupply',PPM),('getCash',PPM),('reserveFactorMantissa',FACTOR),('exchangeRateStored',WAD)],13):
        expect(i,C,market,method,[],wanted)
    for row in raw['raw']:
        log=row['log']
        require(len(log)==20 and log[0]['to']==market and log[12]['to']==token,'SETUP_LINK')

def check_reference(w,row):
    """Project each independently restored state directly from 20 ABI operations."""
    b,q=inputs(w)
    ops=row['log']
    require(w==row['row'] and len(ops)==20,'SEQUENCE')
    market,token=ops[0]['to'],ops[12]['to']
    require(market!=token,'DISTINCT_TOKENS')
    m=int(market,16)
    methods=[('borrow',[b]),('getCash',[]),('totalBorrows',[]),('totalReserves',[]),
             ('borrowRatePerBlock',[]),('supplyRatePerBlock',[]),('accrueInterest',[]),
             ('totalBorrows',[]),('totalReserves',[]),('exchangeRateStored',[]),
             ('balanceOfUnderlying',[A]),('redeem',[q]),('balanceOf',[A]),('balanceOf',[A]),
             ('getCash',[]),('totalSupply',[]),('balanceOf',[C]),('balanceOf',[B]),
             ('totalBorrows',[]),('totalReserves',[])]
    for i,(op,(method,args)) in enumerate(zip(ops,methods,strict=True)):
        call(op,A if i==11 else C,token if i in (12,16) else market,0 if i<6 else DT,method,args)
        if i not in (0,6,11):
            require(op['logs']==[],'UNEXPECTED_LOG')
    values=[ret(op) if i!=11 or op['ok'] else None for i,op in enumerate(ops)]
    cash,old_debt,old_reserve,rate,quote=values[1:6]
    debt,reserve,exchange,book=values[7:11]
    received,left,post_cash,supply,borrower,other,new_debt,new_reserve=values[12:20]
    require(values[0]==values[6]==old_reserve==0 and cash==PPM-b and old_debt==b,'INITIAL_LEDGER')
    require(ops[0]['logs']==[transfer(token,m,C,b),event(market,'Borrow',C,b,b,b)],'BORROW_EVENT')
    require(0<=quote<=rate<=5000000000000 and debt>=b,'RAW_RATES')
    interest=debt-b
    index=WAD+rate*DT
    require(ops[6]['logs']==[event(market,'AccrueInterest',cash,interest,index,debt)],'ACCRUE_EVENT')
    require(reserve==interest//4 and exchange*PPM==(cash+debt-reserve)*WAD,'EXCHANGE')
    require(exchange%10**12==0 and book==exchange*190000//WAD,'BOOK')
    amount=exchange*q//WAD
    red=ops[11]
    if red['ok']:
        require(amount<=cash and values[11]==0 and received==amount and left==190000-q,'REDEEM_AMOUNTS')
        expected=[transfer(token,m,A,received),transfer(market,A,m,q),event(market,'Redeem',A,received,q)]
        require(red['logs']==expected,'TRANSFER_BURN_REDEEM')
    else:
        require(amount>cash and red['ret']==ABI['RedeemTransferOutNotPossible'] and red['logs']==[],'CASH_REVERT')
        require((received,left)==(0,190000),'ROLLBACK')
    require(post_cash==cash-received and post_cash+borrower+received==PPM,'UNDERLYING_CONSERVATION')
    require(supply==other+left and borrower==b and other==810000,'SHARE_LEDGER')
    require(new_debt==debt and new_reserve==reserve,'PRESERVED_ACCRUAL')
    result=[cash,rate,quote,interest,reserve,exchange//10**12,amount,int(red['ok']),received,left]
    require(row['result']==result and all(type(v)==int and 0<=v<2**53 for v in row['result']),'PROJECTION')
    if tuple(w) in RAW_ANCHORS:
        fields=list(map(str,[rate,quote,index,debt,reserve,exchange,cash,book,amount,received,post_cash,left,supply]))
        fields.append('0x' if red['ok'] else red['ret'])
        require(fields==RAW_ANCHORS[tuple(w)],'RAW_ANCHOR')

RAW_ANCHORS={tuple(item['input']):item['expected'] for item in json.loads((REFS/'ct-raw.json').read_bytes())['rows']}

def audit_binding(dom,raw,v):
    require(dom['name']=='CTokenCash' and dom['entry']=='CErc20Immutable','ENTRY')
    require(set(dom['anchors'])=={'CT%02d'%i for i in range(1,12)} and len(dom['anchors'])==11,'ANCHORS')
    require(set(RAW_ANCHORS)<=set(map(tuple,dom['witness'])),'MANDATORY_RAW')
    check_setup(raw)
    for w,expected,row in zip(v['rows'],v['expected'],raw['raw'],strict=True):
        check_reference(w,row)
        require(expected==row['result'],'SEALED_RESULT')
    require(coverage(v['rows'],v['expected'])==v['coverage'],'SEALED_BUCKETS')
