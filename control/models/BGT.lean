import Init
set_option autoImplicit false
namespace Bgt

structure Deal where
  a : Int
  b : Int
  lo : Int
  hi : Int
  s : Int
  q : Int

def valid (p : Deal) : Prop :=
  0 < p.lo ∧ p.lo ≤ p.hi ∧ p.a ≤ p.b ∧
  0 ≤ p.s ∧ p.s ≤ p.lo ∧ p.s ≤ p.a ∧ 0 ≤ p.q

structure Policy where
  u : Int
  send : Int → Bool → Int
  move : Int → Bool → Int

def lostA (p : Deal) (z : Bool) : Int := if z then 0 else p.s
def lostB (p : Deal) (z : Bool) : Int := if z then p.s else 0

def book (p : Deal) (K r x i j u k t : Int) : Prop :=
  0 ≤ k ∧ k ≤ K ∧ u - r ≤ k ∧ k ≤ u + r ∧
  0 ≤ t ∧ t ≤ p.q ∧ x ≤ p.a - i + k + t ∧ p.b + t ≤ x - j + K - k

def works (p : Deal) (e : Bool) (K r : Int) (w : Policy) : Prop :=
  0 ≤ w.u ∧ w.u ≤ K ∧ ∀ x : Int, ∀ z : Bool, p.lo ≤ x ∧ x ≤ p.hi →
    book p K r x (lostA p z) (lostB p z) w.u (w.send x (e && z)) (w.move x z)

def can (p : Deal) (e : Bool) (K r : Int) : Prop := ∃ w : Policy, works p e K r w

def left (p : Deal) := max 0 (p.hi - p.a + p.s - p.q)
def right (p : Deal) := max 0 (p.b - p.lo + p.s)
def total (p : Deal) := p.b - p.a + p.s
def clash (p : Deal) := p.b - p.a + 2*p.s - p.q
def span (p : Deal) := left p + right p
def core (p : Deal) := max (max (left p) (right p)) (total p)
def base (p : Deal) (e : Bool) := if e then core p else max (core p) (clash p)
def reserve (p : Deal) (e : Bool) (r : Int) := max (base p e) (span p - 2*r)
def rights (p : Deal) (K : Int) := max 0 ((span p - K + 1) / 2)

def cuts (p : Deal) (e : Bool) (K r : Int) : Prop :=
  left p ≤ K ∧ right p ≤ K ∧ total p ≤ K ∧
  (e = false → clash p ≤ K) ∧ span p ≤ K + 2*r

def initial (p : Deal) (r : Int) := max 0 (left p - r)
def slot (p : Deal) (r x g : Int) :=
  max (initial p r - r) (max 0 (x - p.a + g - p.q))
def pull (p : Deal) (x i k : Int) := max 0 (x - p.a + i - k)
def choose (p : Deal) (e : Bool) (r : Int) : Policy :=
  ⟨initial p r, fun x signal => slot p r x (lostA p signal),
   fun x z => pull p x (lostA p z) (slot p r x (lostA p (e && z)))⟩

def tariff (p : Deal) (e : Bool) (K r : Int) : Prop :=
  (cuts p e K r ↔ reserve p e r ≤ K) ∧
  (cuts p e K r ↔ base p e ≤ K ∧ rights p K ≤ r) ∧
  (reserve p e r = reserve p e (r+1) + 2 ↔ base p e + 2*r + 2 ≤ span p)

def result (p : Deal) (K r : Int) : Prop :=
    (∀ e : Bool, (can p e K r ↔ reserve p e r ≤ K) ∧
      (can p e K r ↔ base p e ≤ K ∧ rights p K ≤ r) ∧
      (can p e K r → works p e K r (choose p e r)) ∧
      (reserve p e r = reserve p e (r+1) + 2 ↔ base p e + 2*r + 2 ≤ span p)) ∧
    ((can p true K r ∧ ¬ can p false K r) ↔ reserve p true r ≤ K ∧ K < clash p) ∧
    (reserve p true r < reserve p false r ↔ left p < clash p ∧ right p < clash p ∧ p.q < p.s ∧ span p < clash p + 2*r)

def frontier : Prop := ∀ p : Deal, valid p → ∀ K r : Int, 0 ≤ K → 0 ≤ r → result p K r
def failure : Prop := ∃ p : Deal, valid p ∧ ∃ K r : Int, 0 ≤ K ∧ 0 ≤ r ∧ ¬ result p K r

def sample (wide : Bool) : Deal :=
  ⟨18000,20000,17000,if wide then 27500 else 21000,2000,300⟩

def budget (n : Nat) : Int :=
  match n with
  | 0 => 5000
  | 1 => 5700
  | 2 => 4999
  | 3 => 5699
  | 4 => 9700
  | 5 => 9699
  | 6 => 0
  | 7 => 11200
  | 8 => 16200
  | _ => 11199

def step (u v : Nat) : List Int :=
  let tag := u / 11000
  let p := sample (decide (4 ≤ tag))
  let x : Int := 17000 + ((u % 11000 : Nat) : Int)
  let e := decide (tag % 4 ≥ 2)
  let z := decide (tag % 2 = 1)
  let K := budget (v / 10000)
  let r : Int := ((v % 10000 : Nat) : Int)
  let w := choose p e r
  let k := min K (w.send x (e && z))
  let aa := p.a - lostA p z + k
  let bb := x - lostB p z + K - k
  let t := min p.q (min (max 0 (bb - p.b)) (max 0 (x - aa)))
  let status : Int := if aa + t < x then 0 else if bb - t < p.b then 1
    else if K < reserve p e r then 2 else 3
  [x, K, r, 2200, 2200, reserve p false r, reserve p true r, rights p K,
    min K w.u, k, t, aa + t, bb - t, status]

def admissible : Prop :=
  valid (sample false) ∧ valid (sample true) ∧
  step 2000 2350 = [19000,5000,2350,2200,2200,5700,5000,2350,2350,2700,300,19000,21000,2] ∧
  step 13000 2350 = [19000,5000,2350,2200,2200,5700,5000,2350,2350,2700,0,20700,19300,1] ∧
  step 35000 2350 = [19000,5000,2350,2200,2200,5700,5000,2350,2350,700,300,19000,21000,3] ∧
  step 54500 92500 = [27500,11199,2500,2200,2200,11200,11200,2501,8700,11199,300,27499,27200,0] ∧
  step 54500 80000 = [27500,16200,0,2200,2200,16200,16200,0,11200,11200,300,27500,32200,3]
end Bgt
