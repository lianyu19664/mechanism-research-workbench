"""Raw receipt checks for RecoveryOrderRef, run by the pinned remote controller."""
import hashlib
import json
from pathlib import Path
import re
from common import require

FOLDER = Path(__file__).resolve().parent
CALLER = '0x0000000000000000000000000000000000001003'
T = 1700000000
U, M, D = 10**18, 10**15, 10**9
SIGNATURE = 'batch(uint256,uint256)'
# Only the first argument can be indexed in the projected Solidity events.
EVENTS = {
    'FrontEndSnapshotUpdated': ('address,uint256,uint256', True),
    'FrontEndStakeChanged': ('address,uint256,address', True),
    'StabilityPoolLUSDBalanceUpdated': ('uint256', False),
    'DepositSnapshotUpdated': ('address,uint256,uint256,uint256', True),
    'UserDepositChanged': ('address,uint256', True),
    'ETHGainWithdrawn': ('address,uint256,uint256', True),
    'TroveIndexUpdated': ('address,uint256', False),
    'TroveLiquidated': ('address,uint256,uint256,uint8', True),
    'TroveUpdated': ('address,uint256,uint256,uint256,uint8', True),
    'S_Updated': ('uint256,uint256', False),
    'P_Updated': ('uint256', False),
    'Liquidation': ('uint256,uint256,uint256,uint256', False),
    'StabilityPoolETHBalanceUpdated': ('uint256', False),
}
# These contiguous source spans must occur in the exact remote compiler input.
SPANS = {
    'LRC01': [(407,412),(417,426),(467,489),(676,678),(688,732),(733,745),
              (779,794),(1162,1166),(1244,1257),(1287,1323),(1336,1348),
              (1418,1423),(1433,1435)],
    'LRC02': [(496,507),(521,524),(531,626),(641,646),(666,682),
              (781,819),(826,828),(872,918),(951,962),(973,980)],
    'LRC03': [(19,36),(47,58),(74,92)],
    'LRC04': [(8,113)],
    'LRC05': [(21,161)],
    'LRC06': [(535,537),(547,553)],
    'LRC07': [(6,6)],
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def ishex(data,n):
    return isinstance(data,str) and re.fullmatch('0x[0-9a-f]{'+str(2*n)+'}',data) is not None

def encoded(*values):
    return '0x'+''.join(format(v,'064x') for v in values)

def check_source(item,raw):
    key=item['id']
    body=(FOLDER/(Path(item['url']).name+'.src')).read_bytes()
    require(len(body)==item['bytes'] and sha(body)==item['raw_sha256']==raw['files'][key],
            'LRC_SOURCE_BODY')
    lines=body.decode('utf-8').split('\n')
    if key=='LRC02':
        require(lines[990].strip()=='StabilityPoolETHBalanceUpdated(ETH);'
                and 'receive() external payable' not in raw['sourceText'],'LRC_RECEIVE_SCOPE')
    for lo,hi in SPANS[key]:
        require('\n'.join(lines[lo-1:hi]) in raw['sourceText'],'LRC_EXCERPT_'+key+'_'+str(lo))

def envelope(raw):
    meta=json.loads((FOLDER/'sources.json').read_bytes())
    require([m['id'] for m in meta]==list(SPANS) and
            raw['files']=={m['id']:m['raw_sha256'] for m in meta},'LRC_SOURCE_SET')
    require(raw['family']=='LRC' and raw['fork']=='shanghai' and
            raw['compiler'].startswith('0.7.6+commit.7338295f.') and
            raw['entry']=='RecoveryOrderRef' and raw['signature']==SIGNATURE and
            raw['timestamp']==T and ishex(raw['selector'],4) and
            sha(raw['sourceText'].encode())==raw['source'],'LRC_ARTIFACT')
    for m in meta:
        check_source(m,raw)
    require(len(raw['setup'])==1,'LRC_SETUP')
    z=raw['setup'][0]
    require(z['who']==CALLER and z['to']=='CREATE' and z['ok'] is True and z['t']==0 and
            z['timestamp']==T and z['logs']==[] and ishex(z['created'],20) and
            0<int(z['gas'])<=18000000,'LRC_DEPLOY')
    for blob in [z['data'],z['ret']]:
        require(len(blob)>2 and ishex(blob,(len(blob)-2)//2),'LRC_BYTECODE')
    require(raw['programs']=={raw['entry']:sha(z['data'][2:].encode())}
            and raw['runtime']==sha(z['ret'][2:].encode())
            and z['data'].endswith(z['ret'][2:]),'LRC_BYTECODE_BINDING')
    topics=raw['topics']
    require(set(topics)=={name+'('+fields+')' for name,(fields,_) in EVENTS.items()}
            and len(set(topics.values()))==len(EVENTS)
            and all(ishex(t,32) for t in topics.values()),'LRC_ABI_TOPICS')
    for row in raw['raw']:
        require(len(row['log'])==1 and row['log'][0]['to']==z['created']
                and row['log'][0]['data'][:10]==raw['selector'],'LRC_DESTINATION')
        receipt(row['log'][0],words(row,row['row']),topics)

def words(row,w):
    require(type(w) is list and len(w)==2 and all(type(x) is int and 0<x<100000 for x in w)
            and w[0] in (1,2) and 13500<=w[1]<15900,'LRC_INPUT')
    require(row['row']==w and len(row['log'])==1,'LRC_TRACE')
    z=row['log'][0]
    require(z['who']==CALLER and z['t']==0 and z['timestamp']==T and ishex(z['to'],20)
            and z['ok'] is True and 0<int(z['gas'])<=18000000,'LRC_CALL')
    require(ishex(z['data'],68) and z['data'][10:]==encoded(*w)[2:]
            and ishex(z['ret'],32*19),'LRC_ABI')
    out=[int(z['ret'][i:i+64],16) for i in range(2,len(z['ret']),64)]
    require(all(v<2**53 for v in out) and type(row['result']) is list and
            all(type(v) is int for v in row['result']) and out==row['result']
            and out[:2]==w,'LRC_WORDS')
    return out

def receipt(z,out,topics):
    """Bind topics, indexed identities and all raw data, including zero and residual balances."""
    logs=[]
    def event(name,*args):
        fields,indexed=EVENTS[name]
        require(len(args)==len(fields.split(',')),'LRC_EVENT_WIDTH')
        topic=[topics[name+'('+fields+')']]
        if indexed:
            topic.append(encoded(args[0]))
            args=args[1:]
        logs.append([z['to'],topic,encoded(*args)])
    obs,other=0x3001,0x3002
    cumulative=0
    for who,deposit in ((obs,4000*U),(other,8000*U)):
        cumulative+=deposit
        event('FrontEndSnapshotUpdated',0,U,0)
        event('FrontEndStakeChanged',0,cumulative,who)
        event('StabilityPoolLUSDBalanceUpdated',cumulative)
        event('DepositSnapshotUpdated',who,U,0,0)
        event('UserDepositChanged',who,deposit)
        event('ETHGainWithdrawn',who,0,0)
    owners=[0x2003,0x2001,0x2002]
    first=0x2000+out[0]
    listed=[first,0x4003-first]
    require(out[6] in (0,1),'LRC_RECOVERY_FLAG')
    closed=listed[:1+out[6]]
    for who in closed:
        idx=owners.index(who)
        moved=owners[-1]
        owners[idx]=moved
        owners.pop()
        debt=(3000 if who==0x2001 else 6000)*U
        capped=debt*11//1000
        event('TroveIndexUpdated',moved,idx)
        event('TroveLiquidated',who,debt,capped-capped//200,2)
        event('TroveUpdated',who,0,0,0,2)
    balance=out[11]*U
    product=out[13]*D+out[14]
    returned=out[15]*D+out[16]
    reward=out[17]*M
    event('S_Updated',out[12]*U,0)
    event('P_Updated',product)
    event('StabilityPoolLUSDBalanceUpdated',balance)
    event('Liquidation',out[7]*U,out[8]*M,out[9]*M,len(closed)*200*U)
    event('FrontEndSnapshotUpdated',0,product,0)
    event('FrontEndStakeChanged',0,12000*product-returned,obs)
    event('StabilityPoolLUSDBalanceUpdated',balance-returned)
    event('DepositSnapshotUpdated',obs,0,0,0)
    event('UserDepositChanged',obs,0)
    event('ETHGainWithdrawn',obs,reward,4000*U-returned)
    event('StabilityPoolETHBalanceUpdated',out[8]*M-reward)
    require(z['logs']==logs,'LRC_RECEIPT')

