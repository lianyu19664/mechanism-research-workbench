import Init

namespace PayDual

def total {I : Type} (c : I → Int) : List I → Int
  | [] => 0
  | i :: xs => c i + total c xs

def score {S : Type} (f : S → Int) : List (S × Nat) → Int
  | [] => 0
  | t :: ws => (t.2 : Int) * f t.1 + score f ws

private theorem mono {S : Type} {f g : S → Int} (h : ∀ s, f s ≤ g s)
    (ws : List (S × Nat)) : score f ws ≤ score g ws := by
  induction ws with
  | nil => exact Int.le_refl _
  | cons t _ ih =>
    exact Int.add_le_add (Int.mul_le_mul_of_nonneg_left (h t.1) (Int.natCast_nonneg t.2)) ih

private theorem add {S : Type} (f g : S → Int) (ws : List (S × Nat)) :
    score (fun s => f s + g s) ws = score f ws + score g ws := by
  induction ws with
  | nil => simp [score]
  | cons _ _ ih =>
    simp only [score, Int.mul_add, ih]
    omega

private theorem zero {S : Type} (ws : List (S × Nat)) :
    score (fun _ => 0) ws = 0 := by
  induction ws with
  | nil => rfl
  | cons _ _ ih => simp [score, ih]

theorem weakDual {I S : Type} (ws : List (S × Nat)) (pay : I → S → Int)
    (cost : I → Int) (unitBound : ∀ i, score (pay i) ws ≤ cost i)
    (xs : List I) (due : S → Int)
    (cover : ∀ s, due s ≤ total (fun i => pay i s) xs) :
    score due ws ≤ total cost xs := by
  have agg : ∀ ys : List I, score (fun s => total (fun i => pay i s) ys) ws ≤ total cost ys := by
    intro ys
    induction ys with
    | nil =>
      change score (fun _ => 0) ws ≤ 0
      exact Int.le_of_eq (zero ws)
    | cons i ys ih =>
      change score (fun s => pay i s + total (fun j => pay j s) ys) ws ≤ cost i + total cost ys
      rw [add (pay i) (fun s => total (fun j => pay j s) ys) ws]
      exact Int.add_le_add (unitBound i) ih
  exact Int.le_trans (mono cover ws) (agg xs)

end PayDual
