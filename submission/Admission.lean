theorem Task.admit : FeeCap.admissible := by
  exact ⟨300, 7, [10, 500], by unfold FeeCap.legal; decide⟩
