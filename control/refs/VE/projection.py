"""VE, an independent state machine in atomic units and seconds."""
from dataclasses import dataclass
from hashlib import sha256

Q, H, WEEK = 10**18, 3600, 604800
U, RATE = H*10**12, 55*10**12
E = 2800*WEEK
START, FINAL = E-10*H, E+100*H
MUTANTS = ("EARLY_KICK QUOTE_PAYS QUOTE_RESETS IGNORE_KICK TIE_MINT "
           "LIMIT_FIRST POSTPONE_RESET DUPLICATE_TOTAL NO_SECOND_MINT NO_BOOST DROP_CREDIT")


@dataclass
class User:
    lp: int
    locked: int = 0
    work: int = 0
    last: int = START
    index: int = 0
    credit: int = 0
    minted: int = 0
    wallet: int = 0

    def voting(self, at):
        slope = self.locked//(4*365*86400)
        return slope*max(0,E-at)


class Gauge:
    def __init__(self, mut):
        self.mut = mut
        self.last, self.index = START, 0
        self.a, self.b = User(100*Q,Q), User(1000*Q)
        self.supply = self.b.lp
        self.refresh(self.b,START)
        self.supply += self.a.lp
        self.refresh(self.a,START)

    def refresh(self, user, at):
        votes = self.a.voting(at)+self.b.voting(at)
        limit = user.lp*40//100
        if votes and self.mut != 'NO_BOOST':
            limit += (self.supply*user.voting(at)//votes)*60//100
        user.work = min(user.lp,limit)

    def checkpoint(self, user, at, refresh):
        if refresh and self.mut == 'LIMIT_FIRST':
            self.refresh(user,at)
        while self.last < at:
            stop = min((self.last//WEEK+1)*WEEK,at)
            supply = self.a.work+self.b.work
            self.index += RATE*Q*(stop-self.last)//supply
            self.last = stop
        user.credit += user.work*(self.index-user.index)//Q
        user.index = self.index
        user.last = at
        if refresh and self.mut != 'POSTPONE_RESET':
            self.refresh(user,at)

    def can_kick(self, at):
        eligible = self.a.voting(at) == 0 or START > self.a.last or self.mut == 'EARLY_KICK'
        return eligible and self.a.work > self.a.lp*40//100

    def kick(self, at):
        if self.mut == 'IGNORE_KICK' or not self.can_kick(at):
            return False
        self.checkpoint(self.a,at,True)
        return True

    def pay(self, user, at):
        self.checkpoint(user,at,True)
        prior = 0 if self.mut == 'DUPLICATE_TOTAL' else user.minted
        user.wallet += user.credit-prior
        user.minted = user.credit


def exact(value, scale):
    n, rem = divmod(value,scale)
    if rem or n < 0:
        raise ValueError('VE_PRECISION')
    return n


def predict(w, mut=''):
    c, k = w
    if type(c) is not int or type(k) is not int or not (0 <= c <= 100 and 0 <= k <= 100):
        raise ValueError('VE_DOMAIN')
    if mut and mut not in MUTANTS.split():
        raise ValueError('VE_MUTATION')
    g = Gauge(mut)
    a, b = g.a, g.b
    veto = int(not g.kick(E-1))
    g.checkpoint(a,E,mut == 'QUOTE_RESETS')
    if mut == 'DROP_CREDIT':
        a.credit = 0
    if mut == 'QUOTE_PAYS':
        a.wallet = a.minted = a.credit
    expiry = [veto,exact(a.wallet,U),exact(a.work,Q),exact(a.work+b.work,Q)]
    events = [(E+k*H,'kick'),(E+c*H,'mint')]
    if mut == 'TIE_MINT':
        events.reverse()
    reset = None
    for at, action in sorted(events,key=lambda e:e[0]):
        if action == 'kick':
            ok = g.kick(at)
            if not ok:
                continue
        else:
            g.pay(a,at)
            first = a.wallet
        if reset is None:
            reset = [exact(a.last-E,H),exact(a.credit,U),exact(a.work,Q),exact(a.work+b.work,Q)]
    if mut != 'NO_SECOND_MINT':
        g.pay(a,FINAL)
    g.pay(b,FINAL)
    g.checkpoint(a,FINAL,False)
    return [*expiry,int(ok),*reset,exact(first,U),exact(a.wallet-first,U),exact(a.wallet,U),
            exact(b.wallet,U),exact(a.minted,U),exact(a.credit-a.minted,U)]


def generated(seed, domain):
    """32 pairs per disjoint class plus every boundary pair in the deadline certificate."""
    groups = [[] for _ in range(4)]
    for c in range(101):
        for k in range(101):
            # NORMAL, BOUNDARY, REVERT, SEQUENCE in mandatory policy order.
            if c == k:
                bucket = 1
            elif c < k:
                bucket = 2
            elif c <= 30:
                bucket = 3
            else:
                bucket = 0
            groups[bucket].append((c,k))
    order = lambda x: sha256((str(seed)+':'+str(x[0])+':'+str(x[1])).encode()).digest()
    selected = [sorted(g,key=order)[:32] for g in groups]
    firm = [tuple(w) for w in domain['witness']]
    firm.extend((30,k) for k in range(101))
    firm.extend((c,k) for k in (19,20) for c in range(31))
    firm.extend((c,k) for c in (0,100) for k in (0,1,19,20,30,99,100))
    firm.extend((c,k) for c in (24,25,26,29,30,31) for k in (c-1,c,c+1))
    firm.extend((c,k) for c in range(24,31) for k in (49-c,50-c,51-c))
    return list(dict.fromkeys(firm+[w for g in selected for w in g])), list(map(len,selected))
