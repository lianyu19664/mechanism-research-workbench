import Init
set_option autoImplicit false
namespace Opo

structure Sell where
  tick : Nat
  qty : Nat
  fok : Bool

def legal (o : Sell) : Prop :=
  o.tick ≤ 5 ∧ o.qty ≤ 1000 ∧ 9895000 ≤ (9900 + o.tick) * o.qty

instance (o : Sell) : Decidable (legal o) := by
  unfold legal
  infer_instance

def capacity (held : Nat) := 1000 - held

def depth (h l : Nat) (o : Sell) := if o.tick = 0 then h + l else h

def fill (h l : Nat) (o : Sell) :=
  if o.qty ≤ depth h l o then o.qty else if o.fok then 0 else depth h l o

def cash (h n : Nat) := (9905 * n - 5 * (n - h)) * 999

def covers (h n x : Nat) : Prop := n < 1000 ∧ x ≤ cash h n

def both (o : Sell) (x : Nat) : Prop :=
  covers 998 (fill 998 1 o) x ∧ covers 999 (fill 999 1 o) x

def fixed (x : Nat) : Prop := ∃ o, legal o ∧ both o x

def reserve : List Sell → Nat
  | [] => 0
  | o :: os => o.qty + reserve os

def sweep : List Sell → Nat → Nat → Nat
  | [], _, _ => 0
  | o :: os, h, l =>
    let n := fill h l o
    n + sweep os (h - n) (l - (n - h))

def parallel (x : Nat) : Prop :=
  ∃ os, reserve os ≤ 1000 ∧ (∀ o ∈ os, legal o) ∧
    covers 998 (sweep os 998 1) x ∧ covers 999 (sweep os 999 1) x

def fires (h t d : Nat) (o : Sell) : Prop :=
  o.fok = true ∧ fill h 1 o = 0 ∧ t ≤ d

instance (h t d : Nat) (o : Sell) : Decidable (fires h t d o) := by
  unfold fires
  infer_instance

def leg (h c t d x : Nat) (o r : Sell) : Prop :=
  if fires h t d o then covers h (fill h 1 r) (x + c)
  else covers h (fill h 1 o) x

def twoStage (c t d x : Nat) (o r : Sell) : Prop :=
  leg 998 c t d x o r ∧ leg 999 c t d x o r

def retry (c t d x : Nat) : Prop :=
  fixed x ∨ ∃ o r, legal o ∧ legal r ∧ twoStage c t d x o r

def autoSale (c t d x : Nat) : Prop :=
  ∃ held o r, held ≤ 1 ∧ legal o ∧ o.qty = capacity held ∧ legal r ∧
    r.qty ≤ capacity held ∧ (both o x ∨ twoStage c t d x o r)

def selection (c t d x : Nat) : Prop :=
  ∀ o r, 9875304810 < x → legal o → legal r → twoStage c t d x o r →
    o.qty = 999 ∧ o.tick = 5 ∧ o.fok = true ∧ r.qty = 1000 ∧ r.tick = 0 ∧
    r.fok = false ∧ t ≤ d ∧ x + c ≤ 9885194910

def edge (c t d x : Nat) : Prop :=
  (fixed x ↔ x ≤ 9875304810) ∧
  (parallel x ↔ x ≤ 9875304810) ∧
  (autoSale c t d x ↔ x ≤ 9875304810) ∧
  selection c t d x ∧
  (retry c t d x ↔ x ≤ 9875304810 ∨ (t ≤ d ∧ x + c ≤ 9885194910)) ∧
  (retry c t d 9880000000 ↔ t ≤ d ∧ c ≤ 5194910) ∧
  ((∃ y, retry c t d y ∧ ¬ fixed y) ↔ t ≤ d ∧ c < 9890100)

def law : Prop := ∀ c t d x : Nat, edge c t d x
def failure : Prop := ∃ c t d x : Nat, ¬ edge c t d x

def code (h l wallet : Nat) (o : Sell) :=
  if legal o ∧ o.qty ≤ wallet then
    if o.qty ≤ depth h l o then 4 else if o.fok then 2 else 3
  else 1

def charge (j : Nat) : Nat :=
  if j = 0 then 0 else if j ≤ 3 then 5194908 + j else 9890095 + j

def backup (r : Nat) : Sell :=
  if r = 3 then ⟨5,999,false⟩ else if r = 4 then ⟨0,999,false⟩
  else if r = 5 then ⟨5,1000,false⟩ else ⟨0,1000,decide (r = 2)⟩

def step (a b : Nat) : List Nat :=
  let mode := b / 1000 % 10
  let kind := mode / 2
  let h := 998 + b / 100 % 10
  let t := b / 10 % 10
  let held := if kind = 1 then 1 else 0
  let oldFee := if kind = 2 then 1 else 0
  let wallet := if kind = 4 then 1 else capacity held
  let q := if kind = 1 ∨ kind = 2 then capacity held else a % 2000
  let o : Sell := ⟨b / 10000,q,decide (mode % 2 = 1)⟩
  let s := if kind = 4 then 0 else code h 1 wallet o
  let n := if s ≤ 1 then 0 else fill h 1 o
  let high := h - n
  let low := 1 - (n - h)
  let free := wallet - n - (if s = 2 ∧ 2 < t then q else 0)
  let k := a / 2000
  let r := backup k
  let send := decide (s = 2 ∧ fires h t 2 o ∧ k ≠ 0)
  let z := if send then code high low free r else 0
  let m := if z ≤ 1 then 0 else fill high low r
  let due := if send then charge (b % 10) else 0
  let net := cash h (n + m)
  let total := wallet + held - n - m
  [if s = 0 then 0 else 1000,oldFee,held,q,s,n,high,low,free,z,m,total,free-m,net,due,
   if s ≠ 0 ∧ 1 ≤ total ∧ 9880000000 + due ≤ net then 1 else 0]

def admissible : Prop :=
  legal ⟨5,999,true⟩ ∧ ¬ legal ⟨4,999,true⟩ ∧
  ¬ legal ⟨0,999,false⟩ ∧ legal ⟨0,1000,false⟩ ∧
  fill 998 1 ⟨5,999,true⟩ = 0 ∧ fill 999 1 ⟨5,999,true⟩ = 999 ∧
  fill 998 1 ⟨0,1000,false⟩ = 999 ∧ fill 999 1 ⟨0,1000,false⟩ = 1000 ∧
  cash 998 998 = 9875304810 ∧ cash 998 999 = 9885194910 ∧ cash 999 999 = 9885199905

end Opo
