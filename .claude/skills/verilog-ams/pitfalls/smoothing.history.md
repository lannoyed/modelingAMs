# History — smoothing pitfall

Dated entries behind [`smoothing.md`](smoothing.md). Read when reconsidering a
rule, not when applying one.

## 2026-08-05 — created, from a five-reviewer audit of `generic_vlim_isource`

The model was written specifically to avoid a hard `min()`, documented that intent
at length in its header, and **was behaving as a hard `min()` at its own default
parameters.** Every rule in the file comes from that audit. Numbers below were
each reproduced independently of the reviewer that raised them.

### Rule 1 — knee resolvability

Defaults at the time: `eps_rel` = 1e-3, `iset` = 1 mA → `eps` = 1e-6 A;
`rcomp` = 10 mOhm. Knee width `eps*rcomp` = **10 nV** against
`` `VOLTAGE_ABSTOL`` = 1 uV, i.e. 100x too narrow.

Derivative swept across the corner, before the floor:

```
V−Vcorner      dIsrc/dV      fraction of −gcomp
   1.0e-06       −99.92           0.999      ← fully on the rail line
   1.0e-08       −85.29           0.853
   0.0e+00       −49.96           0.500      ← corner
  −1.0e-08       −14.63           0.146
  −1.0e-07        −0.248          0.002      ← fully on the flat line
```

The whole transition sits inside ±10 nV. After flooring `eps >= VKNEE_MIN*gcomp`
and raising `rcomp` to 1 Ohm, the same sweep spans ±20 uV.

One reviewer additionally claimed the smoothing was *annihilated* in floating
point — that `sqrt(d*d+e*e) == |d|` bit-exactly once `e^2/d^2 < eps_mach`. True
(threshold `|d| >= 1 A` at `e` = 1e-6), but **harmless**: at that separation the
true correction is `e^2/(4|d|)` = 2.5e-13 A, and `min()` is the right answer
anyway. The claim was dropped from the rule file. Recorded here because it is a
plausible-sounding analysis that does not survive checking, and the next person
may re-derive it.

### The corollary — a fixed `rcomp` cannot span 10 decades

Requirement was `iset` from 1 nA to 9 A. With `rcomp` = 1 Ohm the `VKNEE_MIN`
floor pins `eps` at 1e-5 A on every low range:

| `iset` | `rcomp` | `eps` | which floor binds | `eps`/`iset` | knee usable? |
|---|---|---|---|---|---|
| 9 A | 1 Ohm | 9e-3 | `eps_rel` | 0.001 | yes |
| 1 mA | 1 Ohm | 1e-5 | `VKNEE_MIN*gcomp` | 0.01 | yes |
| 1 uA | 1 Ohm | 1e-5 | `VKNEE_MIN*gcomp` | 10 | **no** |
| 1 nA | 1 Ohm | 1e-5 | `VKNEE_MIN*gcomp` | **1e4** | **no** |
| 1 nA | 5e7 Ohm | 2e-13 | `eps_abs` | 0.01 | yes |

At 1 nA the corner smoothing was 10 000x the setpoint. The **flat region still
delivered correctly** (−5.5e-12 relative), which is why nobody had noticed: only
the knee was destroyed, and no DC-operating-point check looks there. This is what
drove `patterns/range_table.md`.

### Rule 2 — cancellation, and a correction to the model's own header

The direct form `0.5*(a+b-sqrt(d^2+e^2))` extracted a milliamp answer by
subtracting two ~300 A quantities — 5.8 decades of cancellation, error floor one
ulp of the large operand (5.7e-14 A):

| `iset` | delivered | rel err |
|---|---|---|
| 1 A | 0.99999999999446 | −5.5e-12 |
| 1 mA | 9.9999999997635e-4 | −2.4e-11 |
| 1 nA | 9.999894e-10 | −1.1e-5 |
| **1 pA** | **1.02318e-12** | **+2.3 %** |
| 1 fA | **0.0 exactly** | −100 % |

At ±300 V rails, 1 pA also returned exactly zero. Accuracy criterion for 1 %:
`|iset| > 2.2e-14 * vlim_hi/rcomp` = 6.6 pA at the then-defaults.

Monotonicity was *numerically* violated by the direct form: a 400 k-point sweep
showed a maximum positive increment of 5.68e-14 A, exactly `ulp(600)/2` — pure
roundoff, not a modelling error. The analytic derivative was strictly negative
throughout. After switching to the min-anchored form, a 200 001-point sweep over
±40 V gave **worst increment +0.000e+00** on every range tested.

The model's header had claimed the direct form's radicand was "strictly positive
by construction (no negative-radicand hazard)" and cited that as the reason to
prefer it over a softplus. Still true — but it says nothing about cancellation,
which was the actual defect. Header corrected to name both properties separately.

### Rule 3 — order dependence, and a false comment

The model carried the comment *"vlim_lo < vlim_hi is guarded above, so this can
never undo the upper clamp."* Disproved by construction:

```
rcomp=1k, iset=1A, DEFAULT eps_rel=1e-3, V=0:
   min→max = 0.00304113    hard = 0.003     → +1.37% ABOVE the upper rail line
rcomp=1k, iset=1A, eps_rel=1, V=+5 (2V above vlim_hi):
   rail line = -2.0 mA  (model should SINK 2 mA)
   min→max   = +401.6 mA     ← SOURCES instead. Sign inverted.
   max→min   = -182.1 mA
```

Row 1 needs only *default* smoothing. Comment deleted, guard added.

A reviewer proposed capping `eps` against the window instead. Rejected: once the
window comes from nets, the cap makes `eps` V-dependent and introduces a hard
switch into the smoothing width. The relation is checked and reported instead.

### Rule 3b — pre-ordering net-derived bounds

Added when `vlim_hi`/`vlim_lo` became `input electrical` rather than parameters.
The hazard is not the steady state but the **transient**: a Newton iterate can
invert two node voltages even when the converged solution is well ordered.
Pre-ordering through the same smooth max/min makes `hi_e >= lo_e` an identity at
every iterate. Verified: deliberately crossed rails (`vhi` = −1 V, `vlo` = +1 V)
degrade to a 2 V window at the crossing and keep converging, monotone throughout.

### Related: `ISMOOTH_MIN` was the wrong criterion

A separate floor `eps >= 10 * `` `CURRENT_ABSTOL`` had been added alongside the
voltage-domain one. On a low range with a large `rcomp` it became the *binding*
floor and pushed the bottom-decade corner error from 0.05 % to 0.54 % for nothing
— resolvability is a voltage-domain property and `VKNEE_MIN*gcomp` already
enforces it. Reduced to `1 * `` `CURRENT_ABSTOL``, whose only job is keeping the
correction denominator off zero.
