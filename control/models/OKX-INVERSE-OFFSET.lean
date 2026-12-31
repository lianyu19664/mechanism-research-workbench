import Init
namespace InverseExpiry

def legal (n m g c t r a d v w x : Int) : Prop :=
  0 < n ∧ 0 < m ∧ 0 < g ∧ 0 < c ∧ 0 < t ∧ 0 < r ∧ 0 ≤ a ∧ 0 ≤ d ∧
  0 < w ∧ w < v ∧ -w ≤ x ∧ x ≤ w

def magnitude (z : Int) : Int := Int.ofNat z.natAbs

-- Equal strike, expiry and settlement price. At most one leg exercises.
def exercise (c t r v x : Int) : Int :=
  min (min c t * v) (r * magnitude x)

def gross (n m g x : Int) (future : Bool) : Int :=
  (if future then m else n) * g * x

def step (n m g c t r a d v x : Int) (future : Bool) : Int :=
  gross n m g x future -
    (if future then m * (a * v + d * (v - x))
     else n * exercise c t r v x)

def trace (n m g c t r a d v x : Int) (future : Bool) : List Int :=
  [0, gross n m g x future, step n m g c t r a d v x future]

def twice (z : Int) : Int := z + z

def loss (n m g c t r a d v x b : Int) (future : Bool) : Int :=
  magnitude (twice ((trace n m g c t r a d v x future).getLastD 0 -
    (trace n m g c t r a d v x true).getLastD 0) - b)

def good (n m g c t r a d v w x b : Int) (future : Bool) (budget : Int) : Prop :=
  loss n m g c t r a d v x b future ≤ budget ∧
  (budget ≤ loss n m g c t r a d v 0 b future ∨
   budget ≤ loss n m g c t r a d v (-w) b future ∨
   budget ≤ loss n m g c t r a d v w b future)

def swing (n m g d w : Int) : Int := magnitude (n * g - m * (g + d)) * w

def wing (n c t r v w : Int) : Int := n * min (min c t * v) (r * w)

end InverseExpiry
namespace InverseExpiry

def admissible : Prop :=
  ∃ n m g c t r a d v w x : Int, legal n m g c t r a d v w x

def sharp : Prop :=
  ∀ n m g c t r a d v w x b : Int, legal n m g c t r a d v w x →
    good n m g c t r a d v w x b false
      (swing n m g d w + max (swing n m g d w) (wing n c t r v w) +
       magnitude (b - (twice (m * (a + d) * v) - wing n c t r v w -
         min (swing n m g d w) (wing n c t r v w))))

def failure : Prop := ¬ sharp

end InverseExpiry
