import Init
set_option autoImplicit false
namespace Funding
-- One day per interval. Rate units 10^-6. Funding receipts in 1/2000000 sUSD.
def mid (s : Int) := 3 * s
def terminal (s : Int) := mid s + mid (-s)
def amount (s p : Int) := 10 * mid s * p + 10 * (mid s + terminal s) * 2000
def path (s p : Int) : Prop := -1000 ≤ s ∧ s ≤ 1000 ∧ 1000 ≤ p ∧ p ≤ 3000
def endpoints : Prop :=
  ∀ s t p : Int, path s p → path t p → terminal s = terminal t → amount s p = amount t p
def failure : Prop :=
  ∃ s t p : Int, path s p ∧ path t p ∧ terminal s = terminal t ∧ amount s p ≠ amount t p
def step (s p : Int) : List Int := [mid s, terminal s, 10 * mid s * p, amount s p]
def admissible : Prop := path 100 2200 ∧ path (-100) 2200 ∧ terminal 100 = terminal (-100) ∧ amount 0 2200 = 0
end Funding

def Funding.skewLaw : Prop :=
  (∀ p b c t : Int, 1000 ≤ p → p ≤ 3000 → 0 ≤ b → 0 ≤ c + t → ((∃ s : Int, Funding.path s p ∧ 2 * (s.natAbs : Int) ≤ b ∧ t ≤ Funding.amount s p - c) ↔ 2 * ((t + c - 1) / (30 * (p + 2000)) + 1) ≤ min 2000 b)) ∧
  (∀ p b c r n d : Int, 1000 ≤ p → p ≤ 3000 → 0 ≤ b → 0 < r → 0 ≤ c → 0 < d → d ≤ n → ((∃ s : Int, Funding.path s p ∧ 2 * (s.natAbs : Int) ≤ b ∧ n * r ≤ (r + Funding.amount s p - c) * d) ↔ n * r ≤ (r + min 1000 (b / 2) * (30 * (p + 2000)) - c) * d) ∧ (n * r ≤ (r + min 1000 (b / 2) * (30 * (p + 2000)) - c) * d ↔ 2 * (((n - d) * r + c * d - 1) / (30 * (p + 2000) * d) + 1) ≤ min 2000 b)) ∧
  (∀ b c t : Int, 0 ≤ b → ((∃ s p : Int, Funding.path s p ∧ 2 * (s.natAbs : Int) ≤ b ∧ t ≤ Funding.amount s p - c) ↔ t + c ≤ min 1000 (b / 2) * 150000)) ∧
  (∀ b c r : Int, 0 ≤ b → ((∀ s p : Int, Funding.path s p → 2 * (s.natAbs : Int) ≤ b → -r ≤ Funding.amount s p - c) ↔ c + min 1000 (b / 2) * 150000 ≤ r))

def Funding.skewLawFailure : Prop := ¬ Funding.skewLaw
