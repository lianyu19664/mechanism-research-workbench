import Init
set_option autoImplicit false
namespace BatchFair

def grid (t r : Nat) : Prop :=
  291 ≤ t ∧ t ≤ 320 ∧ 96 ≤ r ∧ r ≤ 105

instance (t r : Nat) : Decidable (grid t r) := by
  unfold grid
  infer_instance

def a3 (t : Nat) : Nat := t
def b3 (t : Nat) : Nat := 2 * t
def c3 : Nat := 156
def refA3 (r : Nat) : Nat := 3 * r
def lot3 (t r : Nat) : Nat := 3 * t - refA3 r

def valid (t r : Nat) : Prop :=
  grid t r ∧ 285 ≤ refA3 r ∧ 285 ≤ a3 t ∧ 588 ≤ b3 t ∧ 150 ≤ c3 ∧
  b3 t = 2 * a3 t ∧ a3 t + b3 t = refA3 r + lot3 t r

instance (t r : Nat) : Decidable (valid t r) := by
  unfold valid
  infer_instance

def dir3 (t : Nat) : Nat := (a3 t - 285) + (b3 t - 588)
def refDir3 (r : Nat) : Nat := refA3 r - 285
def cScore3 : Nat := c3 - 150
def total3 (t : Nat) : Nat := dir3 t + cScore3
def singles3 (r : Nat) : Nat := refDir3 r + cScore3

def passes (t r : Nat) : Prop :=
  valid t r ∧ refDir3 r ≤ dir3 t ∧ 156 - 150 ≤ cScore3

instance (t r : Nat) : Decidable (passes t r) := by
  unfold passes
  infer_instance

def dirTie (t r : Nat) : Prop := valid t r ∧ dir3 t = refDir3 r

instance (t r : Nat) : Decidable (dirTie t r) := by
  unfold dirTie
  infer_instance

def wins (t r : Nat) : Prop :=
  passes t r ∧ refDir3 r < total3 t ∧ cScore3 < total3 t

instance (t r : Nat) : Decidable (wins t r) := by
  unfold wins
  infer_instance

def worse (t r : Nat) : Prop := a3 t < refA3 r

instance (t r : Nat) : Decidable (worse t r) := by
  unfold worse
  infer_instance

def harm3 (t r : Nat) : Nat :=
  if wins t r then refA3 r - a3 t else 0

def noHarm : Prop :=
  ∀ t r : Nat, wins t r → refDir3 r < dir3 t → refA3 r ≤ a3 t

def failure : Prop :=
  ∃ t r : Nat, wins t r ∧ refDir3 r < dir3 t ∧ worse t r

def step (t r : Nat) : List Nat :=
  if valid t r then
    [1, a3 t, b3 t, refA3 r, dir3 t, refDir3 r, total3 t, singles3 r,
     if passes t r then 1 else 0, if dirTie t r then 1 else 0,
     if wins t r then 1 else 0, if worse t r then 1 else 0, harm3 t r]
  else [0,0,0,0,0,0,0,0,0,0,0,0,0]

def admissible : Prop :=
  grid 291 100 ∧ ¬ valid 293 100 ∧ valid 294 100 ∧
  valid 295 100 ∧ ¬ passes 295 100 ∧
  dirTie 296 100 ∧ wins 296 100 ∧
  wins 297 100 ∧ lot3 297 100 = 591 ∧
  wins 300 100 ∧ a3 300 = refA3 100

end BatchFair
