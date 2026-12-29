import Init
set_option autoImplicit false
namespace Vesting

def legal (t z : Nat) : Prop :=
  1 ≤ t ∧ t ≤ 50 ∧ z ≤ 100 ∧ (z = 0 ∨ t ≤ z)

def pairHeld (z : Nat) : Nat := 10 * (100 - z)
def freePair (z : Nat) : Nat := 1000 - pairHeld z
def feasible (r t z : Nat) : Prop := legal t z ∧ 10 * r ≤ freePair z

def early (t : Nat) : Nat := 100 * t
def depositedBase (z : Nat) : Nat := 100 - z
def late (t z : Nat) : Nat := depositedBase z * (100 - t)
def paid (t z : Nat) : Nat := early t + late t z
def bestTime (r : Nat) : Nat := if r ≤ 50 then r else 50
def upper (r : Nat) : Nat := 10000 - r * (100 - bestTime r)
def reaches (r : Nat) : Prop :=
  feasible r (bestTime r) r ∧ paid (bestTime r) r = upper r

def frontier : Prop :=
  ∀ r : Nat, 1 ≤ r → r ≤ 100 →
    (∀ t z : Nat, feasible r t z → paid t z ≤ upper r) ∧ reaches r

def failure : Prop :=
  ∃ r : Nat, 1 ≤ r ∧ r ≤ 100 ∧
    ((∃ t z : Nat, feasible r t z ∧ upper r < paid t z) ∨ ¬ reaches r)

def value : Prop :=
  ∀ t z n p d : Nat, feasible 50 t z → n ≤ paid t z → 2 ≤ d →
    (900 + d) * 1000000 ≤ n * p → 120267 ≤ p

def step (t z : Nat) : List Nat :=
  if 0 < z ∧ z < t then
    [1,0,10000,10000,0,0,1000,0,0,10000,10000,0,1000]
  else
    let base := 100 * depositedBase z
    let c := if z = 0 then early t else 0
    let wallet := if z = 0 then 0 else 100 * (z - t)
    [0,early t,base,base-c,c,c,pairHeld z,freePair z,wallet,
     late t z,paid t z,10000-paid t z,1000]

def admissible : Prop :=
  legal 50 0 ∧ feasible 1 1 1 ∧ feasible 50 50 50 ∧ feasible 100 50 100 ∧
  ¬ feasible 1 50 0 ∧ ¬ legal 50 49 ∧
  step 50 49 = [1,0,10000,10000,0,0,1000,0,0,10000,10000,0,1000]

end Vesting

namespace Vesting

def grid (r h : Nat) : Prop := 1 ≤ r ∧ r ≤ 100 ∧ 1 ≤ h ∧ h ≤ 50
def plan (r h t z : Nat) : Prop := feasible r t z ∧ t ≤ h

def available (t z lag : Nat) : Nat :=
  if lag = 0 then paid t z else
  if 315360 * t + lag ≤ 31536000 then early t else 0

def lastSlot (h lag : Nat) : Nat := min h ((31536000 - lag) / 315360)
def pickTime (r h lag : Nat) : Nat :=
  if lag = 0 then min h r else max 1 (lastSlot h lag)
def pickSize (r h lag : Nat) : Nat := max r (pickTime r h lag)
def cap (r h lag : Nat) : Nat :=
  if lag = 0 then 10000 - r * (100 - min h r) else 100 * lastSlot h lag
def quantity (r h lag d : Nat) : Nat := min d (cap r h lag)

def need (c k u f : Nat) : Nat := 100000 * c + 9 * k + (k - u) + f
def cashAt (r h lag c k u f d p t z n s : Nat) : Prop :=
  plan r h t z ∧ n ≤ available t z lag ∧ n ≤ d ∧ s ≤ n * p ∧
  10 * (10000 * c + k) + f ≤ u + s

def cashEntry : Prop :=
  admissible ∧ grid 25 50 ∧ 0 < (10000 : Nat) ∧ (100000000 : Nat) ≤ 100000000 ∧
  0 < (2000000 : Nat) ∧
  cashAt 25 50 0 10000 100000000 100000000 2000000 10000 234093 25 25 8125 1902005625 ∧
  cashAt 25 50 1 10000 100000000 100000000 2000000 10000 380400 50 50 5000 1902000000

def selected (r h lag : Nat) : Prop :=
  plan r h (pickTime r h lag) (pickSize r h lag) ∧
  available (pickTime r h lag) (pickSize r h lag) lag = cap r h lag

def required (r h lag c k u f d p n s : Nat) : Prop :=
  n ≤ quantity r h lag d ∧ need c k u f ≤ s ∧ 10 * c < p ∧ 0 < n ∧
  (need c k u f - 1) / n + 1 ≤ p ∧ (need c k u f - 1) / p + 1 ≤ n

def cashResult (r h lag c k u f d p : Nat) : Prop :=
  (∀ t z : Nat, plan r h t z → available t z lag ≤ cap r h lag) ∧
  selected r h lag ∧
  (∀ t z n s : Nat, cashAt r h lag c k u f d p t z n s →
    required r h lag c k u f d p n s) ∧
  ((∃ t z n s : Nat, cashAt r h lag c k u f d p t z n s) ↔
    0 < quantity r h lag d ∧ (need c k u f - 1) / quantity r h lag d + 1 ≤ p)

def cashLaw : Prop :=
  ∀ r h lag c k u f d p : Nat, grid r h → 0 < c → u ≤ k → 0 < f →
    cashResult r h lag c k u f d p

def cashFailure : Prop :=
  ∃ r h lag c k u f d p : Nat, grid r h ∧ 0 < c ∧ u ≤ k ∧ 0 < f ∧
    ¬ cashResult r h lag c k u f d p

end Vesting
