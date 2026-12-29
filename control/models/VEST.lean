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
