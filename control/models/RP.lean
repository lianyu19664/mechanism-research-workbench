import Init
set_option autoImplicit false
namespace RocketSweep

-- Amounts in 0.01 ETH or rETH. Each pending variable minipool needs 31 ETH.
def liquid (u v n : Nat) := u + (v - 3100 * n)
def moved (u v n t a : Nat) := liquid t (v + (u - t) - 3100 * a) (n - a)
def feasible (u v n t a : Nat) : Prop := t ≤ u ∧ a ≤ n ∧ 3100 * a ≤ v + (u - t)
def vault (n : Nat) := 400 + 700 * n
def assigned (n : Nat) := min n (min 4 ((vault n + 6200) / 3100))
def closing (n : Nat) := vault n + 6200 - 3100 * assigned n
def first (n : Nat) := liquid 7200 (vault n) n
def last (n : Nat) := moved 7200 (vault n) n 1000 (assigned n)
def legal (n q : Nat) : Prop := n ≤ 3 ∧ 1 ≤ q ∧ q ≤ 10000
def pay (limit q : Nat) := if q ≤ limit then q else 0
def stable : Prop :=
  ∀ n q : Nat, legal n q → q ≤ first n → q ≤ last n
def failure : Prop :=
  ∃ n q : Nat, legal n q ∧ q ≤ first n ∧ last n < q
def reliable (cap : Nat → Nat) (bill : Nat) : Prop :=
  ∃ q : Nat, ∀ n : Nat, n ≤ 3 → legal n q ∧ q ≤ cap n ∧ bill ≤ pay (cap n) q
def admissible : Prop :=
  (legal 3 7200 ∧ legal 0 7600) ∧
  first 0 = 7600 ∧ first 3 = 7200 ∧ assigned 3 = 2 ∧ closing 3 = 2500 ∧
  7200 * 1000000000000000000 / 10000 = 720000000000000000 ∧
  7200 * 100000000000000000 / 720000000000000000 = 1000
def step (n q : Nat) : List Nat :=
  let b := pay (first n) q
  let a := pay (last n) q
  [vault n,700*n,3100*n,first n,if q ≤ first n then 1 else 0,b,10000-b,b-7200,
   6200,assigned n,closing n,700*(n-assigned n),3100*(n-assigned n),last n,
   if q ≤ last n then 1 else 0,a,10000-a,a-1000,1000-a,closing n-(a-1000)]
end RocketSweep
