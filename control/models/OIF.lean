import Init
set_option autoImplicit false
namespace IsoPath

structure Tick where
  m : Int
  r : Int

def pay (a : Tick) : Int := a.r * a.m
abbrev band (m : Int) : Prop := 9860 ≤ m ∧ m ≤ 10140
abbrev valid (a : Tick) : Prop := band a.m ∧ -20 ≤ a.r ∧ a.r ≤ 20
abbrev legal (a b c d : Tick) : Prop :=
  valid a ∧ valid b ∧ valid c ∧ valid d ∧
  a.r + b.r + c.r + d.r = 0 ∧ pay a + pay b + pay c + pay d = 0

def long (x : Nat) (m z : Int) : Int :=
  2000000 + (x : Int) - z + 10000 * (m - 10000) - 45 * m
def short (y : Nat) (m z : Int) : Int :=
  2000000 + (y : Int) + z - 10000 * (m - 10000) - 45 * m

def bills (f : Int → Int → Int) (a b c d : Tick) : Int :=
  let i := pay a
  let j := i + pay b
  let k := j + pay c
  min (min (min (f a.m 0) (f a.m i)) (min (f b.m i) (f b.m j)))
      (min (min (f c.m j) (f c.m k)) (min (f d.m k) (f d.m (k + pay d))))

def gaps (f : Int → Int → Int) (a b c : Tick) (m : Int) : Int :=
  min (f m (pay a)) (min (f m (pay a + pay b)) (f m (pay a + pay b + pay c)))

def covered (w : Bool) (x y : Nat) : Prop :=
  ∀ a b c d : Tick, legal a b c d →
    0 < bills (long x) a b c d ∧ 0 < bills (short y) a b c d ∧
    (w = true → ∀ m : Int, band m → 0 < gaps (long x) a b c m ∧ 0 < gaps (short y) a b c m)

def funded (w : Bool) (b x y : Nat) : Prop := x + y ≤ b ∧ covered w x y
def floorLong (w : Bool) : Nat := if w then 249301 else 243701
def cost (w : Bool) : Nat := if w then 511202 else 505602
def frontier : Prop :=
  ∀ w : Bool, ∀ b : Nat,
    ((∃ x y : Nat, funded w b x y) ↔ cost w ≤ b) ∧
    ∀ x y : Nat, funded w b x y ↔ floorLong w ≤ x ∧ 261901 ≤ y ∧ x + y ≤ b
def failure : Prop :=
  ∃ w : Bool, ∃ b : Nat,
    (¬ ((∃ x y : Nat, funded w b x y) ↔ cost w ≤ b)) ∨
    ∃ x y : Nat, ¬ (funded w b x y ↔ floorLong w ≤ x ∧ 261901 ≤ y ∧ x + y ≤ b)

def decode (n : Nat) : Tick := ⟨9860 + ((n % 281 : Nat) : Int), ((n / 281 % 41 : Nat) : Int) - 20⟩
def flip (v : Tick) : Tick := ⟨v.m, -v.r⟩
def path (u v : Nat) : Tick × Tick × Tick × Tick :=
  let a := decode u
  let b := decode v
  let j := u / 11521
  let mid := (a.m + b.m) / 2
  if j = 0 then (a,b,flip b,flip a)
  else if j = 1 then (a,b,flip a,flip b)
  else if j = 2 then (a,flip a,b,flip b)
  else if j = 3 then (a,b,⟨mid,-a.r⟩,⟨a.m + b.m - mid,-b.r⟩)
  else if j = 4 then (a,b,⟨a.m,-b.r⟩,⟨b.m,-a.r⟩)
  else (a,a,b,⟨b.m,b.r + 1⟩)
def splitCash (n : Nat) : Nat × Nat :=
  if n = 0 then (243700,261901)
  else if n = 1 then (243701,261901)
  else if n = 2 then (249300,261901)
  else if n = 3 then (249301,261901)
  else if n = 4 then (249301,261900)
  else if n = 5 then (0,0)
  else if n = 6 then (252801,252801)
  else (255601,255601)
def report (a b c d : Tick) (x y : Nat) : List Int :=
  let i := pay a
  let j := i + pay b
  let k := j + pay c
  let head : List Int := [(x : Int),(y : Int),a.r+b.r+c.r+d.r,k+pay d,i,j,k]
  if legal a b c d then
    let p := bills (long x) a b c d
    let q := bills (short y) a b c d
    let l := min p (gaps (long x) a b c 9860)
    let s := min q (gaps (short y) a b c 10140)
    head ++ [p,q,l,s,if 0 < p ∧ 0 < q then (if 0 < l ∧ 0 < s then 3 else 2) else 1]
  else head ++ [0,0,0,0,0]
def step (u v : Nat) : List Int :=
  let z := path u v
  let h := splitCash (v / 11521)
  report z.1 z.2.1 z.2.2.1 z.2.2.2 h.1 h.2

def admissible : Prop :=
  legal ⟨10140,20⟩ ⟨9860,20⟩ ⟨9860,-20⟩ ⟨10140,-20⟩ ∧
  legal ⟨10140,-20⟩ ⟨10140,-20⟩ ⟨10140,20⟩ ⟨10140,20⟩ ∧
  legal ⟨10140,20⟩ ⟨10140,20⟩ ⟨10140,-20⟩ ⟨10140,-20⟩ ∧
  step 11520 22761 = [243701,261901,0,0,202800,400000,202800,1,405601,1,405601,3] ∧
  step 11520 23041 = [243701,261901,0,0,202800,405600,202800,2781801,405601,-5599,405601,2] ∧
  step 11520 46083 = [249301,261901,0,0,202800,405600,202800,2787401,405601,1,405601,3] ∧
  step 280 46364 = [249301,261900,0,0,-202800,-405600,-202800,3193001,0,608401,0,1]
end IsoPath
