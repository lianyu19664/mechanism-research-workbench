import Init
set_option autoImplicit false
namespace OptionBands

def legal (p : Nat) : Prop := 100000000 ≤ p ∧ p ≤ 30000000000

def margin (short long : Nat) : Nat :=
  (long - short) * 1000000000000000000000000000 / long

def numerator (p low high : Nat) : Nat :=
  (p - low - (p - high)) * 1000000000000000000000000000

def a (p : Nat) := numerator p 6000000000 10000000000
def b (p : Nat) := numerator p 16000000000 20000000000
def credit (x p : Nat) := x / p / 1000000000
def writer (m x p : Nat) := (m * 1000000000 - x / p) / 1000000000
def total (p : Nat) := credit (a p) p + credit (b p) p

def covered (m x p : Nat) : Prop :=
  x / p ≤ m * 1000000000 ∧
  credit x p + writer m x p ≤ m ∧ m ≤ credit x p + writer m x p + 1

def admissible : Prop :=
  legal 10000000000 ∧ legal 16000000000 ∧ legal 20000000000 ∧
  margin 10000000000 6000000000 = 0 ∧ margin 20000000000 16000000000 = 0 ∧
  margin 6000000000 10000000000 = 400000000000000000 * 1000000000 ∧
  margin 16000000000 20000000000 = 200000000000000000 * 1000000000

def connected : Prop :=
  ∀ x y z : Nat, legal x → legal y → legal z → x < y → y < z →
    300000000000000000 ≤ total x → 300000000000000000 ≤ total z →
    300000000000000000 ≤ total y

def failure : Prop :=
  ∃ x y z : Nat, legal x ∧ legal y ∧ legal z ∧ x < y ∧ y < z ∧
    300000000000000000 ≤ total x ∧ 300000000000000000 ≤ total z ∧
    total y < 300000000000000000

def bands : Prop :=
  ∀ p : Nat, legal p →
    (300000000000000000 ≤ total p ↔
      (8571428572 ≤ p ∧ p ≤ 13333333333) ∨ (17142857143 ≤ p ∧ p ≤ 26666666666))

def budget : Prop :=
  ∀ c : Nat, 0 < c →
    ((∃ p : Nat, legal p ∧ 10 * c ≤ total p) ↔ c ≤ 40000000000000000)

def tick (h l : Int) : Nat := (16000000000 + h * 160000 + l).toNat
def step (h l : Int) : List Nat :=
  let p := tick h l
  let u := credit (a p) p
  let v := credit (b p) p
  let r := writer 400000000000000000 (a p) p
  let s := writer 200000000000000000 (b p) p
  [p, u / 1000000000, u % 1000000000, v / 1000000000, v % 1000000000,
   (u + v) / 1000000000, (u + v) % 1000000000,
   r / 1000000000, r % 1000000000, s / 1000000000, s % 1000000000,
   600000000000000000 - (u + v + r + s), if 300000000000000000 ≤ u + v then 1 else 0]

end OptionBands

namespace OptionBands

def window (k m r : Nat) : Prop :=
  100000000 + r ≤ m ∧ m + r ≤ 30000000000 ∧
  ∀ p : Nat, m ≤ p + r → p ≤ m + r → k ≤ total p

def netWindow (premium fees reserve refund charge m r : Nat) : Prop :=
  0 < premium ∧ refund ≤ reserve ∧
  100000000 + r ≤ m ∧ m + r ≤ 30000000000 ∧
  ∀ p : Nat, m ≤ p + r → p ≤ m + r →
    10 * (premium + fees + reserve) + charge ≤ total p + refund

def costLaw (premium fees reserve refund charge : Nat) : Prop :=
  ((∃ m : Nat, netWindow premium fees reserve refund charge m 3000000000) ↔
    0 < premium ∧ refund ≤ reserve ∧
    10 * (premium + fees + reserve) + charge ≤ 333333333333333332 + refund) ∧
  (∀ m r : Nat, 3000000000 ≤ r →
    333333333333333332 + refund ≤ 10 * (premium + fees + reserve) + charge →
    (netWindow premium fees reserve refund charge m r ↔
      0 < premium ∧ refund ≤ reserve ∧
      10 * (premium + fees + reserve) + charge = 333333333333333332 + refund ∧
      m = 21000000000 ∧ r = 3000000000))

def windowLaw : Prop :=
  ∀ premium fees reserve refund charge : Nat, costLaw premium fees reserve refund charge

def windowFailure : Prop :=
  ∃ premium fees reserve refund charge : Nat, ¬ costLaw premium fees reserve refund charge

end OptionBands
