"""Read raw EVM receipts using the declared ABI, independently of the compiler ABI."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import subprocess

ROOT = Path(__file__).resolve().parent
A,B,C = 4097,4098,4099
W = 10**18
LOCK_FILES = ('package-lock.json','package.json','bootstrap.py','environment.json','vyper024.txt','vyper0212.txt')
SOURCES = ('gauges/LiquidityGaugeV3.vy','Minter.vy','VotingEscrow.vy')
ORDER = ('VeAsset','VeReward','VotingEscrow','VeController','Minter','LiquidityGaugeV3','VeRead')
CALLS = (
    'readState()', 'seed(address,uint256)', 'approve(address,uint256)', 'kick(address)',
    'mint(address)', 'claimable_tokens(address)', 'add(address)', 'setMinter(address)',
    'create_lock(uint256,uint256)', 'locked__end(address)', 'user_point_epoch(address)',
    'user_point_history__ts(address,uint256)', 'deposit(uint256)', 'Minted(address,address,uint256)',
    'Deposit(address,uint256,uint256,int128,uint256)', 'Supply(uint256,uint256)',
    'Deposit(address,uint256)', 'Transfer(address,address,uint256)',
    'UpdateLiquidityLimit(address,uint256,uint256,uint256,uint256)'
)


def need(ok, reason):
    if not ok:
        raise ValueError('VE_'+reason)


def digest(data):
    return sha256(data).hexdigest()


@lru_cache(maxsize=1)
def identifiers():
    need(os.getenv('GITHUB_ACTIONS') == 'true','REMOTE_ONLY')
    # ABI identifiers only. No code or ABI from the DIFF artifact is imported.
    program = "const {id}=require('ethers');console.log(JSON.stringify(JSON.parse(process.argv[1]).map(s=>id(s))))"
    encoded = subprocess.check_output(['node','-e',program,json.dumps(CALLS)],cwd=ROOT,timeout=30,
                                      env={'PATH':os.environ['PATH'],'LANG':'C.UTF-8'})
    return dict(zip(CALLS,json.loads(encoded),strict=True))


def words(*values):
    return ''.join(format(n,'064x') for n in values)


def addr(n):
    return '0x'+format(n,'040x')


def event(at, name, topics, data):
    return [addr(at), [identifiers()[name]]+['0x'+words(n) for n in topics], '0x'+words(*data)]


def decode(op,n):
    ret = op['ret']
    need(re.fullmatch('0x[0-9a-f]*',ret) and len(ret)==2+64*n,'RET_LENGTH')
    return [int(ret[i:i+64],16) for i in range(2,len(ret),64)]


def context(op,t,who,to,epoch):
    need(type(op['t']) is int and op['t']==t and op['time']==str(epoch+t)
         and op['block']==str(17200000+t),'TIME')
    need(op['who']==op['origin']==addr(who) and op['to']==to and op['value']=='0','CONTEXT')
    need(type(op['ok']) is bool and op['error']==(None if op['ok'] else 'revert'),'STATUS')
    need(re.fullmatch('[1-9][0-9]*',op['gas']) and int(op['gas'])<18000000,'GAS')
    need(op['ok'] or (op['ret']=='0x' and op['logs']==[]),'ROLLBACK_RECEIPT')


class Reader:
    def __init__(self, ops, epoch):
        self.ops = iter(ops)
        self.epoch = epoch

    def call(self, t, who, to, name, args=(), ok=True, logs=(), returns=0):
        op = next(self.ops,None)
        need(op is not None,'MISSING_CALL')
        context(op,t,who,addr(to),self.epoch)
        need(op['data']==identifiers()[name][:10]+words(*args),'CALL_INPUT')
        need(ok is None or op['ok'] is ok,'CALL_STATUS')
        decode(op,returns)
        if logs is not None:
            need(op['logs']==list(logs),'EVENTS_'+name)
        return op

    def done(self):
        need(next(self.ops,None) is None,'EXTRA_CALL')


def check_files(raw):
    lock = json.loads((ROOT/'environment.json').read_bytes())
    artifacts = {'python':lock['python']['sha256'],
                 'wheels':{k:v['sha256'] for k,v in lock['wheels'].items()}}
    need(raw['compiler']=={'solc':'0.6.12+commit.27d51765.Emscripten.clang',
         'target':'istanbul','optimizerRuns':200,'python':'3.8.20','artifacts':artifacts,
         SOURCES[0]:'0.2.12+commit.2c6842c',SOURCES[1]:'0.2.4+commit.7949850',
         SOURCES[2]:'0.2.4+commit.7949850'},'COMPILER')
    local = ('Fixture.sol','adapter.cjs','runner.cjs','sources.json') + LOCK_FILES
    files = {f:digest((ROOT/f).read_bytes()) for f in local}
    anchors = json.loads((ROOT/'sources.json').read_bytes())
    need([a['id'] for a in anchors]==['VEEXP01','VEEXP02','VEEXP03'],'ANCHOR_ORDER')
    for unit,item in zip(SOURCES,anchors,strict=True):
        data = (ROOT/'upstream'/unit).read_bytes()
        need(item['locator']==unit and len(data)==item['bytes'] and digest(data)==item['raw_sha256'],'UPSTREAM')
        files[unit] = item['raw_sha256']
    need(raw['files']==files and raw['source']==files['Fixture.sol'],'FILE_SET')
    return anchors


def bind(raw, epoch):
    need(raw['family']=='VE' and raw['epoch']==str(epoch) and raw['fork']=='shanghai','ENGINE')
    check_files(raw)
    need(set(raw['programs'])==set(ORDER) and len(raw['deployed'])==len(ORDER),'PROGRAM_SET')
    names, arguments = {}, []
    for name,op in zip(ORDER,raw['setup'][:len(ORDER)],strict=True):
        context(op,0,C,'CREATE',epoch)
        at = op['created']
        need(op['ok'] and op['logs']==[] and re.fullmatch('0x[0-9a-f]{40}',at),'CREATE')
        program = raw['programs'][name]
        source = next((u for u in SOURCES if Path(u).stem==name),'Fixture.sol')
        need(program['unit']==source and type(program['size']) is int and program['size']>0,'PROGRAM_UNIT')
        n = 2+program['size']*2
        need(re.fullmatch('0x(?:[0-9a-f]{2})+',op['data']) and len(op['data'])>=n,'INITCODE_BYTES')
        need(digest(bytes.fromhex(op['data'][2:n]))==program['init'],'INITCODE_HASH')
        need(re.fullmatch('0x(?:[0-9a-f]{2})+',op['ret']) and
             digest(bytes.fromhex(op['ret'][2:]))==program['runtime'],'RUNTIME_HASH')
        need(raw['deployed'][at]==[name,program['runtime']],'DEPLOYMENT')
        names[name] = int(at,16)
        arguments.append(op['data'][n:])
    need(len(set(names.values())|{0,A,B,C})==len(ORDER)+4,'ADDRESS_ALIAS')
    lp,r,v,ctl,m,g,lens = names.values()
    dynamic = ''.join(words(len(s))+s.encode().hex().ljust(64,'0') for s in ('Vote','ve','1'))
    need(arguments==['','',words(r,128,192,256)+dynamic,words(v),words(r,ctl),words(lp,m,C),
                     words(g,m,v,r,lp,A,B)],'CONSTRUCTOR_LINKS')
    return names


def whole(value,scale):
    n,rem = divmod(value,scale)
    need(n>=0 and rem==0,'UNIT')
    return n


def finish(row, w, out):
    need(row['row']==list(w) and all(type(x) is int for x in row['row']),'ROW')
    need(len(out)==15 and all(type(x) is int for x in row['result']) and out==row['result'],'RAW_PROJECTION')
    return out
