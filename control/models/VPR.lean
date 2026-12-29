import Init
set_option autoImplicit false
namespace VPR

def D : Nat := 31536000
def U : Nat := 1000000000000000000
def Q : Nat := 7884000
def unitP : Nat := 100000000000000000
def cut (n : Nat) := if n = 1 then 321 else if n = 2 then 270 else if n = 3 then 252 else 243
def limit (n : Nat) := (cut n - 1) * unitP

-- One positive deposit, any sequence of update gaps in seconds, optional withdrawal.
structure Leg where
  put : Nat
  gaps : List Nat
  close : Bool
def ticks : List Nat → Nat
  | [] => 0
  | t :: ts => t + ticks ts
def span (p : Leg) := ticks p.gaps
def pad : Leg := ⟨0,[],false⟩
-- Paid across all rounds, live E, current-round cumulative burn, locked P divided by ten.
structure State where
  paid : Nat
  bal : Nat
  cum : Nat
  lock : Nat
def zero : State := ⟨0,0,0,0⟩
def release (base : Nat) : List Nat → Nat
  | [] => 0
  | t :: ts => base * t / D + release base ts
def claim (s : State) (p : Leg) :=
  min (s.bal + p.put) (release (s.bal + p.put + s.cum) p.gaps)
def nextS (s : State) (p : Leg) : State :=
  let z := claim s p
  ⟨s.paid + z, if p.close then 0 else s.bal + p.put - z,
   if p.close then 0 else s.cum + z, if p.close then 0 else max s.lock (s.bal + p.put)⟩
def good (stock m : Nat) (s : State) (p : Leg) := decide
  (s.cum ≤ s.paid ∧ s.paid + s.bal + p.put ≤ stock ∧
   (span p = 0 ∨ (s.bal + p.put ≤ m ∧ s.lock ≤ m)) ∧
   (0 < p.put ∨ (span p = 0 ∧ p.close = false)))
def run : State → List Leg → State
  | s, [] => s
  | s, p :: ps => run (nextS s p) ps
def valid (stock m : Nat) : State → List Leg → Bool
  | _, [] => true
  | s, p :: ps => good stock m s p && valid stock m (nextS s p) ps
def elapsed : List Leg → Nat
  | [] => 0
  | p :: ps => span p + elapsed ps

-- Cut at the last pre-quarter exit. Idle gaps can be removed.
def before (xs : List Leg) :=
  let s := run zero xs
  valid (100*U) (100*U) zero xs && decide
    ((xs.headD pad).put = 100*U ∧ s.bal + s.cum + s.lock = 0 ∧ elapsed xs ≤ Q)
def slots (n k : Nat) (a b c d : Leg) := decide
  (1 ≤ k ∧ k ≤ n+1 ∧
   (k ≤ n ∨ span a = 0 ∧ a.put = 0) ∧
   (k+1 ≤ n ∨ span b = 0 ∧ b.put = 0) ∧
   (k+2 ≤ n ∨ span c = 0 ∧ c.put = 0) ∧
   (k+3 ≤ n ∨ span d = 0 ∧ d.put = 0))
def plan (n L : Nat) (xs : List Leg) (a b c d : Leg) :=
  let y := (run zero xs).paid
  before xs && slots n xs.length a b c d &&
  valid (100*U-y) (L*unitP) zero [a,b,c,d] &&
  decide (elapsed xs + span a + span b + span c + span d < D ∧
    49*U ≤ y + (run zero [a,b,c,d]).paid)
def works (n L : Nat) : Prop := ∃ xs a b c d, plan n L xs a b c d = true
def frontier : Prop := ∀ n : Nat, 1 ≤ n → n ≤ 4 →
  works n (cut n) ∧ ∀ L : Nat, works n L → cut n ≤ L
def failure : Prop := ∃ n : Nat, 1 ≤ n ∧ n ≤ 4 ∧
  (¬ works n (cut n) ∨ ∃ L : Nat, works n L ∧ L < cut n)

-- Necessary numerical envelope for an underfunded successful path.
def Box (n : Nat) : Prop := ∃ t y z a b c d : Nat,
  t ≤ 7884000 ∧ y*31536000 ≤ 100000000000000000000*t ∧
  49000000000000000000 ≤ y+z ∧ a+b+c+d+t ≤ 157679999 ∧
  (n < 2 → b = 31536000) ∧ (n < 3 → c = 31536000) ∧ (n < 4 → d = 31536000) ∧
  (limit n+z)*(31536000*31536000*31536000*31536000) ≤ limit n*(a*b*c*d)

def initial : List Leg := [⟨100*U,[Q],true⟩]
-- Modes 0,1,2,3: top up, split claims, reset each round, full-term control.
def limb (n mode m j : Nat) (s : State) : Leg :=
  let d := 23652000/n - (if j = n ∧ mode ≠ 3 then 1 else 0)
  if j > n then pad else
  ⟨m - s.bal, if mode = 1 then [1,d-1] else [d], decide (mode = 2)⟩
def sample (tag L : Nat) : List Leg :=
  let f := limb ((tag-1)%4+1) ((tag-1)/4) (L*unitP)
  let a := f 1 zero
  let b := f 2 (run zero [a])
  let c := f 3 (run zero [a,b])
  [a,b,c,f 4 (run zero [a,b,c])]
def digits (x : Nat) := [x/1000000000,x%1000000000]
def step (tag L : Nat) : List Nat :=
  let ps := sample tag L
  let s := run zero ps
  let y := 25*U+s.paid
  [Q+elapsed ps,1000-L,10*s.lock/U,if 49*U ≤ y then 1 else 0] ++
    digits y ++ digits s.bal ++ digits s.cum ++ digits (100*U-y-s.bal)
def admissible : Prop := before initial = true ∧
  (run zero initial).paid = 25*U ∧ (run zero initial).lock = 0 ∧
  (run zero (sample 3 250)).paid + 25*U < 49*U ∧
  49*U ≤ (run zero (sample 4 250)).paid + 25*U
end VPR
