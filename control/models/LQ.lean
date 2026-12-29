import Init
set_option autoImplicit false
namespace Liquidation
-- d,z in whole quote units. The witness uses even d, collateral/fee in cents.
def initial (d : Nat) : Prop :=
  2000 ≤ d ∧ d ≤ 3600 ∧ d % 2 = 0 ∧ 100000*d ≤ 85*11*109*d
def debt (d z : Nat) := d - (d / 2 + z)
def collateral (d z : Nat) := 109*d - 108*(d/2+z)
def dustOK (d z : Nat) : Prop :=
  debt d z = 0 ∨ (1000 ≤ debt d z ∧ 100000 ≤ collateral d z)
instance (d z : Nat) : Decidable (dustOK d z) := by unfold dustOK; infer_instance
def healthy (d z : Nat) : Prop := debt d z = 0 ∨ 1000 * debt d z ≤ 9 * collateral d z
instance (d z : Nat) : Decidable (healthy d z) := by unfold healthy; infer_instance
def exitOK (d z : Nat) : Prop := 0 < z ∧ z ≤ d/2 ∧ dustOK d z ∧ healthy d z
def least (d z : Nat) : Prop :=
  initial d ∧ exitOK d z ∧ ∀ w : Nat, exitOK d w → z ≤ w
def penalty (d z : Nat) := 8*(d/2+z)
def monotoneLoss : Prop :=
  ∀ d e z w : Nat, d < e → least d z → least e w → penalty d z ≤ penalty e w
def failure : Prop :=
  ∃ d e z w : Nat, d < e ∧ least d z ∧ least e w ∧ penalty e w < penalty d z
def step (d z : Nat) : List Nat :=
  if d/2 < z then [2,0,0,0,0,0] else
  if dustOK d z then [0,d/2,debt d z,collateral d z,if healthy d z then 1 else 0,penalty d z]
  else [1,0,0,0,0,0]
def admissible : Prop :=
  initial 2800 ∧ initial 3360 ∧ exitOK 2800 1400 ∧ exitOK 3360 600 ∧
  ¬ dustOK 2800 500 ∧ dustOK 3360 680 ∧ ¬ dustOK 3360 681
end Liquidation
