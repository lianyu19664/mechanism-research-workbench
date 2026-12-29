import Init
set_option autoImplicit false
namespace Osr

structure Fund where
  outlay : Nat
  pay : Nat → Nat

def emptyFund : Fund := ⟨0,fun _ => 0⟩
def dollarCent : Fund := ⟨1,fun _ => 1⟩
def spot : Fund := ⟨60000,fun s => s⟩
def strike (j : Nat) := if j = 3 then 68000 else 60000 + 2000 * j
def ask (b j : Nat) := if j = 0 then 1000 else if j = 1 then 450 else if j = 2 then b else 80
def callCash (k s : Nat) := if k ≤ s then k else 0
def callCoin (k s : Nat) := if k ≤ s then 0 else 1
def putCash (k s : Nat) := if s ≤ k then 0 else k
def putCoin (k s : Nat) := if s ≤ k then 1 else 0

def putAsk (k p : Nat) := k - 60000 + p
def putLong (k p : Nat) : Fund := ⟨putAsk k p,fun s => k - s⟩
def writtenCall (k p : Nat) : Fund := ⟨60000 - (p - 20),fun s => callCash k s + s * callCoin k s⟩
def writtenPut (k p : Nat) : Fund := ⟨k - (putAsk k p - 20),fun s => putCash k s + s * putCoin k s⟩

def item (v : Fund) : Prop :=
  v = dollarCent ∨ v = spot ∨
    ∃ k p : Nat, 60000 ≤ k ∧ k ≤ 68000 ∧ 80 ≤ p ∧ p ≤ 1000 ∧
      (v = putLong k p ∨ v = writtenCall k p ∨ v = writtenPut k p)

def combine : List Fund → Fund
  | [] => emptyFund
  | v :: vs => ⟨v.outlay + (combine vs).outlay,fun s => v.pay s + (combine vs).pay s⟩

def envelope (v : Fund) : Prop :=
  19 * v.pay 62000 ≤ 20 * v.outlay ∧ v.pay 68000 ≤ 2 * v.outlay

structure Book where
  x : Nat
  y : Nat
  z : Nat
  w : Nat
  side : Fund

def price (b : Nat) (a : Book) :=
  1000 * a.x + 450 * a.y + b * a.z + 80 * a.w + a.side.outlay

def gross (a : Book) (s : Nat) :=
  (s - 60000) * a.x + (s - 62000) * a.y + (s - 64000) * a.z +
  (s - 68000) * a.w + a.side.pay s

def due (s : Nat) := if s < 62000 then 0 else if s < 68000 then 200000 else 2000000

def covered (a : Book) : Prop := envelope a.side ∧ ∀ s, due s ≤ gross a s

def one (a : Book) : Prop :=
  (a.y = 0 ∧ a.z = 0 ∧ a.w = 0) ∨ (a.x = 0 ∧ a.z = 0 ∧ a.w = 0) ∨
  (a.x = 0 ∧ a.y = 0 ∧ a.w = 0) ∨ (a.x = 0 ∧ a.y = 0 ∧ a.z = 0)

def mix (y z : Nat) : Book := ⟨100,y,z,0,emptyFund⟩
def solo : Book := ⟨250,0,0,0,emptyFund⟩
def chosen (b : Nat) := if b < 300 then mix 0 300 else mix 200 0
def capital (b : Nat) := if b < 300 then 100000 + 300 * b else 190000
def quotes (b : Nat) : Prop := 150 ≤ b ∧ b ≤ 320

def allocation (b y z : Nat) : Prop :=
  3 * y + 2 * z = 600 ∧ (b < 300 → y = 0) ∧ (300 < b → z = 0)

def cuts (a : Book) : Prop :=
  19 * 200000 ≤ 19 * (2000 * a.x) + 20 * a.side.outlay ∧
  2000000 ≤ 8000 * a.x + 6000 * a.y + 4000 * a.z + 2 * a.side.outlay

def dual (a : Book) : Prop :=
  19 * 100000 + 9 * a.side.outlay ≤ 19 * (1000 * a.x + a.side.outlay) ∧
  40 * 190000 + 18 * a.side.outlay ≤
    40 * (1000 * a.x + 450 * a.y + 300 * a.z + a.side.outlay)

def lower (b : Nat) : Prop :=
  ∀ a, covered a →
    (one a → 250000 ≤ price b a) ∧ capital b ≤ price b a ∧
    (price b a = capital b → a.x = 100 ∧ a.w = 0 ∧ a.side.outlay = 0 ∧ allocation b a.y a.z)

def attainable (b : Nat) : Prop :=
  (one solo ∧ covered solo ∧ price b solo = 250000) ∧
  (covered (chosen b) ∧ price b (chosen b) = capital b) ∧
  (∀ y z, allocation b y z → covered (mix y z) ∧ price b (mix y z) = capital b)

def outcome (b s : Nat) : Prop :=
  let g := gross (chosen b) s
  let e := capital b
  let m := if b < 300 then 100 else 300
  let n := if b < 300 then 400 else 300
  (g = 0 ↔ s ≤ 60000) ∧
  (g < e ↔ 100 * s < 6000000 + e) ∧
  (10 * e ≤ g ↔ 10 * e + n * 68000 ≤ 2000000 + n * s) ∧
  (g < due s + e ↔ 100 * s < 6000000 + e ∨
    (62000 ≤ s ∧ m * (s - 62000) < e) ∨ (68000 ≤ s ∧ n * (s - 68000) < e))

def profile (b : Nat) : Prop :=
  (∀ s, outcome b s) ∧
  gross (chosen b) 68000 = due 68000 ∧ 10 * capital b < gross (chosen b) 68000

def listed : Prop :=
  ∀ b j, quotes b → j ≤ 3 →
    item (putLong (strike j) (ask b j)) ∧
    item (writtenCall (strike j) (ask b j)) ∧ item (writtenPut (strike j) (ask b j))
def transfer : Prop := listed ∧ ∀ vs, (∀ v ∈ vs, item v) → envelope (combine vs)
def frontier : Prop := transfer ∧ ∀ b, quotes b → lower b ∧ attainable b ∧ profile b
def failure : Prop :=
  ¬ transfer ∨ ∃ b, quotes b ∧ ¬ (lower b ∧ attainable b ∧ profile b)

def step (a s : Nat) : List Nat :=
  let b := a % 1000
  let j := a / 1000 % 4
  let r := a / 4000
  let k := strike j
  let p := ask b j
  let c := price b (chosen b)
  let g := gross (chosen b) s
  let q := if r = 0 ∨ r = 2 then p else putAsk k p
  let premium := if r < 2 then q else q - 20
  let entry := if r < 2 then premium else if r = 2 then (writtenCall k p).outlay else (writtenPut k p).outlay
  let usd := if r = 0 then s - k else if r = 1 then k - s else
    if r = 2 then callCash k s else putCash k s
  let coin := if r < 2 then 0 else if r = 2 then callCoin k s else putCoin k s
  let active := if r = 0 ∨ r = 2 then decide (k ≤ s) else decide (s ≤ k)
  [due s,c,g,g - due s,if 10 * c ≤ g then 1 else 0,if g < due s + c then 1 else 0,
   price b solo,gross solo s,k,premium,if r = 3 then k else 0,if r = 2 then 1 else 0,
   entry,if active then 1 else 0,usd,coin,usd+s*coin]

def admissible : Prop :=
  quotes 150 ∧ quotes 320 ∧ due 61999 = 0 ∧ due 62000 = 200000 ∧
  due 67999 = 200000 ∧ due 68000 = 2000000 ∧
  callCash 64000 64000 = 64000 ∧ callCoin 64000 64000 = 0 ∧
  putCash 64000 64000 = 0 ∧ putCoin 64000 64000 = 1

end Osr
