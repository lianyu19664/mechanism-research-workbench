import Init
set_option autoImplicit false
namespace Staker
-- Units: one eighth of a second per unit of active liquidity. Q128 is divisible by 8.
def units (id t : Nat) : Nat := if id = 1 then 3 * (t - 960) else 4 * t
def legal (i x y : Nat) : Prop := (i = 1 ∨ i = 2) ∧ 2880 ≤ x ∧ x ≤ y ∧ y ≤ 4320
def canUnstake (isOwner : Bool) (t : Nat) : Bool := isOwner || decide (2880 ≤ t)
def firstAward (i x : Nat) : Nat := 96 * units i x / (8 * x)
def secondAward (i x y : Nat) : Nat :=
  (96 - firstAward i x) * units (3 - i) y / (8 * y - units i x)
def credit (i x y : Nat) : Nat :=
  if i = 1 then firstAward i x else secondAward i x y
def ontime : Nat := credit 1 2880 2880
def late (x : Nat) : Nat := credit 2 x 4320
def window (x : Nat) : Prop := 2880 ≤ x ∧ x ≤ 4320
def noFlip : Prop :=
  ∀ x y : Nat, window x → window y → ¬ (late x < ontime ∧ ontime < late y)
def failure : Prop :=
  ∃ x y : Nat, window x ∧ window y ∧ late x < ontime ∧ ontime < late y
def bounds : Prop :=
  (∀ i x y : Nat, legal i x y → 21 ≤ credit i x y ∧ credit i x y ≤ 28) ∧
  (legal 2 2880 4320 ∧ credit 2 2880 4320 = 21) ∧
  (legal 2 4320 4320 ∧ credit 2 4320 4320 = 28)
-- p is a price in 1/10000 settlement units. W=100, net loss d>=2.
def tenfold : Prop := bounds →
  ∀ i x y n p d : Nat, legal i x y → n ≤ credit i x y → 2 ≤ d →
    (900+d)*10000 ≤ n*p → 9020000 ≤ 28*p ∧ (n ≤ 21 → 9020000 ≤ 21*p)
def step (i x y third veto : Nat) : List Nat :=
  let u := units i x
  let v := units (3-i) y
  let f := firstAward i x
  let s := secondAward i x y
  let a := credit i x y
  let b := if i = 1 then s else f
  let remain := 96 - f - s
  let attempt := if veto = 1 ∧ canUnstake false 2879 = false then 1 else 0
  if third = 1 ∧ canUnstake false x = false then [] else
    [attempt,i,if i = 1 then f else 0,if i = 2 then f else 0,96-f,u,1,
     if i = 2 then 1 else 0,if i = 1 then 1 else 0,3-i,a,b,remain,u+v,0,0,0,remain]
def visible (t : Nat) (isOwner : Bool) (_future : Nat) := canUnstake isOwner t
def admissible : Prop :=
  (∃ i x y : Nat, legal i x y) ∧
  canUnstake false 2879 = false ∧ canUnstake false 2880 = true ∧
  canUnstake true 2879 = true ∧ ontime = 24 ∧
  (∀ t own f g, visible t own f = visible t own g)
end Staker

def Staker.cashLaw : Prop :=
  ∀ i x y lag W k K F L B U R b I G C D n p S gap H Q : Nat, Staker.legal i x y → (0 < n → (if i = 1 then x else y) + lag ≤ 4320) → 0 < W → 0 < k → W + L = K + F + U → L ≤ B → R ≤ K → L * b ≤ I → C ≤ Staker.credit i x y → n ≤ C → n ≤ D → S ≤ n * p → (W + k * W + L) * 10000 + I + G ≤ (U + R) * 10000 + S → gap = K + F - W → H = (k * W + F + (K - R)) * 10000 + gap * b + G → Q = min D (Staker.credit 1 (4320 - lag) (4320 - lag)) → lag ≤ 1440 ∧ gap ≤ B ∧ 0 < n ∧ 0 < p ∧ n ≤ Q ∧ H ≤ S ∧ H ≤ Q * p ∧ (H - 1) / n + 1 ≤ p ∧ (H - 1) / p + 1 ≤ n

def Staker.cashLawFailure : Prop := ¬ Staker.cashLaw
