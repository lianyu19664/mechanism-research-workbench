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

namespace Withdrawal
-- Keep both ID orders from the fixture. The known aggregate s is in tenths.
def allocation (s a b : Nat) : Prop :=
  990 ≤ a ∧ a ≤ 1010 ∧ 990 ≤ b ∧ b ≤ 1010 ∧ a + b = s
def booked (s a b : Nat) : Prop :=
  allocation s a b ∧ chronology 86400 90000 172800 176400 604800 691200 ∧
  funded a b 86400 172800
def locked (s w : Nat) : Prop :=
  ∃ a b : Nat, booked s a b ∧ lockWei a b 86400 172800 = w
def low (s : Nat) := min s 1991 + min (s - 2000) 11
def high (s : Nat) := min s 2002
def oneLow (s : Nat) := min 1001 (max 990 (s - 1010))
def oneHigh (s : Nat) := min 1001 (s - 990)
def lockSpectrum (s : Nat) : Prop :=
  ∀ w : Nat, locked s w ↔ ∃ k : Nat, low s ≤ k ∧ k ≤ high s ∧ w = grossWei k
-- Principal is a user-specified wei benchmark. A surplus produces zero haircut.
def haircut (s principal loss : Nat) : Prop :=
  ∃ w : Nat, locked s w ∧ loss = principal - w
def cutBounds (s principal : Nat) : Prop :=
  haircut s principal (principal - grossWei (high s)) ∧
  haircut s principal (principal - grossWei (low s)) ∧
  ∀ h : Nat, haircut s principal h →
    principal - grossWei (high s) ≤ h ∧ h ≤ principal - grossWei (low s)

-- The fixture observes no transfer. Each receipt and all fees are external.
structure Receipt where
  time : Nat
  auth : Bool
  accepted : Bool
def hit (r : Receipt) (d : Nat) : Nat :=
  if r.auth = true ∧ r.accepted = true ∧ r.time ≤ d then 1 else 0
def paid (k d : Nat) (r : Receipt) : Nat :=
  receivedBy (claimWei k) r.time d r.auth r.accepted
def immediate : Receipt := ⟨691200,true,true⟩
def delayed (d : Nat) : Receipt := ⟨691201 + d,true,true⟩
def flow (s d n w : Nat) : Prop :=
  ∃ (a b : Nat) (x y : Receipt), booked s a b ∧ 691200 ≤ x.time ∧ 691200 ≤ y.time ∧
    n = hit x d + hit y d ∧ w = paid a d x + paid b d y
def feasible (d n : Nat) : Prop := n ≤ 2 ∧ (n = 0 ∨ 691200 ≤ d)
def lower (s n : Nat) := if n = 0 then 0 else if n = 1 then oneLow s else low s
def upper (s n : Nat) := if n = 0 then 0 else if n = 1 then oneHigh s else high s
def spectrum (s d n w : Nat) : Prop :=
  feasible d n ∧ ∃ k : Nat, lower s n ≤ k ∧ k ≤ upper s n ∧ w = grossWei k
-- m is a lower bound on successful transfers. A guarantee needs a possible path.
def secured (s d m due fee outside : Nat) : Prop :=
  (∃ n w : Nat, flow s d n w ∧ m ≤ n) ∧
  ∀ n w f : Nat, flow s d n w → m ≤ n → f ≤ fee → due + f ≤ w + outside
def needed (s m due fee : Nat) := due + fee - grossWei (lower s m)
def demand (due fee outside : Nat) := (due + fee - outside + (tenth - 1)) / tenth
def enough (s m k : Nat) : Prop :=
  (m = 0 ∧ k = 0) ∨
  (m = 1 ∧ k ≤ 1001 ∧ (k ≤ 990 ∨ k + 1010 ≤ s)) ∨
  (m = 2 ∧ k ≤ 2002 ∧ k ≤ s ∧ (k ≤ 1991 ∨ k + 9 ≤ s))
def floorResult (s : Nat) : Prop :=
  lockSpectrum s ∧ (∀ p : Nat, cutBounds s p) ∧
  (∀ d n w : Nat, flow s d n w ↔ spectrum s d n w) ∧
  (∀ d m due fee outside : Nat,
    secured s d m due fee outside ↔ feasible d m ∧ needed s m due fee ≤ outside)
def floorLaw : Prop := ∀ s : Nat, 1980 ≤ s → s ≤ 2020 → floorResult s
def floorFailure : Prop := ∃ s : Nat, 1980 ≤ s ∧ s ≤ 2020 ∧ ¬ floorResult s
def floorEntry : Prop :=
  admissible ∧ timing ∧ booked 2002 992 1010 ∧ booked 2002 1001 1001 ∧
  lockWei 992 1010 86400 172800 = 199300000000000000000 ∧
  paid 992 691200 immediate = 99200000000000000000 ∧
  paid 1010 691200 (delayed 691200) = 0
end Withdrawal
