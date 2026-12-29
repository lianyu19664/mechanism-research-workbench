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
namespace Routing
def feesAt (a q x : Nat) : Nat := (if x = 0 then 0 else a) + (if q = x then 0 else 10)
def netAt (a q x : Nat) : Nat := gross x + (q-x) - feesAt a q x
def maxAt (a q : Nat) : Nat :=
  ((List.range (q+1)).map (fun x => if feasible q x then netAt a q x else 0)).foldl Nat.max 0
def monotoneAt (a : Nat) : Prop := ∀ q : Nat, 1 ≤ q → q ≤ 350 → maxAt a q ≤ maxAt a (q+1)
def feeThreshold : Prop := ∀ a : Nat, monotoneAt a ↔ a ≤ 41
def feeAdmissible : Prop :=
  feasible 350 0 ∧ feasible 350 200 ∧ feasible 351 200 ∧ ¬ feasible 351 0 ∧
  netAt 41 350 0 = 340 ∧ netAt 41 351 200 = 340 ∧ netAt 42 351 200 = 339
def edge (a : Nat) : Nat × Nat := (maxAt a 350, maxAt a 351)
def feeEdges : Prop :=
  edge 0 = (380,381) ∧ edge 39 = (341,342) ∧ edge 40 = (340,341) ∧
  edge 41 = (340,340) ∧ edge 42 = (340,339) ∧ edge 45 = (340,336) ∧
  edge 380 = (340,1) ∧ edge 381 = (340,0) ∧ edge 382 = (340,0)
end Routing

def Routing.feeThresholdFailure : Prop := ¬ Routing.feeThreshold
