import Init
set_option autoImplicit false
namespace CTokenCash

-- One block of initial minting and borrowing, then one accrual after 1000000 blocks.
-- WAD rates per block. One million initial share atoms and one million underlying atoms.
def cash (b : Nat) := 1000000 - b
def rate (b : Nat) := 50000 * min b 800000 + 500000 * (b - 800000)
def quote (b : Nat) := b * (rate b * 3 / 4) / 1000000
def interest (b : Nat) := rate b * b / 1000000000000
def reserve (b : Nat) := interest b / 4
def assets (b : Nat) := 1000000 + interest b - reserve b
def amount (b q : Nat) := assets b * q / 1000000
def valid (b q : Nat) : Prop := b ≤ 810000 ∧ 1 ≤ q ∧ q ≤ 190000
def ok (b q : Nat) : Prop := valid b q ∧ amount b q ≤ cash b
instance (b q : Nat) : Decidable (ok b q) := by
  unfold ok valid
  infer_instance
def best (b m : Nat) : Prop :=
  ∃ q : Nat, ok b q ∧ amount b q = m ∧ ∀ r : Nat, ok b r → amount b r ≤ m
def monotone : Prop :=
  ∀ b d m n : Nat, b < d → quote b < quote d → amount b 190000 < amount d 190000 →
  best b m → best d n → m ≤ n
def failure : Prop :=
  ∃ b d m n : Nat, b < d ∧ quote b < quote d ∧ amount b 190000 < amount d 190000 ∧
  best b m ∧ best d n ∧ n < m
def peak : Prop :=
  ∀ b q : Nat, (ok b q ∧ amount b q = 194882) ↔
    (805105 ≤ b ∧ b ≤ 805118 ∧ q = 190000)
def admissible : Prop :=
  ok 805118 190000 ∧ ok 805121 189997 ∧ ¬ ok 805121 189998 ∧
  ¬ ok 805121 190000 ∧ cash 805121 ≥ 190000 ∧ rate 810000 ≤ 5000000000000
-- Input offsets fit the current two-word submission format. Domain checked in the adapter.
def step (d r : Nat) : List Nat :=
  let b := 810000 - d
  let q := 190000 - r
  [cash b, rate b, quote b, interest b, reserve b, assets b, amount b q,
   if ok b q then 1 else 0, if ok b q then amount b q else 0, if ok b q then r else 190000]
end CTokenCash

namespace CTokenCash
-- A fixed instruction is chosen before b. An adaptive instruction can read b once.
-- Each path still performs exactly one redeem(q). Fees and support are external.
def size (b : Nat) := min 190000 (((cash b + 1) * 1000000 - 1) / assets b)
def firstSize (b due fee support : Nat) :=
  ((due + fee - support) * 1000000 - 1) / assets b + 1
def liquid (b : Nat) := amount b (size b)
def committed (lo hi : Nat) := amount lo (size hi)
def observed (lo hi : Nat) := min (amount lo 190000) (liquid hi)
def covers (b q due fee support : Nat) : Prop :=
  ok b q ∧ ∀ f : Nat, f ≤ fee → due + f ≤ amount b q + support
def instruction (lo hi due fee support q : Nat) : Prop :=
  ∀ b : Nat, lo ≤ b → b ≤ hi → covers b q due fee support
def fixed (lo hi due fee support : Nat) : Prop :=
  ∃ q : Nat, instruction lo hi due fee support q
def adaptive (lo hi due fee support : Nat) : Prop :=
  ∀ b : Nat, lo ≤ b → b ≤ hi → ∃ q : Nat, covers b q due fee support
def thresholds (lo hi due fee support : Nat) : Prop :=
  (fixed lo hi due fee support ↔ due + fee ≤ committed lo hi + support) ∧
  (adaptive lo hi due fee support ↔ due + fee ≤ observed lo hi + support)
def sizingLaw : Prop :=
  ∀ lo hi due fee support : Nat, lo ≤ hi → hi ≤ 810000 → thresholds lo hi due fee support
def sizingFailure : Prop :=
  ∃ lo hi due fee support : Nat, lo ≤ hi ∧ hi ≤ 810000 ∧ ¬ thresholds lo hi due fee support
def sizingAdmissible : Prop :=
  admissible ∧ ok 800000 187500 ∧ amount 800000 187500 = 192000 ∧
  ok 807531 187500 ∧ ¬ ok 807531 187501 ∧ ¬ ok 807532 187500 ∧
  ok 807532 187498 ∧ ¬ ok 807532 187499 ∧
  ok 808000 187014 ∧ amount 808000 187014 = 192000 ∧
  ¬ ok 808001 187014 ∧ ok 808001 187013
end CTokenCash
