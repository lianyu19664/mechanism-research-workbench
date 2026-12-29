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
