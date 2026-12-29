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

namespace Electra

def band (l u a b : Nat) : Prop :=
  200 ≤ l ∧ l ≤ u ∧ u ≤ 11000 ∧ a ≤ b ∧ b ≤ 2500

def settle (w x q k r : Nat) : Prop :=
  ∃ t c d : Nat, t ≤ k ∧ t ≤ 32 * high w x - 32 * q ∧
    t ≤ 32 * q - 32 * low w x ∧ c + d ≤ r ∧
    32 * q ≤ 32 * low w x + t + c ∧
    32 * q + t ≤ 32 * high w x + d

def secure (l u a b q k r : Nat) : Prop :=
  ∀ w y : Nat, l ≤ w → w ≤ u → a ≤ y → y ≤ b → settle w y q k r

def residue (w : Nat) := 320000 - bill w
def pooled (u a q : Nat) := 64 * q - total u a
def localGap (u b q : Nat) := 32 * q - 32 * low u b
def transferLimit (u a b q : Nat) := localGap u b q - pooled u a q
def capital (u a b q k : Nat) := pooled u a q + (transferLimit u a b q - k)
def ceiling (u a b k r : Nat) :=
  min ((total u a + r) / 64) ((32 * low u b + k + r) / 32)
def netFirst (u q : Nat) := 64 * q - 64 * residue u

def firstOffset (l s : Nat) :=
  if s ≤ 64 * residue l then 0 else s / 32 - residue l
def lastOffset (l s : Nat) :=
  if s ≤ 64 * residue l then min 2500 (residue l) else s / 32 - residue l
def byTotal (l u s q k r : Nat) : Prop :=
  ∀ w y : Nat, l ≤ w → w ≤ u → y ≤ 2500 → total l y = s → settle w y q k r
def byGroups (l u p z q k r : Nat) : Prop :=
  ∀ w y : Nat, l ≤ w → w ≤ u → y ≤ 2500 →
    low l y = p → high l y = z → settle w y q k r
def coarseCapital (l u s q k : Nat) :=
  capital u (firstOffset l s) (lastOffset l s) q k

def reserveFrontier (l u a b q k r : Nat) : Prop :=
  (secure l u a b q k r ↔ capital u a b q k ≤ r) ∧
  (secure l u a b q k r ↔ q ≤ ceiling u a b k r) ∧
  (secure l u a b q k r ↔ settle u a q k r ∧ settle u b q k r) ∧
  ((∃ m : Nat, secure l u a b q m r) ↔ pooled u a q ≤ r) ∧
  (capital u a b q k = pooled u a q ↔ transferLimit u a b q ≤ k) ∧
  transferLimit u a b q ≤ 80000 ∧
  capital u a b q k ≤ netFirst u q + 80000 ∧
  netFirst u q ≤ capital u a b q k + 80000

def observationFrontier (l u x q k r : Nat) : Prop :=
  (byTotal l u (total l x) q k r ↔ coarseCapital l u (total l x) q k ≤ r) ∧
  (byGroups l u (low l x) (high l x) q k r ↔ capital u x x q k ≤ r) ∧
  capital u x x q k ≤ coarseCapital l u (total l x) q k ∧
  coarseCapital l u (total l x) q k ≤ capital u x x q k + 80000

def reserveLaw : Prop :=
  ∀ l u a b x q k r : Nat, band l u a b → x ≤ 2500 →
    reserveFrontier l u a b q k r ∧ observationFrontier l u x q k r
def reserveFailure : Prop :=
  ∃ l u a b x q k r : Nat, band l u a b ∧ x ≤ 2500 ∧
    ¬ (reserveFrontier l u a b q k r ∧ observationFrontier l u x q k r)
end Electra
