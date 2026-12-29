import Init
set_option autoImplicit false
namespace RewardRenewal

-- Two fixed shares 3:5 until the original finish. B alone stays to expiry.
def legal (t u : Nat) : Prop := 1 ≤ t ∧ t < 7200 ∧ 1 ≤ u ∧ u ≤ 72000
def rate (t u : Nat) := (8 * (7200 - t) + u) / 7200
def span (t u : Nat) := rate t u * (7200 - t)
def paidA (t u : Nat) := 3 * t + 3 * span t u / 8
def midB (t u : Nat) := 5 * t + 5 * span t u / 8
def paidB (t u : Nat) := midB t u + rate t u * t
def unspent (t u : Nat) := 57600 + u - (paidA t u + paidB t u)
def divisionDust (t u : Nat) := (8 * (7200 - t) + u) % 7200
def safe : Prop := ∀ t u : Nat, legal t u → 21600 ≤ paidA t u
def failure : Prop := ∃ t u : Nat, legal t u ∧ paidA t u < 21600
def secure (u : Nat) : Prop := ∀ t : Nat, legal t u → 21600 ≤ paidA t u
def tenfold (price cost : Nat) : Prop :=
  ∀ t u : Nat, legal t u →
    (10 * 3000 + cost) * 10000 ≤ 3000 * 10000 + paidA t u * price
def admissible : Prop :=
  legal 2701 7 ∧ legal 3601 1 ∧ legal 7199 57592 ∧
  57600 / 7200 = 8 ∧ 1000000000000000000 % 8 = 0 ∧
  1000000000000000000 % 5 = 0 ∧
  rate 2701 7 = 4 ∧ rate 3601 1 = 3 ∧ rate 7199 57592 = 8
def step (t u : Nat) : List Nat :=
  [21600,36000,0,57600+u,t,rate t u,7200+t,paidA t u,midB t u,
   3,paidA t u,57600+u-paidA t u,5,1,paidB t u,5,paidB t u,unspent t u,0,0]
end RewardRenewal
