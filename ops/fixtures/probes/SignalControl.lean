import Init
set_option autoImplicit false

-- Negative control for pre-screening only. Its forecast is exogenous.
namespace SignalControl

abbrev R := Bool × Int × Int
abbrev F := Bool → Option Bool

def d (r : R) : Int := r.2.1 - r.2.2

def g (c : Nat) (a : Option Bool) (z : Int) : Int :=
  match a with
  | none => 0
  | some b => (if b then z else -z) - (c : Int)

def V (c : Nat) (f : F) (x : List R) : Int :=
  x.foldl (fun acc r => acc + g c (f r.1) (d r)) 0

def H (p q l u : Nat) (x : List R) : Prop :=
  x ≠ [] ∧
  List.Perm (x.map (fun r => r.2)) (x.map (fun r => (r.2.2, r.2.1))) ∧
  (∀ r ∈ x, l ≤ (d r).natAbs ∧ (d r).natAbs ≤ u) ∧
  q * (x.filter (fun r => r.1 != decide (0 < d r))).length ≤ p * x.length

def P1 : Prop :=
  ∀ p q l u c : Nat, 0 < q → p ≤ q → 0 < l → l ≤ u →
    ((∃ f : F, ∀ x : List R, H p q l u x →
        ∀ a : Option Bool, V c (fun _ => a) x < V c f x) ↔
      p * u + q * c < (q - p) * l)

def pair : List R := [(true,4,0), (false,0,4)]
def sample (u : Int) : List R :=
  pair ++ pair ++ pair ++ [(true,0,u), (false,u,0)]

example : V 1 some (sample 6) = 4 := by decide
example : V 1 some (sample 8) = 0 := by decide
example : V 1 some (sample 9) = -2 := by decide
#eval V 1 some (sample 8)

end SignalControl
