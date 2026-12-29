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
