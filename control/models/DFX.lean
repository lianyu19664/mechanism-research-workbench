import Init
set_option autoImplicit false
namespace Dfx

structure Line where
  d : Int
  a : Int
  b : Int

abbrev Policy := Int → Int → Line

inductive Rail where
  | both
  | inverse
  | linear

def valid (s k : Int) : Prop := 0 < k ∧ 500*k ≤ s ∧ s ≤ 1600*k
def band (s p : Int) : Prop := 16*s ≤ p ∧ p ≤ 25*s
instance (s k : Int) : Decidable (valid s k) := by
  unfold valid
  infer_instance
instance (s p : Int) : Decidable (band s p) := by
  unfold band
  infer_instance
def due (k p : Int) : Int := max (180000*k) (9*p)
def low (s k : Int) : Int := max (s-800*k) 0
def high (s k : Int) : Int := max (s-1250*k) 0
def cash (s k : Int) : Int := 180000*k - 400*low s k + 400*high s k
def coin (s k : Int) : Int := 25*low s k - 16*high s k
def four (s k : Int) : Line := ⟨s,cash s k * s,coin s k⟩

def fixedCash (s k : Int) : Line :=
  ⟨41*s,4500000*(k*s),max (180000*k) (369*s-180000*k)⟩
def fixedCoin (s k : Int) : Line :=
  ⟨1,max (180000*k-96*s) (75*s),6⟩

def choice : Rail → Policy
  | .both => four
  | .inverse => fixedCash
  | .linear => fixedCoin

def bound : Rail → Int
  | .both => 410000
  | .inverse => 810000
  | .linear => 885600

def compatible (z : Rail) (f : Policy) : Prop :=
  match z with
  | .both => True
  | .inverse => ∀ s k t u : Int, valid s k → valid t u →
      (f s k).a * (u * (f t u).d) = (f t u).a * (k * (f s k).d)
  | .linear => ∀ s k t u : Int, valid s k → valid t u →
      (f s k).b * (f t u).d = (f t u).b * (f s k).d

def value (x : Line) (p : Int) : Int := x.a + x.b*p
def gap (x : Line) (k p : Int) : Int := value x p - due k p * x.d

def funded (x : Line) (s k : Int) : Prop :=
  0 < x.d ∧ 0 ≤ x.a ∧ 0 ≤ x.b ∧ ∀ p : Int, band s p → 0 ≤ gap x k p
def safe (f : Policy) : Prop := ∀ s k : Int, valid s k → funded (f s k) s k

def tracks (f : Policy) (r : Int) : Prop :=
  ∀ s k : Int, valid s k → funded (f s k) s k ∧
    ∀ p : Int, band s p → 41 * gap (f s k) k p ≤ 2*r*(k*(f s k).d)

def hits (f : Policy) (r : Int) : Prop :=
  ∃ s k p : Int, valid s k ∧ band s p ∧
    2*r*(k*(f s k).d) ≤ 41 * gap (f s k) k p

def cheapest : Prop :=
  ∀ (s k p : Int) (x : Line), valid s k → band s p → funded x s k →
    value (four s k) p * x.d ≤ value x p * s

def sharp (z : Rail) : Prop :=
  compatible z (choice z) ∧ tracks (choice z) (bound z) ∧
  ∀ f : Policy, compatible z f → safe f → hits f (bound z)

def frontier : Prop := cheapest ∧ ∀ z : Rail, sharp z
def failure : Prop := ¬cheapest ∨ ∃ z : Rail, ¬sharp z

def profile (s k : Int) : Prop :=
  0 ≤ cash s k ∧ 0 ≤ coin s k ∧ coin s k ≤ 9*s ∧
  cash s k + 16*coin s k = due k (16*s) ∧
  cash s k + 25*coin s k = due k (25*s) ∧
  ((cash s k = 180000*k ∧ coin s k = 0) ∨
   (cash s k = 0 ∧ coin s k = 9*s) ∨
   (cash s k = 500000*k-400*s ∧ coin s k = 25*s-20000*k))

def admissible : Prop :=
  valid 500 1 ∧ valid 1600 1 ∧ band 800 20000 ∧ band 1250 20000 ∧
  gap (four 1000 1) 1 20000 = 20000000 ∧
  gap (fixedCash 800 1) 1 20000 = 1296000000 ∧
  gap (fixedCoin 1600 1) 1 25600 = 43200

def step (s p : Int) : List Int :=
  [-400*low s 1,400*high s 1,25*low s 1,-16*high s 1,cash s 1,coin s 1,
   due 1 p,value (four s 1) p,gap (four s 1) 1 p,
   gap (fixedCash s 1) 1 p,gap (fixedCoin s 1) 1 p]

end Dfx
