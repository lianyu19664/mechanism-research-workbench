import Init
namespace InverseExpiry

def legal (n m g c t r a d v w x : Int) : Prop :=
  0 < n ∧ 0 < m ∧ 0 < g ∧ 0 < c ∧ 0 < t ∧ 0 < r ∧ 0 ≤ a ∧ 0 ≤ d ∧
  0 < w ∧ w < v ∧ -w ≤ x ∧ x ≤ w

def exercise (c t r v intrinsic : Int) : Int :=
  min (c * v) (min (t * v) (r * intrinsic))

def gross (n m g x : Int) (future : Bool) : Int :=
  if future then m * g * x else n * g * (max x 0 - max (-x) 0)

def step (n m g c t r a d v x : Int) (future : Bool) : Int :=
  gross n m g x future -
    (if future then m * (a * v + d * (v - x))
     else n * (exercise c t r v (max x 0) + exercise c t r v (max (-x) 0)))

def trace (n m g c t r a d v x : Int) (future : Bool) : List Int :=
  [0, gross n m g x future, step n m g c t r a d v x future]

def magnitude (z : Int) : Int := max z (-z)

def twice (z : Int) : Int := z + z

def loss (n m g c t r a d v x b : Int) (future : Bool) : Int :=
  magnitude (twice ((trace n m g c t r a d v x future).getLastD 0 -
    (trace n m g c t r a d v x true).getLastD 0) - b)

def good (n m g c t r a d v w x b : Int) (future : Bool) (budget : Int) : Prop :=
  loss n m g c t r a d v x b future ≤ budget ∧
  budget ≤ max (loss n m g c t r a d v 0 b future)
    (max (loss n m g c t r a d v (-w) b future) (loss n m g c t r a d v w b future))

def swing (n m g d w : Int) : Int := magnitude (n * g - m * (g + d)) * w

def wing (n c t r v w : Int) : Int := n * min (min c t * v) (r * w)

end InverseExpiry
