import Init
set_option autoImplicit false
namespace Checkpoint
def window (n : Nat) : Prop := n ≤ 10000
def domain (n m : Nat) : Prop := window n ∧ m ≤ 1
def base : Nat := 1000000000000000000
def principal : Nat := 1000000000000
def util (debt reserve : Nat) := debt * base / (250000000000 + debt - reserve)
def rate (debt reserve : Nat) : Nat :=
  let b := 42048000000000000 / 2102400
  let slope := 210240000000000000 / 2102400
  let jump := 16819200000000000000 / 2102400
  let u := util debt reserve
  let kink := 800000000000000000
  if u ≤ kink then u * slope / base + b else
    (u - kink) * jump / base + (kink * slope / base + b)
def addInterest (p r t : Nat) := p * (r * t) / base
def cut (amount : Nat) := amount * 250000000000000000 / base
def firstRate := rate principal 0
def midInterest := addInterest principal firstRate 400000
def midDebt := principal + midInterest
def midIndex := base + addInterest base firstRate 400000
def midReserve := cut midInterest
def nextRate := rate midDebt midReserve
def preRate (m : Nat) := if m = 0 then firstRate else nextRate
def aggregate (n m : Nat) :=
  if m = 0 then principal + addInterest principal firstRate (400000 + 100 * n)
  else midDebt + addInterest midDebt nextRate (100 * n)
def indexValue (n m : Nat) :=
  if m = 0 then base + addInterest base firstRate (400000 + 100 * n)
  else midIndex + addInterest midIndex nextRate (100 * n)
def account (n m : Nat) := principal * indexValue n m / base
def reservesRaw (n m : Nat) :=
  if m = 0 then cut (aggregate n m - principal)
  else midReserve + cut (aggregate n m - midDebt)
def due (n m : Nat) := if m = 0 then 10400000 + 100 * n else 10400000 + 208 * n
def reserve (n m : Nat) := if m = 0 then 100000 + 25 * n else 100000 + 52 * n
def budget : Nat := 11000000
def need (n m : Nat) := due n m - budget
def clears (n m : Nat) : Prop := due n m ≤ budget
def step (n m : Nat) : List Nat :=
  let d := due n m
  let rateUnit := preRate m / 100000000000
  if d ≤ budget then [rateUnit,d,reserve n m,0,d,0,0,budget - d]
  else [rateUnit,d,reserve n m,1,0,d,need n m,0]
def preserved : Prop := ∀ n : Nat, window n → clears n 0 → clears n 1
def failure : Prop := ∃ n : Nat, window n ∧ clears n 0 ∧ ¬ clears n 1
def robust (n c : Nat) : Prop :=
  ∀ m : Nat, m ≤ 1 → account n m ≤ budget * 100000 + c
def admissible : Prop :=
  domain 6000 0 ∧ domain 6000 1 ∧ 1000000000000 + 250000000000 = 1250000000000 ∧
  1000000000000 + 100000000000 = budget * 100000 ∧
  util principal 0 = 800000000000000000 ∧ firstRate = 100000000000 ∧
  midDebt = 1040000000000 ∧ midReserve = 10000000000 ∧ midIndex = 1040000000000000000 ∧
  util midDebt midReserve = 812500000000000000 ∧ nextRate = 200000000000 ∧
  firstRate ≤ 5000000000000 ∧ nextRate ≤ 5000000000000 ∧
  step 6000 0 = [1,11000000,250000,0,11000000,0,0,0] ∧
  step 6000 1 = [2,11648000,412000,1,0,11648000,648000,0]
end Checkpoint
