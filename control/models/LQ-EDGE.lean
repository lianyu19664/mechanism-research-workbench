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
def step (d z : Nat) : List Nat :=
  if d/2 < z then [2,0,0,0,0,0] else
  if dustOK d z then [0,d/2,debt d z,collateral d z,if healthy d z then 1 else 0,penalty d z]
  else [1,0,0,0,0,0]
def admissible : Prop :=
  initial 2800 ∧ initial 3360 ∧ exitOK 2800 1400 ∧ exitOK 3360 600 ∧
  ¬ dustOK 2800 500 ∧ dustOK 3360 680 ∧ ¬ dustOK 3360 681
end Liquidation

def Liquidation.edgeLaw : Prop :=
  (∀ d z : Nat, Liquidation.least d z ↔ Liquidation.initial d ∧ z = (if d < 3112 then d / 2 else (5 * d + 27) / 28)) ∧
  (∀ d e z w : Nat, d < e → Liquidation.least d z → Liquidation.least e w → (Liquidation.penalty e w < Liquidation.penalty d z ↔ d < 3112 ∧ 3112 ≤ e ∧ 19 * e + 28 ≤ 28 * d)) ∧
  (∀ d e z w : Nat, d < e → Liquidation.least d z → Liquidation.least e w → Liquidation.penalty d z ≤ Liquidation.penalty e w + 7984 ∧ (Liquidation.penalty d z = Liquidation.penalty e w + 7984 ↔ d = 3110 ∧ e = 3112)) ∧
  (Liquidation.least 3110 1555 ∧ Liquidation.least 3112 556 ∧ Liquidation.penalty 3110 1555 = 24880 ∧ Liquidation.penalty 3112 556 = 16896)

namespace Liquidation

def edgeLawFailure : Prop :=
  (∃ d z : Nat, ¬ (least d z ↔
    initial d ∧ z = (if d < 3112 then d / 2 else (5 * d + 27) / 28))) ∨
  (∃ d e z w : Nat, d < e ∧ least d z ∧ least e w ∧
    ¬ (penalty e w < penalty d z ↔ d < 3112 ∧ 3112 ≤ e ∧ 19 * e + 28 ≤ 28 * d)) ∨
  (∃ d e z w : Nat, d < e ∧ least d z ∧ least e w ∧
    (penalty e w + 7984 < penalty d z ∨
      ¬ (penalty d z = penalty e w + 7984 ↔ d = 3110 ∧ e = 3112))) ∨
  ¬ (least 3110 1555 ∧ least 3112 556 ∧
      penalty 3110 1555 = 24880 ∧ penalty 3112 556 = 16896)

end Liquidation
