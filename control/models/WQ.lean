import Init
set_option autoImplicit false
namespace Withdrawal

-- WQ03 v2.0.0. Each request fixes 100 shares. A rate k/1000 gives k tenths of an ETH.
def tenth : Nat := 100000000000000000
def shares : Nat := 100 * 1000000000000000000
def base : Nat := 1000000000000000000000000000
def milli : Nat := 1000000000000000000000000
def checkpoint : Nat := 1001 * milli
def debtWei : Nat := 200150000000000000000
def grossWei (k : Nat) : Nat := k * tenth
def rate (nominal quantity : Nat) : Nat := nominal * base / quantity
def batchWei (nominal quantity : Nat) : Nat :=
  if checkpoint < rate nominal quantity then quantity * checkpoint / base else nominal
def claimWei (k : Nat) : Nat := batchWei (grossWei k) shares

-- Project finalized unclaimed rights onto the exact 0.1 ETH grid.
def clip (k : Nat) : Nat := min k 1001
def total (a b : Nat) : Nat := clip a + clip b
def sufficient (a b : Nat) : Prop := 2002 ≤ total a b
def merged (a b : Nat) : Nat := min (a + b) 2002
def below (a b : Nat) : Nat := (1001 - a) + (1001 - b)
def above (a b : Nat) : Nat := (a - 1001) + (b - 1001)
def step (k1 k2 : Nat) : List Nat :=
  [k1, k2, clip k1, clip k2, total k1 k2, if 2002 ≤ total k1 k2 then 1 else 0]

-- The comparison orders the rates. The projection and identities allow either order.
def legal (a b : Nat) : Prop := 990 ≤ a ∧ a ≤ b ∧ b ≤ 1010

-- Queue fixture starts empty, with IDs 1 and 2 for the same owner. One checkpoint
-- starts at ID 1. The finalizing report has budget 202 ETH and a supplied cutoff.
def ends (a b r1 r2 : Nat) : List Nat :=
  if r1 = r2 ∨ (a ≤ 1001 ∧ b ≤ 1001) ∨ (1001 < a ∧ 1001 < b) then [2] else [1, 2]
def lockWei (a b r1 r2 : Nat) : Nat :=
  if ends a b r1 r2 = [2] then batchWei (grossWei a + grossWei b) (shares + shares)
  else claimWei a + claimWei b
def funded (a b r1 r2 : Nat) : Prop :=
  grossWei a + grossWei b < 2^128 ∧ shares + shares < 2^128 ∧
  lockWei a b r1 r2 = claimWei a + claimWei b ∧
  lockWei a b r1 r2 ≤ 2020 * tenth ∧ lockWei a b r1 r2 ≤ grossWei a + grossWei b
def chronology (r1 t1 r2 t2 cutoff report : Nat) : Prop :=
  0 < r1 ∧ r1 < t1 ∧ t1 < r2 ∧ r2 < t2 ∧ t2 ≤ cutoff ∧ cutoff < report ∧ report < 2^40
def comparable (a b c d : Nat) : Prop :=
  legal a b ∧ legal c d ∧ a + b = c + d ∧
  ∃ r1 t1 r2 t2 cutoff report : Nat, chronology r1 t1 r2 t2 cutoff report ∧
    funded a b r1 r2 ∧ funded c d r1 r2
def admissible : Prop :=
  comparable 1000 1002 1001 1001 ∧
  ends 1000 1002 86400 172800 = [1, 2] ∧ ends 1001 1001 86400 172800 = [2] ∧
  lockWei 1000 1002 86400 172800 = 200100000000000000000 ∧
  lockWei 1001 1001 86400 172800 = 200200000000000000000

def aggregateSufficient : Prop :=
  ∀ a b c d : Nat, comparable a b c d → (sufficient a b ↔ sufficient c d)
def failure : Prop :=
  ∃ a b c d : Nat, comparable a b c d ∧ ¬ (sufficient a b ↔ sufficient c d)

-- A separate receipt control assumes an observed transfer time and successful acceptance.
-- No arrival, authorization or recipient success follows from step or from finalization.
def receivedBy (amount arrival deadline : Nat) (authorized accepted : Bool) : Nat :=
  if authorized = true ∧ accepted = true ∧ arrival ≤ deadline then amount else 0
def timing : Prop :=
  let amount := claimWei 1001 + claimWei 1001
  debtWei ≤ receivedBy amount 99 100 true true ∧
  debtWei ≤ receivedBy amount 100 100 true true ∧
  receivedBy amount 101 100 true true < debtWei ∧
  receivedBy amount 99 100 false true = 0 ∧ receivedBy amount 99 100 true false = 0
end Withdrawal
