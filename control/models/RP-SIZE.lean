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

namespace RocketSweep

-- The inherited pair of calls remains the only EVM observation.
-- The conditional exit uses the post-recycle branch. An absent burn has q = 0.
-- Token quantities are in hundredths. One cash tick is 0.0001 ETH.
def burned (n q : Nat) := pay (last n) q
def rights (n q s : Nat) := 10000 - (burned n q + s)
def gross (n p q s : Nat) := 100 * burned n q + p * s
def timely (depth lag due : Nat) := if lag ≤ due then depth else 0
def plan (n l d q s : Nat) : Prop :=
  n ≤ 3 ∧ l ≤ 10000 ∧ q ≤ 10000 ∧ s ≤ d ∧ burned n q + s ≤ l
def bestBurn (n l : Nat) := min (last n) l
def bestSale (n l d : Nat) := min d (l - bestBurn n l)
def peak (n l p d : Nat) := 100 * bestBurn n l + p * bestSale n l d

-- The known upper bound k on queue length includes the state k itself.
def fixedExit (k l p d t : Nat) : Prop :=
  ∃ q s : Nat, ∀ n : Nat, n ≤ k → plan n l d q s ∧ t ≤ gross n p q s
def seenExit (k l p d t : Nat) : Prop :=
  ∀ n : Nat, n ≤ k → ∃ q s : Nat, plan n l d q s ∧ t ≤ gross n p q s

-- Integer sizing for a bill plus a fixed cost. Price is positive in these laws.
def ceilCount (p t : Nat) := (t + p - 1) / p
def needBurn (k t : Nat) := min (last k) (ceilCount 100 t)
def needSale (k p t : Nat) := ceilCount p (t - 100 * last k)
def needSize (k p t : Nat) := needBurn k t + needSale k p t

def sizeAdmissible : Prop :=
  admissible ∧ legal 0 5000 ∧ legal 3 1000 ∧ legal 3 5000 ∧
  last 0 = 7600 ∧ last 3 = 1000 ∧
  burned 3 5000 = 0 ∧ rights 3 5000 0 = 10000 ∧
  plan 3 5000 4000 1000 4000 ∧ gross 3 97 1000 4000 = 488000 ∧
  rights 3 1000 4000 = 5000 ∧ timely 4000 10 10 = 4000 ∧ timely 4000 11 10 = 0

-- Exact gross cash at a specified residual quantity can have gaps on the grid.
def exactExit (k l p d x t : Nat) : Prop :=
  ∃ q s : Nat, ∀ n : Nat, n ≤ k → plan n l d q s ∧
    burned n q + s = x ∧ gross n p q s = t ∧ rights n q s = 10000 - x

def sizeLaw : Prop :=
  (∀ n q : Nat, n ≤ 3 → q ≤ 10000 → (q = 0 ∨ RocketSweep.legal n q) ∧ (RocketSweep.burned n q = q ↔ q ≤ RocketSweep.last n) ∧ (RocketSweep.last n < q → RocketSweep.burned n q = 0 ∧ RocketSweep.rights n q 0 = 10000)) ∧
  (∀ n l p d q s : Nat, 0 < p → p < 100 → RocketSweep.plan n l d q s → RocketSweep.gross n p q s ≤ RocketSweep.peak n l p d ∧ (RocketSweep.gross n p q s = RocketSweep.peak n l p d ↔ RocketSweep.burned n q = RocketSweep.bestBurn n l ∧ s = RocketSweep.bestSale n l d)) ∧
  (∀ n k l p d : Nat, n ≤ k → k ≤ 3 → l ≤ 10000 → RocketSweep.plan n l d (RocketSweep.bestBurn k l) (RocketSweep.bestSale k l d) ∧ RocketSweep.gross n p (RocketSweep.bestBurn k l) (RocketSweep.bestSale k l d) = RocketSweep.peak k l p d ∧ RocketSweep.rights n (RocketSweep.bestBurn k l) (RocketSweep.bestSale k l d) = 10000 - (RocketSweep.bestBurn k l + RocketSweep.bestSale k l d)) ∧
  (∀ n k l p d : Nat, n ≤ k → k ≤ 3 → l ≤ 10000 → 0 < p → p < 100 → RocketSweep.peak k l p d ≤ RocketSweep.peak n l p d ∧ (RocketSweep.peak k l p d < RocketSweep.peak n l p d ↔ n < k ∧ RocketSweep.last k < l)) ∧
  (∀ k l p d t : Nat, k ≤ 3 → l ≤ 10000 → 0 < p → p < 100 → (RocketSweep.fixedExit k l p d t ↔ t ≤ RocketSweep.peak k l p d) ∧ (RocketSweep.seenExit k l p d t ↔ t ≤ RocketSweep.peak k l p d)) ∧
  (∀ n q s p t : Nat, 0 < p → p ≤ 100 → t ≤ RocketSweep.gross n p q s → RocketSweep.needSale n p t ≤ s ∧ RocketSweep.needSize n p t ≤ RocketSweep.burned n q + s) ∧
  (∀ n k l p d t : Nat, n ≤ k → k ≤ 3 → l ≤ 10000 → 0 < p → RocketSweep.needSize k p t ≤ l → RocketSweep.needSale k p t ≤ d → RocketSweep.plan n l d (RocketSweep.needBurn k t) (RocketSweep.needSale k p t) ∧ t ≤ RocketSweep.gross n p (RocketSweep.needBurn k t) (RocketSweep.needSale k p t) ∧ RocketSweep.rights n (RocketSweep.needBurn k t) (RocketSweep.needSale k p t) = 10000 - RocketSweep.needSize k p t) ∧
  (∀ k l p depth lag due bill fee : Nat, k ≤ 3 → l ≤ 10000 → 0 < p → p < 100 → (RocketSweep.fixedExit k l p (RocketSweep.timely depth lag due) (bill + fee) ↔ RocketSweep.seenExit k l p (RocketSweep.timely depth lag due) (bill + fee)) ∧ (RocketSweep.seenExit k l p (RocketSweep.timely depth lag due) (bill + fee) ↔ RocketSweep.needSize k p (bill + fee) ≤ l ∧ RocketSweep.needSale k p (bill + fee) ≤ depth ∧ (RocketSweep.needSale k p (bill + fee) = 0 ∨ lag ≤ due))) ∧
  (∀ n l p d q s : Nat, p ≤ 100 → RocketSweep.plan n l d q s → RocketSweep.gross n p q s + (100 - p) * s + 100 * RocketSweep.rights n q s = 1000000) ∧
  (∀ n m l j p r d e q u s v f g : Nat, p ≤ 100 → r ≤ 100 → RocketSweep.plan n l d q s → RocketSweep.plan m j e u v → RocketSweep.rights n q s = RocketSweep.rights m u v → (RocketSweep.gross n p q s + g ≤ RocketSweep.gross m r u v + f ↔ (100 - r) * v + g ≤ (100 - p) * s + f)) ∧
  (∀ k l p d x t : Nat, k ≤ 3 → l ≤ 10000 → p ≤ 100 → (RocketSweep.exactExit k l p d x t ↔ x ≤ l ∧ ∃ s : Nat, x - RocketSweep.last k ≤ s ∧ s ≤ x ∧ s ≤ d ∧ t + (100 - p) * s = 100 * x)) ∧
  (RocketSweep.peak 3 5000 97 (RocketSweep.timely 4000 10 10) = 488000 ∧ RocketSweep.peak 3 5000 97 (RocketSweep.timely 4000 11 10) = 100000 ∧ RocketSweep.peak 0 5000 97 4000 = 500000 ∧ RocketSweep.peak 1 5000 97 4000 = 500000 ∧ RocketSweep.peak 2 5000 97 4000 = 493400 ∧ RocketSweep.needSize 3 97 (487500 + 500) = 5000 ∧ RocketSweep.needSize 3 97 (487501 + 500) = 5001 ∧ RocketSweep.needSale 3 97 (487501 + 500) = 4001 ∧ RocketSweep.rights 0 5000 0 = RocketSweep.rights 3 1000 4000) ∧
  (RocketSweep.exactExit 1 5000 97 4000 5000 499997 ∧ ¬ RocketSweep.exactExit 1 5000 97 4000 5000 499999)

def sizeFailure : Prop := ¬ sizeLaw
end RocketSweep
