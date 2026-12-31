import Init
set_option autoImplicit false
namespace Routing
def gross (x : Nat) : Nat := (997*x*1440)/(997*1000+997*x)
def fees (q x : Nat) := (if x = 0 then 0 else 45) + (if q = x then 0 else 10)
def feasible (q x : Nat) : Prop := x ≤ q ∧ q-x ≤ 350
instance (q x : Nat) : Decidable (feasible q x) := by unfold feasible; infer_instance
def net (q x : Nat) := gross x + (q-x) - fees q x
def step (q x : Nat) : List Nat := [gross x,q-x,fees q x,net q x,if feasible q x then 1 else 0]
def feesAt (a q x : Nat) : Nat := (if x = 0 then 0 else a) + (if q = x then 0 else 10)
def netAt (a q x : Nat) : Nat := gross x + (q-x) - feesAt a q x
def feeAdmissible : Prop :=
  feasible 350 0 ∧ feasible 351 200 ∧ ¬ feasible 351 0 ∧
  feesAt 45 0 0 = 0 ∧ feesAt 45 350 0 = 10 ∧
  feesAt 45 200 200 = 45 ∧ feesAt 45 351 200 = 55

def order (q x : Nat) : Prop := q ≤ 351 ∧ feasible q x

def credit (d v : Int) (q x : Nat) : Int :=
  (netAt 45 q x : Int) * d + (351 - (q : Int)) * v

def marked (d v h : Int) (q x : Nat) : Int :=
  credit d v q x - (if q = 351 then 0 else h)

def carry (d v : Int) : Int :=
  max (max (351 * v) (195 * d + 151 * v)) (max (229 * d + 116 * v) (340 * d + v))

def top (d v h : Int) : Int := max (336 * d) (carry d v - h)

def vertex (q x : Nat) : Prop :=
  (q = 0 ∧ x = 0) ∨ (q = 200 ∧ x = 200) ∨
  (q = 235 ∧ x = 235) ∨ (q = 350 ∧ x = 0)

def keepChoice (d v : Int) (q x : Nat) : Prop :=
  (q = 0 ∧ x = 0 ∧ 39 * d ≤ 40 * v) ∨
  (q = 200 ∧ x = 200 ∧ 34 * d ≤ 35 * v ∧ 40 * v ≤ 39 * d) ∨
  (q = 235 ∧ x = 235 ∧ 111 * d ≤ 115 * v ∧ 35 * v ≤ 34 * d) ∨
  (q = 350 ∧ x = 0 ∧ 115 * v ≤ 111 * d)

def choice (d v h : Int) (q x : Nat) : Prop :=
  (q = 351 ∧ x = 200 ∧ carry d v ≤ 336 * d + h) ∨
  (336 * d + h ≤ carry d v ∧ keepChoice d v q x)

def optimum (d v h : Int) (q x : Nat) : Prop :=
  order q x ∧ ∀ t y : Nat, order t y → marked d v h t y ≤ marked d v h q x

def deferAt (d v h : Int) : Prop :=
  (∀ q x : Nat, order q x → marked d v h q x ≤ top d v h) ∧
  (∃ q x : Nat, order q x ∧ marked d v h q x = top d v h) ∧
  (∀ q x : Nat, optimum d v h q x ↔ choice d v h q x) ∧
  ((∃ q x : Nat, order q x ∧ q < 351 ∧ 336 * d < marked d v h q x) ↔
    h < carry d v - 336 * d)

def deferLaw : Prop := ∀ d v h : Int, 0 < d → 0 ≤ h → deferAt d v h

def deferFailure : Prop := ∃ d v h : Int, 0 < d ∧ 0 ≤ h ∧ ¬ deferAt d v h

end Routing
