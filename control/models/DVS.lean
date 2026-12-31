import Init
set_option autoImplicit false
namespace ReportPair

def legal (m x : Nat) : Prop := m < 16 ∧ x ≤ 25000
def instant (k : Nat) : Nat :=
  if k = 0 then 259200 else if k = 1 then 259201 else if k = 2 then 518400 else 518401
def provider (k : Nat) : Nat :=
  if instant k ≤ 259200 then 0 else if instant k ≤ 518400 then 1 else 2
def resolve (k x bend : Nat) : Nat :=
  if instant k ≤ 259200 then x else if instant k ≤ 518400 then x else bend
def high (m x : Nat) := resolve (m / 4) x 19000
def low (m x : Nat) := resolve (m % 4) x 6000
def up (x : Nat) : Nat := (x - 15000) - (x - 20000)
def down (x : Nat) : Nat := (10000 - x) - (5000 - x)
def payout (z : Nat) : Nat := 100 * (997 * z / 5)
def longH (x : Nat) := payout (up x)
def shortH (x : Nat) := payout (5000 - up x)
def shortL (x : Nat) := payout (down x)
def longL (x : Nat) := payout (5000 - down x)
def buyer (m x : Nat) := longH (high m x) + shortL (low m x)
def due (k recipient : Nat) : Nat := if provider k = recipient then 50000 else 0
def claim (m recipient : Nat) := due (m / 4) recipient + due (m % 4) recipient

def sender (k : Nat) : Nat :=
  if k = 0 then 4097 else if k = 3 then 4099 else 4098

def accepts (t actor x bend y recipient : Nat) : Prop :=
  (t ≤ 259200 ∧ actor = 4097 ∧ y = x ∧ recipient = 0) ∨
  (259200 < t ∧ t ≤ 518400 ∧ actor = 4098 ∧ y = x ∧ recipient = 1) ∨
  (518400 < t ∧ y = bend ∧ recipient = 2)

def settleHigh (s s' k x a u : Nat) : Prop :=
  (s = 0 ∨ s = 2) ∧ s' = s + 1 ∧ accepts (instant k) (sender k) x 19000 a u
def settleLow (s s' k x b v : Nat) : Prop :=
  (s = 0 ∨ s = 1) ∧ s' = s + 2 ∧ accepts (instant k) (sender k) x 6000 b v

def joint (m x a b u v : Nat) : Prop :=
  legal m x ∧
    ((instant (m / 4) ≤ instant (m % 4) ∧ instant (m % 4) < 518402 ∧
       settleHigh 0 1 (m / 4) x a u ∧ settleLow 1 3 (m % 4) x b v) ∨
     (instant (m % 4) < instant (m / 4) ∧ instant (m / 4) < 518402 ∧
       settleLow 0 2 (m % 4) x b v ∧ settleHigh 2 3 (m / 4) x a u))

def compatible (x a b : Nat) : Prop :=
  (a = x ∧ b = x) ∨ (a = 19000 ∧ b = x) ∨
  (a = x ∧ b = 6000) ∨ (a = 19000 ∧ b = 6000)
def coupled (m : Nat) : Prop := m / 4 = 3 ↔ m % 4 = 3

def admissible : Prop :=
  legal 15 12500 ∧ legal 0 12500 ∧ 15000 < 19000 ∧ 19000 < 20000 ∧
  5000 < 6000 ∧ 6000 < 10000 ∧ 800000 ≤ 1000000 ∧ 200000 ≤ 1000000 ∧
  6 ≤ 18 ∧ payout 5000 = 99700000 ∧
  100000000000000 ≤ 500000000000000 ∧ 2500000000000000 ≤ 15000000000000000 ∧
  100000000 * 2500000000000000 / 1000000000000000000 = 250000 ∧
  100000000 * 500000000000000 / 1000000000000000000 = 50000 ∧
  3 * 86400 = 259200 ∧ 259200 + 259200 = 518400 ∧
  provider 0 = 0 ∧ provider 1 = 1 ∧ provider 2 = 1 ∧ provider 3 = 2 ∧
  joint 0 12500 12500 12500 0 0 ∧ joint 15 12500 19000 6000 2 2 ∧
  joint 12 6477 19000 6477 2 0 ∧ joint 11 18523 18523 6000 1 2
def preserved : Prop :=
  ∀ m x : Nat, legal m x → buyer m x ≤ 99700000
def failure : Prop :=
  ∃ m x : Nat, legal m x ∧ 99700000 < buyer m x
def covered (m x : Nat) : Prop :=
  99699900 ≤ longH (high m x) + shortH (high m x) ∧
  longH (high m x) + shortH (high m x) ≤ 99700000 ∧
  99699900 ≤ shortL (low m x) + longL (low m x) ∧
  shortL (low m x) + longL (low m x) ≤ 99700000
def bound (m : Nat) : Nat :=
  if m / 4 = 3 then (if m % 4 = 3 then 159520000 else 179460000)
  else (if m % 4 = 3 then 179460000 else 99700000)
def peak (m : Nat) : Nat := if m / 4 = 3 then 0 else 20000
def budget : Prop :=
  ∀ m c : Nat, m < 16 → 0 < c →
    ((∃ x : Nat, legal m x ∧ 10 * c ≤ buyer m x) ↔ c ≤ bound m / 10)
def downside (m : Nat) : Nat :=
  (if m / 4 = 3 then 79760000 else 0) + (if m % 4 = 3 then 79760000 else 0)
def guarantee : Prop :=
  ∀ m c : Nat, m < 16 → 0 < c →
    ((∀ x : Nat, legal m x → 10 * c ≤ buyer m x) ↔ c ≤ downside m / 10)
def atFifteen : Prop :=
  ∀ m x : Nat, legal m x →
    (150000000 ≤ buyer m x ↔
      (m / 4 = 3 ∧ m % 4 = 3) ∨ (m / 4 = 3 ∧ x ≤ 6477) ∨
      (m % 4 = 3 ∧ 18523 ≤ x))

def residual (z : Nat) : Nat := 99700000 - (payout z + payout (5000 - z))
def other (m x : Nat) := shortH (high m x) + longL (low m x)
def waterfall (m x : Nat) : Prop :=
  buyer m x + other m x + residual (up (high m x)) + residual (down (low m x)) +
    (500000 + claim m 2 + claim m 0 + claim m 1) = 200000000
def capital : Prop :=
  ∀ c : Nat, 0 < c →
    ((∃ m x : Nat, legal m x ∧ 10 * c ≤ buyer m x) ↔ c ≤ 17946000) ∧
    ((∃ m x : Nat, legal m x ∧ coupled m ∧ 10 * c ≤ buyer m x) ↔ c ≤ 15952000) ∧
    (∃ m x : Nat, legal m x ∧ buyer m x < 10 * c)

def step (m x : Nat) : List Nat :=
  let a := high m x
  let b := low m x
  let joint := buyer m x
  [m, x, instant (m / 4), instant (m % 4), provider (m / 4), provider (m % 4),
   a, b, longH a, shortH a, longL b, shortL b,
   99700000 - (longH a + shortH a), 99700000 - (longL b + shortL b),
   500000 + claim m 2, claim m 0, claim m 1, joint,
   if 150000000 ≤ joint then 1 else 0, joint / 10]

end ReportPair
