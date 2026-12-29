import Init
set_option autoImplicit false
namespace Electra
def domain (w x : Nat) : Prop := 200 ≤ w ∧ w ≤ 11000 ∧ x ≤ 2500
def unitPenalty (w : Nat) : Nat := if w ≤ 10000 then w else 10000
def bill (w : Nat) := 32 * unitPenalty w
def gweiBill (w : Nat) : Nat :=
  (min (3 * (20 * w * 1000000000)) 600000000000000 / (600000000000000 / 1000000000)) * (32000000000 / 1000000000)
def low (w x : Nat) := 320000 - x - bill w
def high (w x : Nat) := 320000 + x - bill w
def total (w x : Nat) := 32 * (low w x + high w x)
def step (w x : Nat) : List Nat := [low w x,high w x,total w x,20480000 - total w x]
def same : Prop := ∀ w x : Nat, domain w x → total w x = total w 0
def failure : Prop := ∃ w x : Nat, domain w x ∧ total w x ≠ total w 0
def guarantee (w : Nat) : Prop := ∀ x : Nat, x ≤ 2500 → 50000 ≤ total w x
def admissible : Prop :=
  domain 9990 0 ∧ domain 9990 2500 ∧
  32 * (317500 + 322500) = 20480000 ∧ 317500 + 2500 = 320000 ∧
  322500 ≤ 320000 + 12500 ∧ 20 * 9990 ≥ 2048 ∧
  4096 + 4096 = 8192 ∧ 292 * 2048 + 1984 = 600000 ∧
  step 9990 0 = [320,320,20480,20459520] ∧
  step 9990 2500 = [0,2820,90240,20389760]
end Electra
