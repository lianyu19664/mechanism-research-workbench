theorem Task.admit : InverseExpiry.admissible := by
  exact ⟨1000, 1000, 10000, 2, 3, 700, 0, 1, 3500, 20, 0, by unfold InverseExpiry.legal; decide⟩
