# Strategy — `VMAX2_DIODE`

2:1 maximum-voltage selector built the **diode way**: two independent junctions,
each gated on its *own* forward drive against the output, `INPUT1 → VMAX` and
`INPUT2 → VMAX`. No control signals, no comparator, no shared decision. Covers
both the ideal-diode OR-ing controller (`vfwd` a few tens of mV) and a real
Schottky or silicon diode-OR (`vfwd` 0.3 V / 0.7 V) on one code path.

Third member of the family, and the one to reach for when **current must be
structurally forbidden from flowing back into an input**:

| | decision compares | reverse blocking | selection state |
|---|---|---|---|
| [`VMAX2`](VMAX2.md) | input vs. input, sampled | none | published `VMAXSEL_INT` |
| [`VMAX2_SMOOTH`](VMAX2_SMOOTH.md) | input vs. input, continuous | none | none |
| **`VMAX2_DIODE`** | **each input vs. the output** | **structural** | none |

## Intent

`VMAX2_SMOOTH` weights its two paths by `V(INPUT1,INPUT2)`. That decision never
looks at `VMAX`, and there is the gap: **the selected path can be connected to an
input that is below the output.** Hold-up capacitance on `VMAX`, or a downstream
source, then discharges backwards into a collapsed rail.

Worked case — `VMAX` held at 3.3 V by a hold-up cap, `INPUT1` collapses to 0 V,
`INPUT2` sitting at 3.0 V:

| Model | Current into `INPUT2` |
|---|---|
| `VMAX2_SMOOTH` | **5.357 A** — `dv` = −3 V, so path 2 is fully on at `ron`, and the cap dumps into the source |
| `VMAX2_DIODE` | **3.0 nA** — path 2 is reverse biased by 300 mV and blocks; only `roff` leakage flows |

Nine decades. That is the whole reason this model exists, and it is a direct
consequence of what each one compares: a differential blend cannot block reverse
current *because it never measures the reverse direction*.

Gating on the branch's own drive is also what makes each path **independent** —
no shared control, no `N`-way decision, no transitivity question. Extending to
three or four inputs is copy-paste, which is not true of either sibling.

## Ports & conservation

Identical to `VMAX2_SMOOTH`: `INPUT1`, `INPUT2`, `VMAX`, `VINT`, `GND`, all
conservative `electrical`, no digital ports, no connect rules. `VINT`/`GND` carry
`iq` and nothing else — for the ideal-diode configuration that `iq` is the
controller's own supply current, which is exactly the thing a diode-OR does not
have and an active OR-ing controller does.

## The characteristic, and the trap in writing it

Each branch wants: ohmic at `gon` above threshold, blocking at `goff` below,
smooth in between. The obvious way to write that is a conductance gated on the
branch voltage —

    // DON'T
    s  = ½·(1 + tanh((vd − vfwd)/vknee));
    I(INPUTk, VMAX) <+ vd · (goff + (gon − goff)·s);

— and it **folds back**. Multiplying a saturating gate by the voltage that
controls it gives `dI/dv = g + v·g′`, and in reverse bias `v < 0` while `g′ > 0`,
so the two terms fight. Measured, `ron` = 56 mΩ, `vknee` = 1 mV:

| `vfwd`/`vknee` | min `dI/dvd` of the product form |
|---|---|
| 0 | **−1.783 S** |
| 1 | −0.310 S |
| 2 | −0.0439 S |
| 3 | −0.00598 S |
| 5 | −0.00011 S |
| ≥ 6 | ≈ 0, monotone |

A branch whose I–V folds back admits multiple operating points and makes Newton
hunt. It is survivable *only* when the threshold sits well clear of the knee —
and `vfwd = 0` is exactly what someone types for "ideal diode".

**The fix is to integrate rather than multiply.** Make the current the
antiderivative of the conductance, so the conductance *is* the derivative:

    sp(x)  = ln(1 + eˣ)                                   softplus, ∫sigmoid
    I(vd)  = goff·vd + (gon − goff)·vknee·[ sp((vd − vfwd)/vknee) − sp(−vfwd/vknee) ]

    ⟹ dI/dvd = goff + (gon − goff)·sigmoid((vd − vfwd)/vknee)  ∈ (goff, gon)

**Strictly positive for every `vd`, every `vfwd`, every `vknee`** — monotonicity
is now an algebraic identity rather than a parameter-dependent hope. A numeric
scan over `vfwd`/`vknee` ∈ {0, 1, 5, 25} found no negative value anywhere.

This is the same lesson as `VMAX2_SMOOTH`'s negative-conductance gap, in its
general form: **a fold-back appears wherever a conductance is multiplied by a
voltage that also controls it.** `VMAX2_SMOOTH` gates on an *external*
differential, so each branch is ohmic in its own drive and the fold-back is
exiled to the other terminal (−0.0866/`ron`, unavoidable there). Gating on the
branch's own drive brings it home — and integrating removes it outright. That is
the third reason to prefer this form, after blocking and independence.

### Why `sp(−vfwd/vknee)` is subtracted

Without it, `I(0) = (gon − goff)·vknee·sp(−vfwd/vknee) ≠ 0`: the branch sources
current at zero bias. Unloaded, one path then has to be pushed into *reverse* to
balance the other's leakage, and **`VMAX` settles above both inputs** — measured
at `vfwd` = 0: `VMAX` − `V1` = **+16.41 mV**. A max selector whose output exceeds
its inputs is not one.

Subtracting the constant makes `I(0) = 0` exactly. Then `sp` is strictly
increasing, so `I(vd) < 0` strictly for all `vd < 0` — **no branch can ever
source current into `VMAX` from below**, hence `VMAX ≤ max(V1, V2)` under any
passive load, as a structural guarantee rather than a numerical observation.
Confirmed over 240 000 samples across four `vfwd`/`vknee` ratios and three
decades of `vknee`: zero violations.

The subtracted constant is the **saturation current**:

    Is = (gon − goff) · vknee · ln(1 + e^(−vfwd/vknee))  ≈  (gon − goff)·vknee·e^(−vfwd/vknee)

which is precisely a SPICE diode's `Is`, and `vknee` is precisely `n·V_T`. So the
model is not "a smoothed switch that resembles a diode" — below threshold it *is*
the diode exponential, with the right slope and the right saturation current, and
above threshold it saturates into `ron` the way a real junction saturates into its
series resistance.

| Configuration | `vfwd` | `vknee` | derived `Is` | reverse floor |
|---|---|---|---|---|
| Ideal-diode OR-ing controller **(default)** | 25 mV | 1 mV | 248 fA | `roff` |
| Silicon PN | 700 mV | 26 mV (`n·V_T`, n = 1) | 942 fA | `roff` |
| Schottky | 300 mV | 26 mV | **4.53 µA** | `Is` — correctly dominant |
| Degenerate | 2 mV | 1 mV | **2.3 mA** | nonsense; see the guard |

The Schottky row is not a failure: a Schottky's leakage genuinely *is*
microamps, and the model reproduces it from the same two numbers. The guard below
therefore reports `Is` rather than forbidding a large one.

## Behaviour

**Dropout.** `VMAX` = `max(V1,V2) − vfwd − Iload·ron` once the diode is well into
conduction. Verified at `vfwd` = 25 mV, `ron` = 56 mΩ, `V1` − `V2` = 100 mV:

| `Iload` | drop below `V1` | `vfwd + Iload·ron` |
|---|---|---|
| 0 | 8.125 mV | — (subthreshold; see below) |
| 1 µA | 15.211 mV | — |
| 100 mA | 30.596 mV | 30.600 mV |
| 1 A | 81.000 mV | 81.000 mV |

**Unloaded, the drop is *not* `vfwd`.** It is 8.1 mV, not 25 mV, because an
unloaded diode passing only the other branch's nanoamp leakage sits far below its
threshold — `vfwd − vknee·ln(gon·vknee/I_leak)`. That is correct junction
behaviour and it is the single most likely thing to be misread as a bug.

**Load sharing past a critical current.** Once the load pulls `VMAX` below the
*lower* input, both diodes conduct — a real diode-OR shares. Crossover at
`Iload = (V1 − V2)/ron`:

| `Iload` (crossover = 1.786 A) | from `INPUT2` |
|---|---|
| 1.0 A | 0.00 % |
| 1.786 A | 0.49 % |
| 2.0 A | 5.36 % |
| 3.0 A | 20.24 % |

Neither sibling does this: their decision is exclusive by construction, so `VMAX`
just droops further on one input. Whether that is a feature or a divergence from
your silicon depends on the part — state which you expect before reading results.

**Cross-conduction near the crossing is gone.** Peak reverse current into the
lower input, unloaded, sweeping the differential over ±50 mV:

- `VMAX2_DIODE`: **0.43 nA** — pure `roff` leakage, no peak at all.
- `VMAX2_SMOOTH`: **2.0 mA** (= 0.1119·`vknee`/`ron`).

The threshold is what buys this: the lower diode is reverse biased by the input
separation *plus* the upper diode's forward drop, so it is off. **At `vfwd` = 0
the advantage disappears** and the two models have comparable near-crossing
conduction — reverse blocking is a property of the *threshold*, not of the
per-branch topology alone.

## Numerical construction

`limexp()` is the LRM's own junction operator (§4.5) and is used instead of
`exp()`; `ln1p()` (§4.3) is used instead of `ln(1+x)` for accuracy in the
subthreshold tail, where the argument is tiny.

`limexp` still overflows on a large argument — at 1 V of forward drive with
`vknee` = 1 mV the exponent is ~975 — so the argument is clamped and the linear
part added back:

    xc = min(x, 50);   sp = (x − xc) + ln1p(limexp(xc))

Exact in both regimes: for `x` ≤ 50 it is plain softplus; for `x` > 50,
`ln1p(limexp(50))` = 50 to full double precision, so `sp` = `x`, the correct
linear asymptote. The `min()` kink at `x` = 50 has one-sided derivatives agreeing
to 1 part in 10²², far below anything the solver resolves — unlike a clamp at
`x` = 0, where they would differ by ½ and LRM-2023 §4.3's derivative convention
for `min` would actually matter.

## Pattern
**Strategy**, on `vfwd`: one parameter moves the block continuously from an
active OR-ing controller through Schottky to silicon PN, with `Is` following
automatically. No branching, no mode flag, no second model.

## Rejected alternatives

- **Conductance gated on its own branch voltage, `g(vd)·vd`** — the obvious form.
  Rejected: folds back below `vfwd` ≈ 5·`vknee`, measured to −1.783 S at
  `vfwd` = 0. See the table above.
- **The textbook exponential, `Is·(limexp(vd/(n·V_T)) − 1)`** — the LRM's own
  diode example. Correct for a real junction, and *wrong for an OR-ing
  controller*: it has no ohmic region, so the forward drop keeps rising
  logarithmically instead of saturating into `ron`, and modelling `ron` properly
  then needs an internal node and an implicit solve. The softplus form is the
  exponential below threshold **and** ohmic above it, with no extra node. Reach
  for the textbook form only if the subthreshold decade-per-`n·V_T` behaviour
  over many decades is the object of study.
- **`hypot`-based smooth-max softplus, `½(vd + hypot(vd, vknee))`** — monotone,
  overflow-free, no `exp` (and `pitfalls/smoothing.md` Rule 2 praises `hypot` for
  exactly this). Rejected on the tail: it decays algebraically, `~vknee²/(4|vd|)`,
  so at 1 V of reverse bias the "blocked" path still passes **4.5 µA** of forward
  current. Blocking needs an exponential tail; an algebraic one is not blocking.
- **Reusing `VMAX2_SMOOTH` with a reverse-blocking factor.** Two knees to size
  against each other, a partial loop through `VMAX`, and it keeps the
  differential comparison that this model deliberately replaces. Strictly more
  machinery for strictly less structure.
- **Keeping a `_SEL` output.** Same reasoning as `VMAX2_SMOOTH`: a per-branch
  diode has no selection state, and near the crossover no single input *is*
  selected. Publishing one would be inventing information.

## Known gaps (deliberate, not oversights)

- **No dynamic reverse-recovery, no junction capacitance.** The block goes from
  conducting to blocking instantaneously in the solver's sense; there is no
  `Qrr`, no `ddt()` charge term. For a real diode-OR fed by a fast-collapsing
  input, reverse recovery is the current spike this model does not have. It is
  one `ddt()` term away if it matters — flagged rather than added unasked.
- **No temperature dependence.** `vknee` = `n·V_T` is a fixed parameter, not
  `$vt($temperature)`, and `Is` has no `XTI`/`Eg` law. A thermal sweep changes
  nothing here. Deliberate: the moment `$vt` appears this stops being a
  configurable OR-ing element and becomes a silicon diode model.
- **`ron` is the diode's series resistance and the controller's `Rds(on)` at
  once.** For an OR-ing FET they are the same number; for a real diode-OR the
  bulk resistance is usually much larger than a FET's. Set it accordingly.
- **Unloaded drop is subthreshold, not `vfwd`** — see above. Not a gap so much as
  a documented reading hazard.
- **Load sharing past `(V1−V2)/ron`** — correct for a diode-OR, divergent from an
  ideal max selector. Know which you are modelling.
- **No UVLO, no `VINT` dependence, constant `iq`** — inherited from the family,
  unchanged.
- **`limexp` has no precedent in this repository.** It is the LRM's own
  recommended construct for junctions and Symphony is expected to support it, but
  "elaborating is not evidence" — this one needs a dc sweep *and* an ac run
  before anything is built on it.
