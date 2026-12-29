import Init
set_option autoImplicit false
namespace Lfo

def L : Nat := 66716160
def N : Nat := 16 * L
def Q : Nat := 2^96
def H : Nat := 2^128
def ratio : Nat :=
  let a := 0xffe5caca7e10e4e61c3624eaa0941cd0
  let b := a * 0xffcb9843d60f6159c9db58835c926644 / H
  let c := b * 0xff973b41fa98c081472e6896dfb254c0 / H
  c * 0xff2ea16466c96a3843ec78b326b52861 / H
def lo : Nat := (ratio + 4294967295) / 4294967296
def hi : Nat := ((2^256 - 1) / ratio + 4294967295) / 4294967296

def den (i : Nat) := hi * (512-i)
def a (i : Nat) := (hi-Q) * (512-i)
def b (i : Nat) := hi * i
def v : Nat := Q-lo
def w (i : Nat) := (Q/512) * i
def x (i : Nat) := L * b i / den i
def y (i : Nat) := L * w i / Q
def selfIn (r i : Nat) := if r = 0 then 0 else (r * b i + (den i - 1)) / den i
def selfOut (r i : Nat) := r * w i / Q
def old0 (i : Nat) := N * a i / den i
def old1 : Nat := N * v / Q
def principal0 (r i : Nat) := (N-r)*a i / den i + r*(a i + b i) / den i
def principal1 (r i : Nat) := (N-r)*v / Q + r*(v-w i) / Q
def fee (z : Nat) := (3*z+996)/997
def share (r z : Nat) := (z*H/(L+r))*r/H
def earned (r i : Nat) := share r (fee (x i + selfIn r i))
def main0 (r i : Nat) := x i + selfIn r i + fee (x i + selfIn r i)
def main1 (r i : Nat) := y i + selfOut r i
def side0 (j : Nat) := x j + (x j + 1998)/1999
def use0 (r i j : Nat) :=
  main0 r i + side0 j + old0 i - (principal0 r i + earned r i)
def gross1 (r i j : Nat) := main1 r i + y j + principal1 r i
def cost (i : Nat) := if i = 0 then 0 else 1000
def extra (r : Nat) := if 0 < r ∧ r < N then 2000 else 0
def charge (r i j : Nat) := cost i + cost j + extra r
def meets (r i j d t : Nat) : Prop :=
  use0 r i j ≤ d ∧ old1 + charge r i j + t ≤ gross1 r i j
def feasible (d t : Nat) : Prop :=
  ∃ r i j : Nat, r ≤ N ∧ i ≤ 2 ∧ j ≤ 2 ∧ meets r i j d t
def band (d t : Nat) : Prop :=
  t = 0 ∨ (130626 ≤ d ∧ t ≤ 129305) ∨ (261579 ≤ d ∧ t ≤ 258610) ∨
  (261763 ≤ d ∧ t ≤ 259610) ∨ (392716 ≤ d ∧ t ≤ 388915) ∨ (524183 ≤ d ∧ t ≤ 519220)
def dominates (r i j : Nat) : Prop :=
  use0 0 i j ≤ use0 r i j ∧
  gross1 r i j + charge 0 i j + extra r ≤ gross1 0 i j + charge r i j
def frontier : Prop :=
  (∀ r i j : Nat, r ≤ N → i ≤ 2 → j ≤ 2 → dominates r i j) ∧
  (∀ d t : Nat, feasible d t ↔ band d t)
def failure : Prop :=
  (∃ r i j : Nat, r ≤ N ∧ i ≤ 2 ∧ j ≤ 2 ∧ ¬ dominates r i j) ∨
  (∃ d t : Nat, ¬ (feasible d t ↔ band d t))

def kept (u : Nat) :=
  if u ≤ 16 then u*L else if u%2 = 0 then (u-16)/2 else N-(u-15)/2
def step (u k : Nat) : List Nat :=
  let r := kept u
  let i := k%9/3
  let j := k%3
  [if 18 ≤ k then 1 else 0, k/9%2, r, main0 r i, main1 r i, side0 j, y j, earned r i,
   principal0 r i + 1 - old0 i, old1 - principal1 r i,
   use0 r i j, gross1 r i j + 4002 - (old1 + charge r i j), 2 + charge r i j/1000]
def admissible : Prop :=
  lo*512 < Q*510 ∧ Q < hi ∧ x 1 = 130560 ∧ x 2 = 261632 ∧ y 1 = 130305 ∧ y 2 = 260610 ∧
  meets 0 1 1 261579 258610 ∧ meets 0 0 2 261763 259610 ∧
  main1 N 2 = 4430370 ∧ main0 N 2 < 5000000 ∧ 0 < earned N 2

end Lfo
