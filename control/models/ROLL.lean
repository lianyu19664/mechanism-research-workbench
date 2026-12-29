import Init
set_option autoImplicit false
namespace Rollover

def grid (t k : Nat) : Prop := 1 ≤ t ∧ t ≤ 6 ∧ k ≤ 7
def rate (t k : Nat) : Nat := if k = 0 then 7 else 7 - t + k
def first (t k : Nat) : Nat := 7*t + (7-t)*rate t k
def tail (t k : Nat) : Nat := if k = 0 then 0 else t * rate t k
def amount (t k m : Nat) : Nat := first t k + (if m = 0 then 0 else tail t k)
def finish (t k : Nat) : Nat := if k = 0 then 7 else t+7
def votes (m : Nat) : Nat := if m = 2 then 100 else 0
def principal (m : Nat) : Nat := if m ≤ 1 then 100 else 0
def term (m : Nat) : Nat := if m = 2 then 16 else if m = 3 then 17 else 0
def canExit (seconds : Nat) : Bool := decide (604800 ≤ seconds)
def noDrop : Prop :=
  ∀ t k : Nat, grid t k → 0 < k → first t 0 ≤ first t k
def failure : Prop :=
  ∃ t k : Nat, grid t k ∧ 0 < k ∧ first t k < first t 0
def direction (t k : Nat) : Prop :=
  (first t k < 49 ↔ k < t) ∧ (first t k = 49 ↔ k = t) ∧ (49 < first t k ↔ t < k)
def band : Prop :=
  (∀ t k : Nat, grid t k → 0 < k →
    40 ≤ first t k ∧ first t k ≤ 85 ∧ direction t k) ∧
  (grid 4 1 ∧ first 4 1 = 40) ∧ (grid 1 7 ∧ first 1 7 = 85)
def carry : Prop :=
  (∀ t k m : Nat, grid t k → 1 ≤ m → m ≤ 3 →
    amount t k m = 49 + 7*k ∧ amount t k m ≤ 98) ∧
  principal 1 = 100 ∧ votes 1 = 0 ∧ principal 2 = 0 ∧ votes 2 = 100 ∧
  term 2 = 16 ∧ term 3 = 17 ∧ amount 1 7 1 = 98
def value : Prop :=
  ∀ t k n p d : Nat, grid t k → 0 < k → n ≤ first t k → 2 ≤ d →
    (900+d)*10000 ≤ n*p → 106118 ≤ p
def guarantees : Prop :=
  (∀ p : Nat, (∀ t k : Nat, grid t k → 0 < k → 9020000 ≤ first t k * p) ↔ 225500 ≤ p) ∧
  (∀ p : Nat, (∀ t k : Nat, grid t k → 0 < k → 9020000 ≤ amount t k 1 * p) ↔ 161072 ≤ p)
def step (t s : Nat) : List Nat :=
  let k := s % 8
  let m := s / 8
  let a := amount t k m
  let x := first t k
  [if canExit 604799 then 0 else 1,2*rate t k,finish t k,x,
   if m = 0 then 100 else 0,if m = 0 then 0 else 100,votes m,
   if m = 3 then 100 else 0,if m = 1 then 100 else 0,term m,
   a-x,a,98+14*k-a,principal m,0]
def admissible : Prop :=
  canExit 604799 = false ∧ canExit 604800 = true ∧ grid 4 0 ∧ grid 4 1 ∧
  grid 4 4 ∧ grid 4 5 ∧ grid 1 7 ∧ ¬ grid 7 1 ∧ ¬ grid 4 8

end Rollover
