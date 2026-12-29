import Init
set_option autoImplicit false
namespace Routing
def gross (x : Nat) : Nat := (997*x*1440)/(997*1000+997*x)
def fees (q x : Nat) := (if x = 0 then 0 else 45) + (if q = x then 0 else 10)
def feasible (q x : Nat) : Prop := x ≤ q ∧ q-x ≤ 350
instance (q x : Nat) : Decidable (feasible q x) := by unfold feasible; infer_instance
def net (q x : Nat) := gross x + (q-x) - fees q x
-- Top of forced fills under an outside option paying zero.
def maxFill (q : Nat) : Nat :=
  ((List.range (q+1)).map (fun x => if feasible q x then net q x else 0)).foldl Nat.max 0
def monotone : Prop := ∀ q : Nat, 1 ≤ q → q ≤ 350 → maxFill q ≤ maxFill (q+1)
def failure : Prop := ∃ q : Nat, 1 ≤ q ∧ q ≤ 350 ∧ maxFill (q+1) < maxFill q
def step (q x : Nat) : List Nat := [gross x,q-x,fees q x,net q x,if feasible q x then 1 else 0]
def admissible : Prop := feasible 350 0 ∧ feasible 351 200 ∧ ¬ feasible 351 0 ∧ net 350 0 = 340 ∧ net 351 200 = 336
end Routing
