"""Decode VE receipts in atomic units. No input hour substitutes for a payment."""
from .receipt import A,B,C,W,ORDER,Reader,bind,decode,event,finish,need,whole

H, U = 3600,3600*10**12
E, D = 10*H, 110*H
T = 2800*604800 - E
SLOPE = W // (4*365*86400)
REFRESH = 'UpdateLiquidityLimit(address,uint256,uint256,uint256,uint256)'


def _read(ops,lens,t):
    z = decode(ops.call(t,C,lens,'readState()',returns=21),21)
    need(z[0]==z[1]==SLOPE*max(E-t,0),'VOTES')
    need(z[2]+z[3]==z[4] and z[3]==400*W,'WORKING_SUPPLY')
    need(z[6]>=z[8]==z[10] and z[7]>=z[9]==z[11],'WALLET')
    need(z[12]==W and sum(z[10:13])==z[13] and z[14:17]==[100*W,1000*W,1100*W],'ASSETS')
    return z


def check_setup(raw):
    names = bind(raw,T)
    lp,r,v,ctl,m,g,lens = names.values()
    ops = Reader(raw['setup'][len(ORDER):],T)
    ops.call(0,C,ctl,'add(address)',[g])
    ops.call(0,C,r,'setMinter(address)',[m])

    def fund(token,who,target,n):
        ops.call(0,C,token,'seed(address,uint256)',[who,n])
        approval = ops.call(0,who,token,'approve(address,uint256)',[target,n],returns=1)
        need(decode(approval,1)==[1],'APPROVAL')

    fund(r,A,v,W)
    logs = [event(v,'Deposit(address,uint256,uint256,int128,uint256)',[A,T+E],[W,1,T]),
            event(v,'Supply(uint256,uint256)',[],[0,W])]
    ops.call(0,A,v,'create_lock(uint256,uint256)',[W,T+E],logs=logs)
    for fn,args,expected in [('locked__end(address)',[A],T+E),('user_point_epoch(address)',[A],1),
                             ('user_point_history__ts(address,uint256)',[A,1],T)]:
        need(decode(ops.call(0,C,v,fn,args,returns=1),1)==[expected],'LOCK_POINT')
    for who,n,total,active,supply in [(B,1000,1000,400,400),(A,100,1100,100,500)]:
        fund(lp,who,g,n*W)
        logs = [event(g,REFRESH,[],[who,n*W,total*W,active*W,supply*W]),
                event(g,'Deposit(address,uint256)',[who],[n*W]),
                event(g,'Transfer(address,address,uint256)',[0,who],[n*W])]
        ops.call(0,who,g,'deposit(uint256)',[n*W],logs=logs)
    start = _read(ops,lens,0)
    need(start==[SLOPE*E,SLOPE*E,100*W,400*W,500*W,T,0,0,0,0,0,0,
                 W,W,100*W,1000*W,1100*W,0,0,2,T],'INITIAL_STATE')
    ops.done()
    return names,start


def checkpoint(prior,z,t,i,refresh):
    # The global index equals the latest personal index in this two-user trace.
    # No extra checkpoint is allowed between two reads, including same-second calls.
    elapsed = T+t-max(prior[5],prior[20])
    need(elapsed>=0 and z[19]==prior[19]+1 and z[(5,20)[i]]==T+t,'CHECKPOINT_CLOCK')
    idx = max(prior[17:19])+whole(55*10**12*W*elapsed,prior[4])
    earned = whole(prior[2+i]*(idx-prior[17+i]),W)
    need(z[17+i]==idx and z[6+i]==prior[6+i]+earned,'CREDIT')
    other = 1-i
    for field in (2+other,6+other,8+other,10+other,17+other,(5,20)[other]):
        need(z[field]==prior[field],'OTHER_ACCOUNT')
    if refresh:
        need(z[2+i]==z[14+i]*40//100,'POST_EXPIRY_LIMIT')
    else:
        need(z[2:5]==prior[2:5],'QUOTE_LIMIT')


def check_reference(setup,w,row):
    names,start = setup
    c,k = w
    g,m,lens = names['LiquidityGaugeV3'], names['Minter'], names['VeRead']
    ops = Reader(row['log'],T)
    pre = _read(ops,lens,E-1)
    need(pre[2:]==start[2:] and pre[0]>0,'SNAPSHOT')
    early = ops.call(E-1,C,g,'kick(address)',[A],False)
    need(_read(ops,lens,E-1)==pre,'EARLY_ROLLBACK')

    def quote(t,prior):
        n = decode(ops.call(t,C,g,'claimable_tokens(address)',[A],returns=1),1)[0]
        z = _read(ops,lens,t)
        checkpoint(prior,z,t,0,False)
        need(z[6]-z[8]==n and z[8:14]==prior[8:14],'QUOTE')
        return n,z

    def mint(t,who,last):
        i = 0 if who==A else 1
        op = ops.call(t,who,m,'mint(address)',[g],logs=None)
        z = _read(ops,lens,t)
        checkpoint(last,z,t,i,True)
        delta = z[10+i]-last[10+i]
        need(z[6+i]==z[8+i] and delta==z[6+i]-last[8+i]==z[13]-last[13] and delta>=0,'MINT_AMOUNT')
        logs = [event(g,REFRESH,[],[who,z[14+i],z[16],z[2+i],z[4]])]
        if delta:
            logs.append(event(m,'Minted(address,address,uint256)',[who],[g,z[8+i]]))
        need(op['logs']==logs,'MINT_EVENTS')
        return z

    amount, at_expiry = quote(E,pre)
    need(amount==110*U and at_expiry[10]==0,'INITIAL_CREDIT')
    reset, last = None, at_expiry
    for at, action in sorted([(E+H*k,0),(E+H*c,1)]):
        if action==0:
            kick = ops.call(at,C,g,'kick(address)',[A],ok=None,logs=None)
            z = _read(ops,lens,at)
            need(kick['ok']==(last[2]>last[14]*40//100),'KICK_GUARD')
            if kick['ok']:
                checkpoint(last,z,at,0,True)
                need(z[8:14]==last[8:14],'KICK_EFFECT')
                need(kick['logs']==[event(g,REFRESH,[],[A,z[14],z[16],z[2],z[4]])],'KICK_EVENT')
            else:
                need(z==last,'LATE_ROLLBACK')
        else:
            first = z = mint(at,A,last)
        if reset is None and z[2]<at_expiry[2]:
            reset = z
        last = z
    need(reset is not None and first[10]>0,'RESET')
    charged = mint(D,A,last)
    need((charged[10]==first[10])==(c==100),'ZERO_DELTA')
    both = mint(D,B,charged)
    remaining, z = quote(D,both)
    need(z[17]==z[18] and z[10]+z[11]==55*10**12*D and remaining==0,'INTEGRAL')
    ops.done()
    return finish(row,w,[int(not early['ok']),whole(at_expiry[10],U),whole(at_expiry[2],W),
                         whole(at_expiry[4],W),int(kick['ok']),whole(reset[5]-T-E,H),whole(reset[6],U),
                         whole(reset[2],W),whole(reset[4],W),whole(first[10],U),whole(z[10]-first[10],U),
                         whole(z[10],U),whole(z[11],U),whole(z[8],U),whole(remaining,U)])
