import Init
set_option autoImplicit false
namespace RecoveryOrder

def legal (h : Nat) : Prop := 13500 ≤ h ∧ h < 15900
def order (i : Nat) : Prop := i = 1 ∨ i = 2
def ratio (h c d : Nat) : Nat := (h + c) * 1000000000000000000 / d
def post (i h : Nat) : Nat :=
  if i = 1 then ratio h 7500 15000 else ratio h 3600 12000
def second (t icr debt capacity : Nat) : Nat :=
  if t < 1500000000000000000 ∧ 1100000000000000000 ≤ icr ∧ icr < t ∧ debt ≤ capacity
  then debt else 0
def offset (i h : Nat) : Nat :=
  if i = 1 then 3000 + second (post 1 h) 1250000000000000000 6000 8999
  else 6000 + second (post 2 h) 1200000000000000000 3000 5999

def unit : Nat := 1000000000000000000
def borrow (d : Nat) : Nat := (d - 200) * unit - (d - 200) * unit / 201
def composite (d : Nat) : Nat := borrow d + borrow d / 200 + 200 * unit
def cap (d : Nat) : Nat := d * unit * 1100000000000000000 / (100 * unit)
def gas (d : Nat) : Nat := cap d / 200
def pool (d : Nat) : Nat := cap d - gas d
def posted (d : Nat) : Nat := if d = 3000 then 36 else if d = 6000 then 75 else 111
def surplus (d : Nat) : Nat := posted d * unit - cap d
def perUnit (d : Nat) : Nat := pool d * unit / (12000 * unit)
def product (d : Nat) : Nat := unit - (d * unit * unit / (12000 * unit) + 1)
def remain (d : Nat) : Nat := 4000 * unit * product d / unit
def gain (d : Nat) : Nat := 4000 * unit * (perUnit d * unit) / unit / unit
def cutoff (d : Nat) : Nat := (40020 * unit - remain d + gain d - 1) / gain d
def minimum (i h : Nat) : Nat := cutoff (offset i h)
def hit (d p : Nat) : Prop := 40020 * unit ≤ remain d + gain d * p
def supported (d : Nat) : Prop := d = 3000 ∨ d = 6000 ∨ d = 9000
def safeExit (d : Nat) : Prop :=
  1000000000 ≤ product d ∧ 4000 * unit / 1000000000 ≤ remain d ∧
  remain d + unit ≤ (12000 - d) * unit ∧ gain d ≤ pool d ∧
  pool d + gas d + surplus d = posted d * unit

def admissible : Prop :=
  legal 14999 ∧ legal 15000 ∧ order 1 ∧ order 2 ∧
  composite 3000 = 3000 * unit ∧ composite 6000 = 6000 * unit ∧
  composite 9000 = 9000 * unit ∧ 12000 * unit ≤ borrow 3000 + borrow 6000 + borrow 9000 ∧
  9000 ≤ 11999 ∧ 1800 ≤ 3000 - 200 ∧
  150 * 36 * 2 ≥ 3 * 3000 ∧ 150 * 75 * 2 ≥ 3 * 6000 ∧ 150 * 135 * 2 ≥ 3 * 9000

def stable : Prop :=
  ∀ h : Nat, legal h → legal (h + 1) → minimum 1 h < minimum 2 h →
    minimum 1 (h + 1) ≤ minimum 2 (h + 1)
def flip (h : Nat) : Prop :=
  minimum 1 h < minimum 2 h ∧ minimum 2 (h + 1) < minimum 1 (h + 1)
def failure : Prop := ∃ h : Nat, legal h ∧ legal (h + 1) ∧ flip h
def robust (h : Nat) : Nat := if h < 14400 then 1189 else if h < 15000 then 1737 else 3383
def guarantee : Prop :=
  ∀ h p : Nat, legal h →
    (hit (offset 1 h) p ∧ hit (offset 2 h) p ↔ robust h ≤ p)
def necessary : Prop :=
  ∀ i h p q f : Nat, order i → legal h → q ≤ gain (offset i h) →
    20 * unit ≤ f → 40000 * unit + f ≤ remain (offset i h) + q * p → minimum i h ≤ p

def step (i h : Nat) : List Nat :=
  let initial := ratio h 11100 18000
  let postRate := post i h
  let d := offset i h
  let k := 1000000000
  let m := 1000000000000000
  [i, h, initial / k, initial % k, postRate / k, postRate % k,
   if postRate < 1500000000000000000 then 1 else 0,
   d, pool d / m, gas d / m, surplus d / m, 12000 - d, perUnit d,
   product d / k, product d % k, remain d / k, remain d % k, gain d / m, cutoff d]

end RecoveryOrder

namespace LRC
open RecoveryOrder

-- Ledger amounts are atoms. Only p is a whole LUSD/ETH quote.
def stock (d : Nat) : Nat := (18000 - d) * unit
def released (_d : Nat) : Nat := 0
def poolHeld (d : Nat) : Nat := (12000 - d) * unit - remain d
def gap (d f : Nat) : Nat := 40000 * unit + f - remain d
def up (a y : Nat) : Nat := (a - 1) / y + 1
def lots (d p f : Nat) : Nat := up (gap d f) p
def rate (d f : Nat) : Nat := up (gap d f) (gain d)
def pay (fixed : Bool) (d p f : Nat) : Nat :=
  if fixed = true then lots d p f * p else gap d f
def outside (fixed : Bool) (d p f : Nat) (r : Nat → Nat) : Nat :=
  remain d + pay fixed d p f + r d - stock d

-- One prefunded sale after withdrawal. No reuse of the observer's balance.
def trade (fixed : Bool) (d p z b x f : Nat) (r : Nat → Nat) : Prop :=
  ∃ q s : Nat, q ≤ gain d ∧ q ≤ z ∧ s ≤ q * p ∧ (fixed = true → s = q * p) ∧
    s ≤ b ∧ remain d + s + r d ≤ stock d + x ∧ 40000 * unit + f ≤ remain d + s
def both (fixed : Bool) (h p z b x f : Nat) (r : Nat → Nat) : Prop :=
  trade fixed (offset 1 h) p z b x f r ∧ trade fixed (offset 2 h) p z b x f r
def full (h f : Nat) : Nat := max (rate (offset 1 h) f) (rate (offset 2 h) f)
def cash (h f : Nat) : Nat := max (gap (offset 1 h) f) (gap (offset 2 h) f)
def price (h z f : Nat) : Nat := max (full h f) (up (cash h f) z)
def depth (h p f : Nat) : Nat := up (cash h f) p
def buyer (fixed : Bool) (h p f : Nat) : Nat :=
  max (pay fixed (offset 1 h) p f) (pay fixed (offset 2 h) p f)
def inflow (fixed : Bool) (h p f : Nat) (r : Nat → Nat) : Nat :=
  max (outside fixed (offset 1 h) p f r) (outside fixed (offset 2 h) p f r)

def frontier : Prop :=
  ∀ (k : Bool) (h p z b x f : Nat) (r : Nat → Nat), legal h →
    (both k h p z b x f r ↔ 0 < z ∧ price h z f ≤ p ∧ buyer k h p f ≤ b ∧ inflow k h p f r ≤ x)
def inverse : Prop :=
  ∀ (k : Bool) (h p z b x f : Nat) (r : Nat → Nat), legal h →
    (both k h p z b x f r ↔ 0 < p ∧ full h f ≤ p ∧ depth h p f ≤ z ∧
      buyer k h p f ≤ b ∧ inflow k h p f r ≤ x)
def attained : Prop :=
  ∀ (h z f : Nat) (r : Nat → Nat), legal h → 0 < z →
    both true h (price h z f) z (buyer true h (price h z f) f) (inflow true h (price h z f) f r) f r
def closed : Prop :=
  ∀ (k : Bool) (i h p z b f : Nat) (r : Nat → Nat), order i → legal h →
    ¬ trade k (offset i h) p z b 0 f r
def bands : Prop :=
  ∀ h p f : Nat, legal h →
    buyer false h p f = (if h < 15000 then 39000 else 38000) * unit + f + 4000 ∧
    inflow false h p f released = (if h < 15000 then 31000 else 28000) * unit + f ∧
    inflow false h p f poolHeld = (if h < 15000 then 33000 else 32000) * unit + f + 4000
def rounding : Prop :=
  ∀ (h p f : Nat) (r : Nat → Nat), legal h → 0 < p →
    buyer false h p f ≤ buyer true h p f ∧ buyer true h p f < buyer false h p f + p ∧
    inflow false h p f r ≤ inflow true h p f r ∧ inflow true h p f r < inflow false h p f r + p
def limitingOrder : Prop :=
  ∀ h f : Nat, legal h →
    full h f = rate (if h < 14400 then 9000 else if h < 15000 then 6000 else 3000) f ∧
    cash h f = (if h < 15000 then 39000 else 38000) * unit + f + 4000 ∧
    full h (20 * unit) = robust h
def reversal : Prop :=
  ∀ z : Nat, 0 < z →
    (price 15000 z (20 * unit) < price 14999 z (20 * unit) ↔ 3383 * z < 39020 * unit + 4000) ∧
    (price 14999 z (20 * unit) < price 15000 z (20 * unit) ↔ 39020 * unit + 4000 ≤ 3382 * z)
def examples : Prop :=
  price 14999 (10 * unit) (20 * unit) = 3903 ∧ price 15000 (10 * unit) (20 * unit) = 3803 ∧
  price 14999 (30 * unit) (20 * unit) = 1737 ∧ price 15000 (30 * unit) (20 * unit) = 3383 ∧
  both true 14999 4000 (10 * unit) (39020 * unit + 4000) (33020 * unit + 4000) (20 * unit) poolHeld ∧
  both false 14999 4096 (10 * unit) (39020 * unit + 4000) (33020 * unit + 4000) (20 * unit) poolHeld ∧
  ¬ both true 14999 4096 (10 * unit) (39020 * unit + 4000) (33020 * unit + 4000) (20 * unit) poolHeld ∧
  buyer true 14999 4096 (20 * unit) = 39020 * unit + 4096 ∧
  inflow true 14999 4096 (20 * unit) poolHeld = 33020 * unit + 4096

end LRC

def RecoveryOrder.exitFloor : Prop :=
  LRC.frontier ∧ LRC.inverse ∧ LRC.attained ∧ LRC.closed ∧ LRC.bands ∧ LRC.rounding ∧
  LRC.limitingOrder ∧ LRC.reversal ∧ LRC.examples
def RecoveryOrder.exitFloorFailure : Prop := ¬ RecoveryOrder.exitFloor
