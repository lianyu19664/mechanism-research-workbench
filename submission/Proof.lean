theorem Task.prove : InverseExpiry.sharp := by
  have mag (z : Int) :
      (0 ≤ InverseExpiry.magnitude z ∧ z ≤ InverseExpiry.magnitude z ∧
        -z ≤ InverseExpiry.magnitude z) ∧
      (InverseExpiry.magnitude z = z ∨ InverseExpiry.magnitude z = -z) := by
    have hn : 0 ≤ InverseExpiry.magnitude z := by
      change 0 ≤ (z.natAbs : Int)
      omega
    have he : InverseExpiry.magnitude z = z ∨ InverseExpiry.magnitude z = -z := by
      cases z with
      | ofNat i => exact Or.inl rfl
      | negSucc i => exact Or.inr rfl
    exact ⟨by omega, he⟩
  have prod (k z : Int) :
      k * z = InverseExpiry.magnitude k * InverseExpiry.magnitude z ∨
      k * z = -(InverseExpiry.magnitude k * InverseExpiry.magnitude z) := by
    rcases (mag k).2 with hk | hk <;> rcases (mag z).2 with hz | hz <;>
      simp [hk, hz, Int.neg_mul, Int.mul_neg, Int.neg_neg]
  have band (n p r w a y j : Int)
      (hn : 0 ≤ n) (hr : 0 ≤ r) (ha : 0 ≤ a) (hy : 0 ≤ y) (hyw : y ≤ w)
      (hj : j = a * y ∨ j = -(a * y)) :
      -(a * w) - n * min p (r * w) ≤ j - n * min p (r * y) ∧
      (j - n * min p (r * y) ≤ 0 ∨
       j - n * min p (r * y) ≤ a * w - n * min p (r * w)) := by
    have hs := Int.mul_le_mul_of_nonneg_left hyw ha
    have hs0 := Int.mul_nonneg ha hy
    have hprice := Int.mul_le_mul_of_nonneg_left hyw hr
    by_cases hcap : p ≤ r * y
    · have hw : p ≤ r * w := by omega
      rw [Int.min_eq_left hcap, Int.min_eq_left hw]
      omega
    · have hactive : r * y ≤ p := by omega
      rw [Int.min_eq_right hactive]
      have hfee : r * y ≤ min p (r * w) ∧ min p (r * w) ≤ r * w := by
        by_cases hw : p ≤ r * w
        · rw [Int.min_eq_left hw]
          omega
        · rw [Int.min_eq_right (show r * w ≤ p by omega)]
          omega
      have hlow := Int.mul_le_mul_of_nonneg_left hfee.1 hn
      have hupp := Int.mul_le_mul_of_nonneg_left hfee.2 hn
      rw [← Int.mul_assoc n r y] at hlow ⊢
      rw [← Int.mul_assoc n r w] at hupp
      constructor
      · omega
      · by_cases h : a ≤ n * r
        · left
          have := Int.mul_le_mul_of_nonneg_right h hy
          omega
        · right
          have hd : 0 ≤ a - n * r := by omega
          have hdiff := Int.mul_le_mul_of_nonneg_left hyw hd
          rw [Int.sub_mul, Int.sub_mul] at hdiff
          omega
  have worst (s u h b f j : Int)
      (hf : -s - u ≤ f ∧ (f ≤ 0 ∨ f ≤ s - u)) (hj : j = s ∨ j = -s) :
      let B := s + max s u +
        InverseExpiry.magnitude (b - (InverseExpiry.twice h - u - min s u))
      InverseExpiry.magnitude (InverseExpiry.twice (h + f) - b) ≤ B ∧
      (B ≤ InverseExpiry.magnitude (InverseExpiry.twice h - b) ∨
       B ≤ InverseExpiry.magnitude (InverseExpiry.twice (h + (-j - u)) - b) ∨
       B ≤ InverseExpiry.magnitude (InverseExpiry.twice (h + (j - u)) - b)) := by
    dsimp only [InverseExpiry.twice]
    have hm : (s ≤ u ∧ max s u = u ∧ min s u = s) ∨
        (u ≤ s ∧ max s u = s ∧ min s u = u) := by
      by_cases he : s ≤ u
      · exact Or.inl ⟨he, Int.max_eq_right he, Int.min_eq_left he⟩
      · have he' : u ≤ s := by omega
        exact Or.inr ⟨he', Int.max_eq_left he', Int.min_eq_right he'⟩
    constructor
    · have hb := (mag (b - (h + h - u - min s u))).1
      have hx := (mag (h + f + (h + f) - b)).2
      omega
    · have hb := (mag (b - (h + h - u - min s u))).2
      have h0 := (mag (h + h - b)).1
      have hl := (mag (h + (-j - u) + (h + (-j - u)) - b)).1
      have hr := (mag (h + (j - u) + (h + (j - u)) - b)).1
      omega
  have linear (n m g a d v z fee : Int) :
      n * g * z - fee - (m * g * z - m * (a * v + d * (v - z))) =
      m * (a + d) * v + ((n * g - m * (g + d)) * z - fee) := by
    simp only [Int.mul_add, Int.add_mul, Int.mul_sub, Int.sub_mul, Int.mul_assoc]
    omega
  unfold InverseExpiry.sharp
  intro n m g c t r a d v w x b legal
  unfold InverseExpiry.legal at legal
  obtain ⟨hn, hm, hg, hc, ht, hr, ha, hd, hw, hv, hx, hx'⟩ := legal
  let k := n * g - m * (g + d)
  let p := min c t * v
  let H := m * (a + d) * v
  have price (z : Int) :
      InverseExpiry.loss n m g c t r a d v z b false =
      InverseExpiry.magnitude (InverseExpiry.twice
        (H + (k * z - n * min p (r * InverseExpiry.magnitude z))) - b) := by
    exact congrArg (fun q => InverseExpiry.magnitude (InverseExpiry.twice q - b))
      (linear n m g a d v z (n * min p (r * InverseExpiry.magnitude z)))
  have hp : 0 ≤ p := by
    have hct : 0 ≤ min c t := by
      by_cases he : c ≤ t
      · rw [Int.min_eq_left he]
        omega
      · rw [Int.min_eq_right (show t ≤ c by omega)]
        omega
    exact Int.mul_nonneg hct (show 0 ≤ v by omega)
  have hwpos : InverseExpiry.magnitude w = w := by
    have := mag w
    omega
  have hwneg : InverseExpiry.magnitude (-w) = w := by
    have := mag (-w)
    omega
  have hzero : InverseExpiry.magnitude 0 = 0 := rfl
  have hy : InverseExpiry.magnitude x ≤ w := by
    have := (mag x).2
    omega
  have hj := prod k w
  rw [hwpos] at hj
  have hf := band n p r w (InverseExpiry.magnitude k) (InverseExpiry.magnitude x)
    (k * x) (by omega) (by omega) (mag k).1.1 (mag x).1.1 hy (prod k x)
  have hbound := worst (InverseExpiry.magnitude k * w) (n * min p (r * w)) H b
    (k * x - n * min p (r * InverseExpiry.magnitude x)) (k * w) hf hj
  unfold InverseExpiry.good
  rw [price x, price 0, price (-w), price w, hzero, hwneg, hwpos,
    Int.mul_zero r, Int.min_eq_right hp, Int.mul_zero n, Int.mul_zero k,
    Int.sub_zero (0 : Int), Int.add_zero H, Int.mul_neg k w]
  exact hbound
