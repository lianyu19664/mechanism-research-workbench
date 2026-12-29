import Init
set_option autoImplicit false
namespace Yearn
def legal (q : Nat) : Prop := 0 < q ∧ q ≤ 2200
def front (q : Nat) : Nat := if q ≤ 1200 then q - 200 else 1000
def exposure (q o : Nat) : Nat := if o = 0 then front q else q - 1200
def sound (q o : Nat) : Nat := if o = 0 then q - 1200 else front q
def rawLoss (s : Nat) : Nat :=
  let need := s * 1000000
  let num := need * 900000000
  let base := need - num / 1000000000
  if num % 1000000000 ≠ 0 ∧ base < need then base + 1 else base
def budget (q : Nat) : Nat := q * 1000000 * 500 / 10000
def clears (q o : Nat) : Prop := legal q ∧ rawLoss (exposure q o) ≤ budget q
instance (q o : Nat) : Decidable (clears q o) := by
  unfold clears legal
  infer_instance
def due (q o : Nat) : Nat := q * 1000000 - rawLoss (exposure q o)
def step (q o : Nat) : List Nat :=
  if q = 0 then [2,0,0,200000000,1000000000,1000000000] else
  if 2200 < q then [3,0,0,200000000,1000000000,1000000000] else
  if clears q o then
    [0,q * 1000000,due q o,(200 - q) * 1000000,
      (1000 - exposure q o) * 1000000,(1000 - sound q o) * 1000000]
  else [1,0,0,200000000,1000000000,1000000000]
def downward : Prop := ∀ x y : Nat, legal x → legal y → x < y → clears y 0 → clears x 0
def failure : Prop := ∃ x y : Nat, legal x ∧ legal y ∧ x < y ∧ clears y 0 ∧ ¬ clears x 0
def best (cap value : Nat) : Prop :=
  (∃ q : Nat, q ≤ cap ∧ clears q 0 ∧ due q 0 = value) ∧
  ∀ q : Nat, q ≤ cap → clears q 0 → due q 0 ≤ value
def funds (q o : Nat) : Prop := clears q o ∧ 1000000000 ≤ due q o
def admissible : Prop :=
  200000000 + 1000000000 + 1000000000 = 2200000000 ∧
  step 400 0 = [0,400000000,380000000,0,800000000,1000000000] ∧
  step 1999 0 = [1,0,0,200000000,1000000000,1000000000] ∧
  step 2000 0 = [0,2000000000,1900000000,0,0,200000000] ∧
  step 1000 1 = [0,1000000000,1000000000,0,1000000000,200000000]
end Yearn
