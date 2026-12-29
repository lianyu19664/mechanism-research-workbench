"""ROLL, independent atomic accounting. No EVM, contract code or theorem imports."""
from dataclasses import dataclass
from hashlib import sha256

DAY, WEEK = 86400, 604800
Q, TICK = 10**18, 10**12
U = DAY*TICK
MUTANTS = ("EARLY_EXIT DROP_LEFTOVER RESET_INDEX KEEP_DEADLINE "
           "ZERO_EXPIRED ZERO_PENDING CURRENT_FRESH FUTURE_RELOCK EXPIRED_VOTES "
           "FROZEN_DENOM FORFEIT_EXIT OMIT_TAIL")


@dataclass
class Position:
    cash: int = 100*Q
    balance: int = 0
    unlock: int = 0
    pending: int = 0
    debt: int = 0
    received: int = 0

    def add(self, now, fresh):
        epoch = now // WEEK + int(fresh)
        self.unlock = (epoch+16)*WEEK
        self.balance += self.cash
        self.cash = 0

    def exit(self, now):
        if now < self.unlock or not self.balance:
            raise ValueError('no exp locks')
        self.cash += self.balance
        self.balance = 0
        self.unlock = 0


class Pool:
    def __init__(self, mut):
        self.a, self.b = Position(), Position()
        self.mut = mut
        self.rate = self.end = self.last = self.index = self.vault = 0

    def weight(self, pos, now):
        if self.mut == 'ZERO_EXPIRED' and pos.unlock <= now:
            return 0
        if self.mut == 'ZERO_PENDING' and pos.unlock > now + 16*WEEK:
            return 0
        return pos.balance

    def accrue(self, now, pos=None):
        stop = min(now,self.end)
        dt = stop-self.last
        total = self.weight(self.a,self.last)+self.weight(self.b,self.last)
        if self.mut == 'FROZEN_DENOM' and self.a.balance==0:
            total = 200*Q
        if total:
            self.index += dt*self.rate*Q//total
        if pos is not None:
            pos.pending += self.weight(pos,self.last)*(self.index-pos.debt)//Q
            pos.debt = self.index
        self.last = stop

    def fund(self, now, amount):
        if self.mut != 'RESET_INDEX':
            self.accrue(now)
        future = max(0,self.end-now)*self.rate
        if self.mut == 'DROP_LEFTOVER':
            future = 0
        self.rate = (future+amount)//WEEK
        if not self.end or self.mut != 'KEEP_DEADLINE':
            self.end = now+WEEK
        self.vault += amount
        self.last = now

    def collect(self, now, pos):
        self.accrue(now,pos)
        self.vault -= pos.pending
        pos.received += pos.pending
        pos.pending = 0


def exact(value, scale):
    n, rem = divmod(value,scale)
    if rem or n < 0:
        raise ValueError('ROLL_PRECISION')
    return n


def predict(w, mut=''):
    t, s = w
    if type(t) is not int or type(s) is not int or not (1 <= t <= 6 and 0 <= s < 32):
        raise ValueError('ROLL_DOMAIN')
    if mut and mut not in MUTANTS.split():
        raise ValueError('ROLL_MUTATION')
    mode, k = divmod(s,8)
    p = Pool(mut)
    a, b = p.a, p.b
    a.add(0,True)
    b.add(WEEK,True)
    start = a.unlock-WEEK
    due = a.unlock
    p.fund(start,98*U)
    if k:
        p.fund(start+t*DAY,14*k*U)
    veto = int(due-1 < a.unlock-int(mut == 'EARLY_EXIT'))
    if mode != 1:
        p.accrue(due,a)
        a.exit(due)
        if mut == 'FORFEIT_EXIT':
            a.pending = 0
        if mode == 2:
            a.add(due,mut == 'FUTURE_RELOCK')
        if mode == 3:
            p.accrue(due,a)
            a.add(due,mut != 'CURRENT_FRESH')
    p.collect(due,a)
    first = a.received
    expired = a.balance if due >= a.unlock else 0
    future = a.balance if a.unlock > due+16*WEEK else 0
    active = a.balance - future - (0 if mut == 'EXPIRED_VOTES' else expired)
    principal = [exact(x,Q) for x in (a.cash,a.balance,active,future,expired)]
    term = exact(max(0,a.unlock-due),WEEK)
    if mode == 1:
        p.accrue(p.end,a)
        a.exit(p.end)
    if mut != 'OMIT_TAIL':
        p.collect(p.end,a)
    p.collect(p.end,b)
    return [veto,exact(p.rate,TICK),exact(p.end-start,DAY),exact(first,U),
            *principal,term,exact(a.received-first,U),exact(a.received,U),
            exact(b.received,U),exact(a.cash,Q),exact(p.vault,U)]


def generated(seed, domain):
    """Four disjoint action classes. All 192 input pairs are mandatory."""
    groups = [[(t,k+8*m) for t in range(1,7) for k in range(8)] for m in range(4)]
    order = lambda x: sha256((str(seed)+':'+str(x[0])+':'+str(x[1])).encode()).digest()
    rows = [tuple(pair) for pair in domain['witness']]
    rows.extend(pair for group in groups for pair in sorted(group,key=order))
    return list(dict.fromkeys(rows)), [len(g) for g in groups]
