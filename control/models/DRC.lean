import Init
set_option autoImplicit false
namespace Drc

-- u buys back shorts, v sells long protection, c buys verticals. Each lot is 0.1.
-- A zero fill is a no-op. A combo advances both positions in the same check.
inductive Walk (ok : Nat → Nat → Nat → Prop) : Nat → Nat → Nat → Prop where
  | start : ok 0 0 0 → Walk ok 0 0 0
  | buy {u v c : Nat} (q : Nat) : Walk ok u v c → ok (q+u) v c → Walk ok (q+u) v c
  | sell {u v c : Nat} (q : Nat) : Walk ok u v c → ok u (q+v) c → Walk ok u (q+v) c
  | pair {u v c : Nat} (q : Nat) : Walk ok u v c → ok u v (q+c) → Walk ok u v (q+c)

-- Money is in 1000 satoshi units. Keep credits separate until all legs are flat.
def within (r x y : Nat) : Prop := x ≤ 10 ∧ y ≤ 10 ∧ y ≤ x+r
def early (r b u v c : Nat) : Prop :=
  within r (u+c) (v+c) ∧ 1053*u + 583*c + 1750*(10-(u+c)) ≤ 20000+b+447*v
def late (r b u v c a e p m i j k : Nat) : Prop :=
  within r (u+c+i+k) (v+c+j+k) ∧
  1053*u + 583*c + a*i + p*k + m*(10-(u+c+i+k)) ≤ 20000+b+447*v+e*j
def finish (r b t u v c a e p m : Nat) : Prop :=
  ∃ i j k, Walk (late r b u v c a e p m) i j k ∧
    u+c+i+k = 10 ∧ v+c+j+k = 10 ∧ 1053*u + 583*c + a*i + p*k ≤ t+447*v+e*j

-- m = 0 omits only the interim stress check. The two continuations may differ.
def route (m r b t : Nat) : Prop :=
  ∃ u v c, Walk (early r b) u v c ∧
    (0 < m → 1053*u+583*c+2200*(10-(u+c)) ≤ 20000+b+447*v) ∧
    finish r b t u v c 753 327 403 1500 ∧ finish r b t u v c 1003 597 393 1750

def menu (m r b t : Nat) : Prop :=
  ((0 < m → 2000 ≤ b) ∧ 4030 ≤ t) ∨ (383 ≤ b ∧ 4210 ≤ t) ∨ 4390 ≤ t ∨
    (r = 1 ∧ ((1553 ≤ b ∧ 4093 ≤ t) ∨ 4283 ≤ t))

-- n/d is the cash funding rate. z/d is the fixed charge for the relaxed mandate.
def better (n d z : Nat) : Prop :=
  ∃ b t, route 1 1 b t ∧ t ≤ 4300 ∧
    ∀ q p, route 1 0 q p → p ≤ 4300 → d*t+n*b+z < d*p+n*q
def policy : Prop := ∀ n d z : Nat, 0 < d → (better n d z ↔ 73*d+z < 383*n)
def frontier : Prop :=
  (∀ m r b t : Nat, r ≤ 1 → (route m r b t ↔ menu m r b t)) ∧ policy
def failure : Prop :=
  (∃ m r b t : Nat, r ≤ 1 ∧ ¬ (route m r b t ↔ menu m r b t)) ∨
  (∃ n d z : Nat, 0 < d ∧ ¬ (better n d z ↔ 73*d+z < 383*n))

-- Packed observations are branch budgets conditional on reaching the second window.
def spent (u v c k a e p : Nat) : Nat :=
  1053*u + 583*c + a*(10-(u+c+k)) + p*k - (447*v + e*(10-(v+c+k)))
def step (x y : Nat) : List Nat :=
  let u := x % 11
  let v := x / 11 % 11
  let c := x / 121 % 11
  let i := x / 1331 % 11
  let j := y / 2500 % 11
  let mode := x / 14641
  let kind := y / 27500
  let r := mode % 2
  let b := y % 2500
  let cap := if kind = 1 then 4390 else 4300
  let gap := if 2 ≤ mode then v else v-u
  let short := 10-(u+c)
  let long := 10-(v+c)
  let pay := 1053*u + 583*c
  let credit := 447*v
  let need := if kind = 2 then 0 else pay+2200*short-(20000+credit)
  let a := spent u v c i 753 327 403
  let f := spent u v c j 1003 597 393
  let worst := max a f
  let status := if r < gap then 1 else if b < need then 2 else if cap < worst then 3 else 0
  [gap,short,long,pay,credit,need,a,f,worst,status]

def admissible : Prop :=
  10*(1000+1000) = 20000 ∧ 1750 ≤ 2200 ∧ 1500 ≤ 2200 ∧
  step 13310 26999 = [0,10,10,0,0,2000,4030,3930,4030,2] ∧
  step 12100 22883 = [0,9,9,583,0,383,4210,4120,4210,0] ∧
  step 25421 20000 = [1,9,8,583,447,0,4113,4283,4283,0]
end Drc
