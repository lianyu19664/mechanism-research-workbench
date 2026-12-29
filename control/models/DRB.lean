import Init
set_option autoImplicit false
namespace Drb

structure Book where
  c : Int
  p : Int
  u : Int
  v : Int
  f : Int
  b : Int

def direct : Book := ⟨30000,0,0,0,0,0⟩
def weekly : Book := ⟨15000,15000,0,0,15000,0⟩
def remote : Book := ⟨15000,15000,7500,-7500,0,7500⟩

def gross (x : Book) (s k : Int) : Int :=
  x.c * max (s-k) 0 + x.p * max (k-s) 0 +
  x.u * max (s-2*k) 0 + x.v * max (2*k-s) 0 + x.f * (s-k) + x.b * s

def replica (x : Book) : Prop :=
  ∀ s k : Int, 0 < s → 0 < k → gross x s k = 30000 * max (s-k) 0

def shape (x : Book) : Prop :=
  x.c + x.p = 30000 ∧ x.u + x.v = 0 ∧
  x.f = x.p - 2*x.u ∧ x.b = x.u

def band (s k : Int) : Prop :=
  0 < s ∧ 0 < k ∧ 99*k ≤ 100*s ∧ 100*s ≤ 101*k

def close (c p s j : Int) : Int :=
  if j < s then c else if s < j then -p else 0

def converted (x : Book) (s k : Int) : Int :=
  close x.c x.p s k + 2 * close x.u x.v s (2*k)

def remain (f n : Int) : Int :=
  max 0 (min f n) + max 0 (min (-f) (-n))

def retained (x : Book) (s k : Int) : Int :=
  remain x.f (x.f + converted x s k)

def rate (s gain : Int) : Int := min (15000*s) (12500000 * max gain 0)

def charge (c p s j : Int) : Int :=
  max c (-c) * rate s (s-j) + max p (-p) * rate s (j-s)

def options (x : Book) (s k : Int) : Int :=
  charge x.c x.p s k + charge x.u x.v s (2*k)

def futures (q : Bool) (x : Book) (s k : Int) : Int :=
  if q then retained x s k * 25000 * k else 0

def fees (q : Bool) (x : Book) (s k : Int) : Int :=
  options x s k + futures q x s k

def fits (q : Bool) (x : Book) (a : Int) : Prop :=
  ∀ s k : Int, band s k → fees q x s k ≤ a * 7500 * s

def access (l : Bool) (x : Book) : Prop := l = true ∨ (x.u = 0 ∧ x.v = 0)
def extra (x : Book) (d : Int) : Int := if x.u = 0 then 0 else d
def base (q : Bool) (x : Book) : Int :=
  if q then if x.u = 0 then 60000 else 45000 else 30000

def pick (q l : Bool) (d : Int) : Book :=
  if q then if l = true ∧ d ≤ 15000 then remote else direct else weekly

def price (q l : Bool) (d : Int) : Int :=
  if q then if l then min 60000 (45000+d) else 60000 else 30000

def enough (q l : Bool) (d a : Int) : Prop :=
  ∃ x : Book, access l x ∧ replica x ∧ fits q x (a - extra x d)

def frontier : Prop :=
  ∀ (q l : Bool) (d a : Int), 0 ≤ d → (enough q l d a ↔ price q l d ≤ a)

def failure : Prop :=
  ∃ (q l : Bool) (d a : Int), 0 ≤ d ∧
    ((enough q l d a ∧ a < price q l d) ∨ (price q l d ≤ a ∧ ¬enough q l d a))

def admissible : Prop :=
  band 99 100 ∧ band 101 100 ∧ access false weekly ∧ access true remote ∧
  ¬access false remote ∧ fees false weekly 101 100 = 22725000000 ∧
  fees true weekly 101 100 = 60225000000 ∧ fees true remote 101 100 = 34087500000

def plan (j : Nat) : Book :=
  if j = 0 then direct else if j = 1 then weekly else if j = 2 then remote
  else if j = 3 then ⟨22500,7500,0,0,7500,0⟩ else ⟨15000,15000,15000,-15000,-15000,15000⟩

def step (n tag : Nat) : List Int :=
  let x := plan (tag % 10 / 2)
  let s := Int.ofNat n
  let k : Int := 10000
  let q := decide (tag % 2 = 1)
  let d : Int := if tag < 10 then 0 else 10000 + Int.ofNat (tag / 10)
  [gross x s k, converted x s k, retained x s k,
   charge x.c x.p s k, charge x.u x.v s (2*k), futures q x s k,
   extra x d, fees q x s k + extra x d * 7500 * s]

end Drb
