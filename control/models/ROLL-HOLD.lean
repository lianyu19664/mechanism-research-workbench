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

namespace Rollover

def waitCost (t k m c : Nat) : Nat :=
  if m = 0 then 0 else (finish t k - 7) * c

def feasible (t k m q p c u : Nat) : Prop :=
  m ≤ 1 ∧ q + waitCost t k m c ≤ amount t k m * p ∧ q + waitCost t k m c ≤ u*p

def cash (t k m g f p c u : Nat) : Prop :=
  m ≤ 1 ∧ ∃ n : Nat, n ≤ amount t k m ∧ n ≤ u ∧
    (g+1)*1000000 + f + waitCost t k m c ≤ 1000000 + n*p

def adaptive (q p c u : Nat) : Prop :=
  ∃ act : Nat → Nat → Nat, ∀ t k : Nat, grid t k → feasible t k (act t k) q p c u

def constantMode (q p c u : Nat) : Prop :=
  ∃ m : Nat, ∀ t k : Nat, grid t k → feasible t k m q p c u

def pick (t k p c u : Nat) : Nat :=
  if first t k*p + (finish t k - 7)*c < amount t k 1*p ∧
     first t k*p + (finish t k - 7)*c < u*p then 1 else 0

def alternatives (t k q p c u : Nat) : Prop :=
  (q ≤ first t k*p ∧ q ≤ u*p) ∨
  (q + (finish t k - 7)*c ≤ amount t k 1*p ∧ q + (finish t k - 7)*c ≤ u*p)

def tests (q p c u : Nat) : Prop :=
  q ≤ 49*p ∧ q ≤ u*p ∧
  (q ≤ 40*p ∨ (q + 4*c ≤ 56*p ∧ q + 4*c ≤ u*p)) ∧
  (q ≤ 41*p ∨ (q + 5*c ≤ 56*p ∧ q + 5*c ≤ u*p)) ∧
  (q ≤ 44*p ∨ (q + 6*c ≤ 56*p ∧ q + 6*c ≤ u*p))

def daysNeeded (q p : Nat) : Nat :=
  if q ≤ 40*p then 0 else if q ≤ 41*p then 4 else if q ≤ 44*p then 5 else 6

def frontier (q p c u : Nat) : Prop :=
  q ≤ 49*p ∧ q + daysNeeded q p * c ≤ 56*p ∧ q + daysNeeded q p * c ≤ u*p

def fixedFrontier (q p c u : Nat) : Prop :=
  (q ≤ 40*p ∧ q ≤ u*p) ∨ (q ≤ 49*p ∧ q+6*c ≤ 56*p ∧ q+6*c ≤ u*p)

def holdAt (q p c u : Nat) : Prop :=
  (adaptive q p c u ↔ frontier q p c u) ∧
  (constantMode q p c u ↔ fixedFrontier q p c u) ∧
  (frontier q p c u → ∀ t k : Nat, grid t k → feasible t k (pick t k p c u) q p c u)

def holdLaw : Prop := ∀ q p c u : Nat, holdAt q p c u

def holdFailure : Prop := ∃ q p c u : Nat, ¬ holdAt q p c u

def holdAdmissible : Prop :=
  admissible ∧ first 4 1 < first 4 0 ∧ grid 5 1 ∧ grid 6 1 ∧
  first 5 1 = 41 ∧ amount 5 1 1 = 56 ∧ first 6 1 = 44 ∧ amount 6 1 1 = 56 ∧
  principal 0 = 100 ∧ principal 1 = 100 ∧ principal 2 = 0 ∧ principal 3 = 0 ∧
  pick 5 1 210000 2000 43 = 1 ∧ pick 6 1 210000 2000 43 = 0 ∧
  pick 4 0 210000 2000 43 = 0 ∧
  9020000 + 5*2000 = 43*210000 ∧ 43*210000 < 9020000 + 6*2000

end Rollover
