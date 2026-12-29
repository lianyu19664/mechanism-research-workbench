import Init
set_option autoImplicit false
namespace Umb

structure Tick where
  m : Nat
  l : Nat

structure Leg where
  g : Bool
  b : Bool
  s : Nat

def start : Tick := ⟨9650,9650⟩
def downM : Tick := ⟨9620,9650⟩
def downL : Tick := ⟨9650,9620⟩
def band (q : Tick) : Bool := decide (499*q.l ≤ 500*q.m ∧ 500*q.m ≤ 501*q.l)
def price (b : Bool) (q : Tick) : Nat := if b then q.l else q.m
abbrev hit (a : Leg) (q : Tick) : Prop :=
  0 < a.s ∧ price a.b q ≤ a.s ∧ (a.g = false ∨ band q = true)
def quiet (p : Bool) (a : Leg) : Prop :=
  (a.g = false ∨ p = true) ∧ ¬hit a start ∧ ¬hit a downM ∧ ¬hit a downL
def safe (x : Nat) (q : Tick) : Prop :=
  1000000 + q.m < 50050 + 100*x + 100*q.m
def normal (x : Nat) : Prop := safe x start ∧ safe x downM ∧ safe x downL

abbrev Tape := List Tick
abbrev Family := List Tape
def timely (a : Leg) (t : Tape) (x : Nat) : Prop :=
  ∀ (u : Tape) (q : Tick) (v : Tape), t = u ++ q :: v →
    (∀ e ∈ u, ¬hit a e) → safe x q

def assign (p : Bool) (n : Nat) (f : Family) (x : Nat)
    (r : Leg → Tape → Nat → Prop) : Prop :=
  normal x ∧ ∃ plan : Nat → Leg, ∀ i : Nat, i < n →
    quiet p (plan i) ∧ ∀ t ∈ f, r (plan i) t x

def can (p : Bool) (n : Nat) (f : Family) (x : Nat) : Prop :=
  assign p n f x timely

def reserve (q : Tick) : Nat := (950050 - 99*q.m) / 100
def need (a : Leg) : Tape → Nat
  | [] => 0
  | q :: t => max (reserve q) (if hit a q then 0 else need a t)

def edge (g b : Bool) : Leg := ⟨g,b,if g then 9649 else 9619⟩
def covers (a : Leg) (t : Tape) (x : Nat) : Prop := need a t ≤ x
def menu (p : Bool) (f : Family) (x : Nat) : Prop :=
  ∃ g b : Bool, (g = false ∨ p = true) ∧ ∀ t ∈ f, need (edge g b) t ≤ x

def worst (a : Leg) : Family → Nat
  | [] => 0
  | t :: f => max (need a t) (worst a f)

def best (g : Bool) (f : Family) : Nat :=
  min (worst (edge g false) f) (worst (edge g true) f)
def cost (p : Bool) (f : Family) : Nat :=
  if p then min (best false f) (best true f) else best false f

def saving (n : Nat) (f : Family) : Prop :=
  ∃ x : Nat, can true n f x ∧ ¬can false n f x
def frontier : Prop :=
  ∀ (n : Nat) (f : Family), 0 < n →
    (∀ (p : Bool) (x : Nat), can p n f x ↔ cost p f ≤ x) ∧
    (saving n f ↔ best true f < best false f)
def failure : Prop :=
  ∃ (n : Nat) (f : Family), 0 < n ∧
    ((∃ (p : Bool) (x : Nat), ¬(can p n f x ↔ cost p f ≤ x)) ∨
     ¬(saving n f ↔ best true f < best false f))

def sample (q : Tick) (j : Nat) : Family :=
  let e : Tick := if j < 5 then ⟨9500,9500⟩ else ⟨9550,9550⟩
  let c : Tick := ⟨9640,9640⟩
  let k := j % 5
  if k = 0 then [[q,e]]
  else if k = 4 then [[q,c,e]]
  else [[q,e],[if k = 1 then c else if k = 2 then ⟨9619,9650⟩ else ⟨9650,9619⟩,e]]

def admissible : Prop :=
  normal 0 ∧ quiet true (edge true false) ∧ quiet false (edge false true) ∧
  hit (edge true false) ⟨9640,9640⟩ ∧
  ¬hit (edge true false) ⟨9619,9650⟩ ∧
  cost false (sample ⟨9640,9640⟩ 0) = 95 ∧ cost true (sample ⟨9640,9640⟩ 0) = 0 ∧
  cost true (sample ⟨9619,9650⟩ 3) = 95 ∧
  cost true (sample ⟨9550,9550⟩ 0) = 46

def flag (q : Tick) (g b : Bool) : Nat := if hit (edge g b) q then 1 else 0
def step (m tag : Nat) : List Nat :=
  let q : Tick := ⟨m,tag % 10000⟩
  let f := sample q (tag / 10000)
  let a := cost false f
  let z := cost true f
  [if band q then 1 else 0,flag q false false,flag q false true,
   flag q true false,flag q true true,reserve q,
   worst (edge false false) f,worst (edge false true) f,
   worst (edge true false) f,worst (edge true true) f,a,z,a-z]

end Umb
