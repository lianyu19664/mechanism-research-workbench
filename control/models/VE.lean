import Init
set_option autoImplicit false
namespace VeExpiry

def legal (c k : Nat) : Prop := c ≤ 100 ∧ k ≤ 100
def reset (c k : Nat) : Nat := if c ≤ k then c else k
def first (c k : Nat) : Nat := 110 + 5*c + 6*reset c k
def finalPay (c k : Nat) : Nat := first c k + 5*(100-c)
def urgent (c k : Nat) : Prop := legal c k ∧ c ≤ 30 ∧ 380 ≤ first c k
def neutral : Prop :=
  ∀ c d k : Nat, legal c k → legal d k → finalPay c k = finalPay d k
def failure : Prop :=
  ∃ c d k : Nat, legal c k ∧ legal d k ∧ finalPay c k ≠ finalPay d k
def deadline : Prop :=
  ∀ k : Nat, k ≤ 100 → ((∃ c : Nat, urgent c k) ↔ 20 ≤ k)
def caps : Prop :=
  (∀ c k : Nat, legal c k → 610 ≤ finalPay c k ∧ finalPay c k ≤ 1210) ∧
  (∀ c k : Nat, urgent c k → 730 ≤ finalPay c k ∧ finalPay c k ≤ 790) ∧
  (urgent 30 20 ∧ finalPay 30 20 = 730) ∧
  (urgent 30 30 ∧ finalPay 30 30 = 790) ∧
  (legal 0 100 ∧ finalPay 0 100 = 610) ∧
  (legal 100 100 ∧ finalPay 100 100 = 1210)
def robust : Prop :=
  (∀ c : Nat, c ≤ 100 → finalPay c 0 = 610) ∧
  ¬ (∃ c : Nat, c ≤ 30 ∧ ∀ k : Nat, k ≤ 100 → urgent c k)
def price : Prop :=
  ∀ c k n p d : Nat, urgent c k → n ≤ finalPay c k → 2 ≤ d →
    (900+d)*10000 ≤ n*p → 11418 ≤ p
def window : Prop :=
  ∀ c k : Nat, legal c k → (urgent c k ↔ 25 ≤ c ∧ c ≤ 30 ∧ 50 ≤ c + k)
def fixedTime : Prop :=
  ∀ c : Nat, c ≤ 100 → ((∀ k : Nat, 20 ≤ k → k ≤ 100 → urgent c k) ↔ c = 30)
def guarantee : Prop :=
  ∀ p : Nat, (∀ k : Nat, 20 ≤ k → k ≤ 100 → 9020000 ≤ finalPay 30 k * p) ↔ 12357 ≤ p
def step (c k : Nat) : List Nat :=
  let x := reset c k
  let a := first c k
  let y := finalPay c k
  [1,0,100,500,if k ≤ c then 1 else 0,x,110+11*x,40,440,
   a,y-a,y,6050-y,y,0]
def admissible : Prop :=
  legal 0 0 ∧ legal 100 100 ∧ legal 0 100 ∧
  ¬ urgent 30 19 ∧ urgent 30 20 ∧ urgent 30 30 ∧ ¬ urgent 31 100

end VeExpiry
