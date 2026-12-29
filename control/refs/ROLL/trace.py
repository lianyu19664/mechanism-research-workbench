"""ROLL raw projection. The algebraic payoff is never used here."""
from .receipt import A,B,C,W,Reader,addr,bind,decode,event,finish,need,whole,words

DAY, WEEK = 86400,604800
T, ORIGIN, DUE = 2800*WEEK,16*WEEK,17*WEEK
STAKE = int('4e3fbd56cd56c3e72c1403e103b45db9da5b9d2b',16)
Q, U = 100*W,DAY*10**12


def _read(reader, lens, t):
    z = decode(reader.call(t,C,lens,'readState()'),28)
    need(z[6]+z[7]==Q and z[16]+z[17]==z[18]==z[19]==z[7]+z[20],'PRINCIPAL')
    need(z[17]==0 and z[16]==z[18],'ROLL_LIQUID_CUSTODY')
    need(z[24]==z[7] and z[25]==z[20]==z[21]==Q and sum(z[12:16])==196*U,'WEIGHTS')
    return z


def _fund(reader, l, r, t, n):
    e = event(l,'RewardAdded(address,uint256)',[r],[n])
    reader.call(t,C,l,'notifyRewardAmount(address,uint256)',[r,n],logs=[e])


def _lock(l, who, epoch):
    return event(l,'Staked(address,uint256,uint256,uint256,uint256)',[who,T+epoch],[Q,Q,Q])


def _withdraw(l, relock):
    return event(l,'Withdrawn(address,uint256,bool)',[A],[Q,int(relock)])


def _payout(op, l, r, who, qty):
    expect = [event(l,'RewardPaid(address,address,uint256)',[who,r],[qty])] if qty else []
    need(op['logs']==expect and op['ret']=='0x','REWARD_EVENT')


def check_setup(raw):
    names = bind(raw,'ROLL',T,['CvxLockerV2','RollToken','RollProxy','RollRead'])
    l,r,p,lens = names.values()
    need(len({A,B,C,STAKE,l,r,p,lens})==8,'ROLL_ACTORS')
    for i,name,args in zip((0,2,3,4),names,((),(),(l,STAKE),(l,r,A,B)),strict=True):
        size = raw['programs'][name][1]
        need(raw['setup'][i]['data'][2+2*size:]==words(*args),'ROLL_CONSTRUCTOR')
    static = raw['deployed'][addr(STAKE)]
    need(static==['RollToken',raw['deployed'][addr(r)][1]],'CVX_RUNTIME')
    reader = Reader([op for op in raw['setup'] if op['to']!='CREATE'])
    need(decode(reader.call(0,C,l,'stakingToken()'),1)==[STAKE],'STAKE_ADDRESS')
    reader.call(0,C,l,'setStakingContract(address)',[p])
    reader.call(0,C,l,'addReward(address,address,bool)',[r,C,0])
    for who in (A,B):
        reader.call(0,C,STAKE,'seed(address,uint256)',[who,Q])
        reader.call(0,who,STAKE,'approve(address,uint256)',[l,2*Q])
    reader.call(0,C,r,'seed(address,uint256)',[C,196*U])
    reader.call(0,C,r,'approve(address,uint256)',[l,196*U])
    for who,t in ((A,0),(B,WEEK)):
        reader.call(t,who,l,'lock(address,uint256,uint256)',[who,Q,0],logs=[_lock(l,who,t+WEEK)])
    for who,t in ((A,DUE),(B,DUE+WEEK)):
        need(decode(reader.call(WEEK,C,l,'userLocks(address,uint256)',[who,0]),3)==[Q,Q,T+t],'EXPIRY')
    _fund(reader,l,r,ORIGIN,98*U)
    z = _read(reader,lens,ORIGIN)
    need(z[:4]==[T+DUE,14*10**12,T+ORIGIN,0] and z[6:16]==[0,Q,Q,0,0,T+DUE,0,0,98*U,98*U],'SETUP')
    need(z[4:6]+z[22:24]+z[26:28]==[0]*6,'ROLL_FRESH_REWARDS')
    reader.done()
    return names


def check_reference(names,w,row):
    l,r,_,lens = names.values()
    t,s = w
    m,k = divmod(s,8)
    need(1<=t<=6 and 0<=s<32,'ROLL_INPUT')
    ops = Reader(row['log'])
    if k:
        _fund(ops,l,r,ORIGIN+t*DAY,14*k*U)
    pre = _read(ops,lens,DUE-1)
    need(pre[0]==T+DUE+(t*DAY if k else 0) and pre[2]==pre[0]-WEEK,'ROLL_FIXED_HORIZON')
    need(pre[4:6]+pre[22:24]==[0]*4 and pre[12:16]==[0,0,(98+14*k)*U,(98-14*k)*U],'ROLL_FUNDING')
    need(pre[6:12]==[0,Q,Q,0,0,T+DUE] and pre[26]==pre[27],'ROLL_PRE')
    bad = ops.call(DUE-1,A,l,'processExpiredLocks(bool)',[0],False)
    reason = b'no exp locks'
    need(bad['ret']=='0x08c379a0'+words(32,len(reason))+reason.ljust(32,b'\0').hex(),'VETO')
    need(_read(ops,lens,DUE-1)==pre and pre[8]==Q and pre[10]==0,'ROLLBACK')
    due = _read(ops,lens,DUE)
    need(due[8]==0 and due[10]==Q and due[11]==T+DUE,'AT_EXPIRY')
    need(due[:8]==pre[:8] and due[9]==0 and due[11:26]==pre[11:26],'ROLL_MATURITY')
    need(due[26]==due[27] and 2*(due[26]-pre[26])==pre[1],'ROLL_LAST_SECOND')
    if m!=1:
        logs = [_withdraw(l,m==2)]+([_lock(l,A,DUE)] if m==2 else [])
        ops.call(DUE,A,l,'processExpiredLocks(bool)',[int(m==2)],logs=logs)
    if m==3:
        ops.call(DUE,A,l,'lock(address,uint256,uint256)',[A,Q,0],logs=[_lock(l,A,DUE+WEEK)])
    first = ops.call(DUE,A,l,'getReward(address,bool)',[A,0],logs=None)
    z = _read(ops,lens,DUE)
    _payout(first,l,r,A,z[12])
    need(z[12]==due[26] and z[3]==z[4] and z[26]==0 and z[2]==T+DUE,'FIRST_CREDIT')
    need(z[5]==0 and z[13]==0 and z[14]+z[12]==pre[14] and z[15]==pre[15] and
         z[22:24]==[0,0] and z[27]==z[12],'ROLL_FIRST_SETTLEMENT')
    end = z[0]-T
    need(DUE<=end<DUE+WEEK and z[0:2]==due[0:2],'FINISH')
    if m==1:
        ops.call(end,A,l,'processExpiredLocks(bool)',[0],logs=[_withdraw(l,False)])
    late = ops.call(end,A,l,'getReward(address,bool)',[A,0],logs=None)
    other = ops.call(end,B,l,'getReward(address,bool)',[B,0],logs=None)
    f = _read(ops,lens,end)
    ops.done()
    _payout(late,l,r,A,f[12]-z[12])
    _payout(other,l,r,B,f[13])
    need(f[2]==f[0]==z[0] and f[3]==f[4]==f[22] and f[5]==f[23]==f[26]==f[27]==0,'FINAL_CREDIT')
    need(f[1]==z[1] and f[14]==0 and f[15]==z[15] and f[12]+f[13]==pre[14],'ROLL_BUDGET')
    need(f[6:12]==([Q,0,0,0,0,0] if m<=1 else z[6:12]),'ROLL_TERMINAL_PRINCIPAL')
    term = max(0,z[11]-T-DUE)
    return finish(row,w,[int(not bad['ok']),whole(z[1],10**12),whole(end-ORIGIN,DAY),whole(z[12],U),
                         *[whole(n,W) for n in z[6:11]],whole(term,WEEK),whole(f[12]-z[12],U),
                         whole(f[12],U),whole(f[13],U),whole(f[6],W),whole(f[14],U)])
