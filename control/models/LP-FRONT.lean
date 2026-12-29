import Init
set_option autoImplicit false
namespace LPJoint

def q96 : Nat := 79228162514264337593543950336
def liquidity : Nat := 1048576
def available : Nat := 16777216 * 997000 / 1000000
def ceilDiv (n d : Nat) : Nat := (n + d - 1) / d
def input0 (s t : Nat) : Nat :=
  ceilDiv (ceilDiv (liquidity * q96 * ((s - t) * q96)) (s * q96)) (t * q96)
def input1 (s t : Nat) : Nat := ceilDiv (liquidity * ((t - s) * q96)) q96
def charge (n : Nat) : Nat := ceilDiv (n * 3000) 997000
def edge0 (s t : Nat) : Nat := charge (input0 s t)
def edge1 (s t : Nat) : Nat := charge (input1 s t)
def rising (s t : Nat) : Nat := if s < t then 1 else 0
def edgeBound (s t : Nat) : Prop :=
  input0 s t + input1 s t ≤ available ∧
  edge0 s t = 263 * (12 / t - 12 / s) ∧
  edge1 s t = 3155 * (t - s) + rising s t
instance (s t : Nat) : Decidable (edgeBound s t) := by
  unfold edgeBound
  infer_instance

def j (y : Nat) : Nat := 1 + y / 4
def k (y : Nat) : Nat := 1 + y % 4
def grid (x y : Nat) : Prop := 1 ≤ x ∧ x ≤ 4 ∧ y < 16
instance (x y : Nat) : Decidable (grid x y) := by
  unfold grid
  infer_instance
def legal (x y : Nat) : Prop :=
  grid x y ∧ 2 ≠ x ∧ x ≠ j y ∧ j y ≠ k y ∧ k y ≠ 2 ∧
  (x = 1 ∨ j y = 1 ∨ k y = 1) ∧ (x = 4 ∨ j y = 4 ∨ k y = 4)
instance (x y : Nat) : Decidable (legal x y) := by
  unfold legal
  infer_instance
def total (f : Nat → Nat → Nat) (x y : Nat) : Nat :=
  f 2 x + f x (j y) + f (j y) (k y) + f (k y) 2
def distance (s t : Nat) : Nat := (s - t) + (t - s)
def height (s : Nat) : Nat := 3 * s + 9 - 12 / s
def tv (x y : Nat) : Nat := total distance x y
def tvH (x y : Nat) : Nat := total (fun s t => distance (height s) (height t)) x y
def ascent (x y : Nat) : Nat := total (fun s t => t - s) x y
def upCount (x y : Nat) : Nat := total rising x y
def fee0 (x y : Nat) : Nat := total edge0 x y
def fee1 (x y : Nat) : Nat := total edge1 x y
def mark (x y : Nat) : Nat := 4 * fee0 x y + fee1 x y
def step (x y : Nat) : List Nat :=
  if grid x y then
    [if legal x y then 1 else 0, tv x y, tvH x y, fee0 x y, fee1 x y, mark x y]
  else [0, 0, 0, 0, 0, 0]

def admissible : Prop :=
  legal 4 3 ∧ legal 1 12 ∧ legal 1 11 ∧ ¬ legal 2 5 ∧ ¬ grid 1 16
def joint : Prop :=
  ∃ x y : Nat, legal x y ∧
    ∀ a b : Nat, legal a b → fee0 a b ≤ fee0 x y ∧ fee1 a b ≤ fee1 x y
def failure : Prop :=
  ∀ x y : Nat, legal x y →
    ∃ a b : Nat, legal a b ∧ (fee0 x y < fee0 a b ∨ fee1 x y < fee1 a b)
def pathBound (x y : Nat) : Prop :=
  tv x y ≤ 10 ∧ tvH x y ≤ 54 ∧
  mark x y + ascent x y = 526 * tvH x y + upCount x y ∧
  fee0 x y ≤ 3945 ∧ fee1 x y ≤ 15777 ∧ mark x y ≤ 28402 ∧
  (fee0 x y = 3945 ↔ x = 1 ∧ y = 12) ∧
  (fee1 x y = 15777 ↔ x = 4 ∧ y = 3) ∧
  (mark x y = 28402 ↔ x = 1 ∧ y = 12)
instance (x y : Nat) : Decidable (pathBound x y) := by
  unfold pathBound
  infer_instance

end LPJoint

namespace LPJoint

def profile (x y : Nat) : Prop :=
  (x = 1 ∧ y = 12 ∧ fee0 x y = 3945 ∧ fee1 x y = 12622) ∨
  (x = 4 ∧ y = 3 ∧ fee0 x y = 3156 ∧ fee1 x y = 15777) ∨
  (fee0 x y ≤ 2893 ∧ fee1 x y ≤ 12622)
instance (x y : Nat) : Decidable (profile x y) := by
  unfold profile
  infer_instance

def support (p q d x y : Nat) : Nat :=
  fee1 x y * q + min d (fee0 x y) * p
def sideA (p q d : Nat) : Nat := 12622 * q + min d 3945 * p
def sideB (p q d : Nat) : Nat := 15777 * q + min d 3156 * p
def best (p q d : Nat) : Nat := max (sideA p q d) (sideB p q d)
def separate (p q d : Nat) : Nat := 15777 * q + min d 3945 * p
def extra (d : Nat) : Nat := min 789 (d - 3156)
def bands (p q d : Nat) : Prop :=
  (sideA p q d = best p q d ↔ 3155 * q ≤ extra d * p) ∧
  (sideB p q d = best p q d ↔ extra d * p ≤ 3155 * q) ∧
  best p q d + min (3155 * q) (extra d * p) = separate p q d

def ticket (p q d b c t x y n s : Nat) : Prop :=
  legal x y ∧ n ≤ fee0 x y ∧ n ≤ d ∧ s * q ≤ n * p ∧
  c + t + (if n = 0 then 0 else b) ≤ fee1 x y + s
def clears (p q d b c t : Nat) : Prop :=
  ∃ x y n s : Nat, ticket p q d b c t x y n s
def budget (v q b : Nat) : Nat := max 15777 (v / q - b)
def falsePass (p q d b c t : Nat) : Prop :=
  c + t ≤ budget (separate p q d) q b ∧ ¬ clears p q d b c t
def requiredPrice (q d b c t : Nat) : Nat :=
  min (((c + t + b - 12622) * q - 1) / min d 3945 + 1)
      (((c + t + b - 15777) * q - 1) / min d 3156 + 1)

def frontEntry : Prop :=
  admissible ∧
  ticket 4 1 3945 2 400 28000 1 12 3945 15780 ∧
  ticket 4 1 3944 2 400 27999 4 3 3156 12624 ∧
  ticket 4 1 0 2 400 15377 4 3 0 0

def frontResult (p q d b c t : Nat) : Prop :=
  (∀ x y : Nat, legal x y → support p q d x y ≤ best p q d) ∧
  (∃ x y : Nat, legal x y ∧ support p q d x y = best p q d) ∧
  bands p q d ∧
  (∀ x y : Nat, legal x y → (support p q d x y = best p q d ↔
    (x = 1 ∧ y = 12 ∧ 3155 * q ≤ extra d * p) ∨
    (x = 4 ∧ y = 3 ∧ extra d * p ≤ 3155 * q))) ∧
  (clears p q d b c t ↔ c + t ≤ budget (best p q d) q b) ∧
  (falsePass p q d b c t ↔
    budget (best p q d) q b < c + t ∧ c + t ≤ budget (separate p q d) q b) ∧
  (15777 < c + t → (clears p q d b c t ↔ 0 < d ∧ requiredPrice q d b c t ≤ p))

def front : Prop :=
  ∀ p q d b c t : Nat, 0 < q → frontResult p q d b c t

def frontFailure : Prop :=
  ∃ p q d b c t : Nat, 0 < q ∧ ¬ frontResult p q d b c t

end LPJoint
