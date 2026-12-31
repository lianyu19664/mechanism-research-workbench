namespace FeeCap

def admissible : Prop := ∃ (cap rate : Nat) (xs : List Nat), legal cap rate xs

def left : Prop := ∀ (cap rate : Nat) (xs : List Nat), legal cap rate xs → (trace cap rate xs false).getLastD 0 + unused cap rate xs = cap * xs.length
def right : Prop := ∀ (cap rate : Nat) (xs : List Nat), legal cap rate xs → (trace cap rate xs false).getLastD 0 + excess cap rate xs = rate * xs.sum
def balance : Prop :=
  ∀ (cap rate : Nat) (xs : List Nat), legal cap rate xs → good cap rate xs (trace cap rate xs false)

def failure : Prop := ¬ balance

end FeeCap
