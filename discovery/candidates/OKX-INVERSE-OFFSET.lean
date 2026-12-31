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
