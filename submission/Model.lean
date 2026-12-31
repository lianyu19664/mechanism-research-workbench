import Init
namespace FeeCap

def unused (cap rate : Nat) (xs : List Nat) : Nat :=
  (xs.map (fun x => if rate * x ≤ cap then cap - rate * x else 0)).sum

def excess (cap rate : Nat) (xs : List Nat) : Nat :=
  (xs.map (fun x => if cap ≤ rate * x then rate * x - cap else 0)).sum

def step (cap rate : Nat) (xs : List Nat) (alternative : Bool) : Nat :=
  if alternative then min (cap * xs.length) (rate * xs.sum) else (xs.map (fun x => min cap (rate * x))).sum

def trace (cap rate : Nat) (xs : List Nat) (alternative : Bool) : List Nat :=
  (List.range (xs.length + 1)).map (fun n => step cap rate (xs.take n) alternative)

def legal (cap rate : Nat) (xs : List Nat) : Prop :=
  0 < cap ∧ 0 < rate ∧ xs ≠ []

def good (cap rate : Nat) (xs ys : List Nat) : Prop :=
  ys.getLastD 0 + min (unused cap rate xs) (excess cap rate xs) = min (cap * xs.length) (rate * xs.sum)

end FeeCap
namespace FeeCap

def admissible : Prop := ∃ (cap rate : Nat) (xs : List Nat), legal cap rate xs

def left : Prop := ∀ (cap rate : Nat) (xs : List Nat), legal cap rate xs → (trace cap rate xs false).getLastD 0 + unused cap rate xs = cap * xs.length
def right : Prop := ∀ (cap rate : Nat) (xs : List Nat), legal cap rate xs → (trace cap rate xs false).getLastD 0 + excess cap rate xs = rate * xs.sum
def balance : Prop :=
  ∀ (cap rate : Nat) (xs : List Nat), legal cap rate xs → good cap rate xs (trace cap rate xs false)

def failure : Prop := ¬ balance

end FeeCap
