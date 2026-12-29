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
