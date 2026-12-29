"""Strict ROLL transaction and source decoder. KERNEL needs only the standard library."""
from functools import lru_cache
from pathlib import Path
import re
from common import load, h, require as need

ROOT = Path(__file__).resolve().parent
A,B,C = 4097,4098,4099
W = 10**18
COMPILER = '0.6.12+commit.27d51765.Emscripten.clang'
SOLJSON = '3e1956c550ca48e289044c7c0bd892403081b4b5e17e77ce707c815ce6c4228f'


@lru_cache(maxsize=1)
def identifiers():
    return load(ROOT/'abi.json')


def words(*values):
    return ''.join(format(n,'064x') for n in values)


def addr(n):
    return '0x'+format(n,'040x')


def event(at, name, topics, data):
    return [addr(at), [identifiers()[name]]+['0x'+words(n) for n in topics], '0x'+words(*data)]


def decode(op,n):
    ret = op['ret']
    need(ret.startswith('0x') and len(ret)==2+64*n,'ROLL_RET_LENGTH')
    return [int(ret[i:i+64],16) for i in range(2,len(ret),64)]


def _gas(op):
    s = op['gas']
    need(type(s) is str and re.fullmatch('[1-9][0-9]*',s) and int(s)<=18000000,'ROLL_GAS')


class Reader:
    def __init__(self, ops):
        self.ops = iter(ops)

    def call(self, t, who, to, name, args=(), ok=True, logs=()):
        op = next(self.ops,None)
        need(op is not None and type(op['t']) is int and op['t']==t and
             op['who']==addr(who) and op['to']==addr(to),'ROLL_CALL_CONTEXT')
        _gas(op)
        need(op['data']==identifiers()[name]+words(*args),'ROLL_CALL_INPUT')
        need(op['ok'] is ok,'ROLL_CALL_STATUS')
        if logs is not None:
            need(op['logs']==list(logs),'ROLL_EVENTS')
        if ok and name=='approve(address,uint256)':
            need(op['ret']=='0x'+words(1),'ROLL_APPROVE')
        elif ok and name not in ('stakingToken()','userLocks(address,uint256)','readState()'):
            need(op['ret']=='0x','ROLL_VOID')
        return op

    def done(self):
        need(next(self.ops,None) is None,'ROLL_EXTRA_CALL')


def source_list():
    anchors = [s for s in load(ROOT.parent.parent/'sources.json') if re.fullmatch('ROLL[0-9]{2}',s['id'])]
    anchors.sort(key=lambda s:s['id'])
    need([s['id'] for s in anchors]==[f'ROLL{i:02}' for i in range(1,14)],'ROLL_ANCHORS')
    return anchors


def check_files(raw):
    need(raw['compiler']==COMPILER and raw['target']=='istanbul' and
         raw['optimizerRuns']==200 and raw['fork']=='shanghai','ROLL_COMPILER')
    local = ['Fixture.sol','adapter.cjs','run.cjs','proposal.json','abi.json']
    files = {'ROLL/'+f:h((ROOT/f).read_bytes()) for f in local}
    for f in ('package.json','package-lock.json'):
        files[f] = h((ROOT.parent/f).read_bytes())
    lock = load(ROOT.parent/'package-lock.json')['packages']
    need(lock['']['dependencies']['solc0612']=='npm:solc@0.6.12' and
         lock['node_modules/solc0612']['version']=='0.6.12','ROLL_COMPILER_LOCK')
    files['solc0612/soljson.js'] = SOLJSON
    for item in source_list():
        unit = item['locator']
        need(re.fullmatch(r'(?:@openzeppelin/contracts/)?[A-Za-z0-9_/]+\.sol',unit),'ROLL_UNIT')
        data = (ROOT/'upstream'/unit).read_bytes()
        need(len(data)==item['bytes'] and h(data)==item['raw_sha256'],'ROLL_UPSTREAM')
        files['ROLL/upstream/'+unit] = item['raw_sha256']
    need(len(files)==21 and raw['files']==files and raw['source']==files['ROLL/Fixture.sol'],'ROLL_FILE_SET')


def bind(raw, family, epoch, order):
    need(raw['family']==family=='ROLL' and raw['epoch']==str(epoch),'ROLL_CONTEXT')
    check_files(raw)
    need(set(raw['programs'])==set(order),'ROLL_PROGRAMS')
    need([i for i,op in enumerate(raw['setup']) if op['to']=='CREATE']==[0,2,3,4],'ROLL_SETUP_ORDER')
    names = {}
    for op in raw['setup']:
        if op['to']!='CREATE':
            continue
        at = op['created']
        name, codehash = raw['deployed'][at]
        need(op['t']==0 and op['ok'] is True and op['who']==addr(C) and name not in names,'ROLL_CREATE')
        _gas(op)
        code = bytes.fromhex(op['ret'][2:])
        need(0<len(code)<=24576 and h(code)==codehash,'ROLL_RUNTIME')
        pin,size,unit = raw['programs'][name]
        need(unit==('CvxLockerV2.sol' if name=='CvxLockerV2' else 'Fixture.sol'),'ROLL_PROGRAM_UNIT')
        init = bytes.fromhex(op['data'][2:])
        need(0<size<=len(init) and h(init[:size])==pin,'ROLL_INITCODE')
        names[name] = int(at,16)
        logs = [event(int(at,16),'OwnershipTransferred(address,address)',[0,C],[])] if name=='CvxLockerV2' else []
        need(op['logs']==logs,'ROLL_CREATE_EVENT')
    need(list(names)==order and len(set(names.values()))==len(order),'ROLL_DEPLOYMENT_ORDER')
    need(len(raw['deployed'])==len(order)+1,'ROLL_DEPLOYMENT_COUNT')
    return names


def whole(value,scale):
    n,rem = divmod(value,scale)
    need(n>=0 and rem==0,'ROLL_UNIT')
    return n


def finish(row, w, out):
    need(row['row']==list(w) and all(type(x) is int for x in row['row']),'ROLL_ROW')
    need(len(out)==15 and all(type(x) is int for x in row['result']) and out==row['result'],'ROLL_RAW_PROJECTION')
    return out
