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

namespace Yearn
def pays (q o t : Nat) : Prop :=
  (step q o).headD 4 = 0 ∧ t ≤ ((step q o).drop 2).headD 0
def robust (c t : Nat) : Prop :=
  ∃ q : Nat, q ≤ c ∧ pays q 0 t ∧ pays q 1 t
def selectable (c t : Nat) : Prop :=
  ∃ q : Nat, q ≤ c ∧ (pays q 0 t ∨ pays q 1 t)
def robustCash (c : Nat) : Nat :=
  if c ≤ 200 then c * 1000000 else
  if c ≤ 400 then c * 900000 + 20000000 else
  if c < 2000 then 380000000 else
  if c ≤ 2200 then c * 1000000 - 100000000 else 2100000000
def choiceCash (c : Nat) : Nat :=
  if c ≤ 1200 then c * 1000000 else
  if c ≤ 2200 then c * 900000 + 120000000 else 2100000000
def robustShares (t : Nat) : Nat :=
  if t ≤ 200000000 then (t + 999999) / 1000000 else
  if t ≤ 380000000 then (t - 20000000 + 899999) / 900000 else
  if t ≤ 1900000000 then 2000 else (t + 100000000 + 999999) / 1000000
def choiceShares (t : Nat) : Nat :=
  if t ≤ 1200000000 then (t + 999999) / 1000000 else
  (t - 120000000 + 899999) / 900000
def robustGap (c t : Nat) : Nat := t - robustCash c
def choiceGap (c t : Nat) : Nat := t - choiceCash c
def frontier (c t : Nat) : Prop :=
  (robust c t ↔ t ≤ robustCash c) ∧
  (selectable c t ↔ t ≤ choiceCash c) ∧
  (robust c t ↔ t ≤ 2100000000 ∧ robustShares t ≤ c) ∧
  (selectable c t ↔ t ≤ 2100000000 ∧ choiceShares t ≤ c) ∧
  (robustCash c ≤ choiceCash c ∧
    choiceCash c ≤ robustCash c + 1539100000 ∧
    (choiceCash c = robustCash c + 1539100000 ↔ c = 1999)) ∧
  (t ≤ 2100000000 →
    choiceShares t ≤ robustShares t ∧
    robustShares t ≤ choiceShares t + 1619 ∧
    (robustShares t = choiceShares t + 1619 ↔ 380000000 < t ∧ t ≤ 381000000)) ∧
  (∀ d : Nat,
    ((t ≤ d ∨ robust c (t - d)) ↔ robustGap c t ≤ d) ∧
    ((t ≤ d ∨ selectable c (t - d)) ↔ choiceGap c t ≤ d)) ∧
  (choiceGap c t ≤ robustGap c t ∧
    robustGap c t ≤ choiceGap c t + 1539100000 ∧
    (robustGap c t = choiceGap c t + 1539100000 ↔ c = 1999 ∧ 1919100000 ≤ t))
def capitalLaw : Prop := ∀ c t : Nat, 0 < t → frontier c t
def capitalFailure : Prop := ∃ c t : Nat, 0 < t ∧ ¬ frontier c t
end Yearn
