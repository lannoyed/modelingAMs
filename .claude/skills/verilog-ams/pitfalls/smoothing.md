# Pitfall: Smooth min/max — resolvability, cancellation, composition

Smoothing a `min`/`max` is the standard way to make a limiter, clamp or envelope
converge. All three rules below are about the same failure mode: **a model that
looks smooth on paper and behaves as a hard `min()` in the simulator.**

## Rule 1 — the knee must be resolvable in the SOLVER's domain, not yours

You specify `eps` in whatever domain the physics lives in. Newton works in
**volts**. Those are not the same domain, and the conversion factor is the local
`dV/dI` of the branch.

For an envelope between a flat source line and a regulator line of slope
`-1/rcomp`, the knee's width in volts is:

    knee_V = eps * rcomp          (eps in amps)

Newton's iterates stop moving once `|dV| < `` `VOLTAGE_ABSTOL``. A knee narrower
than that is one **no accepted iterate can ever land inside** — the solver samples
only the two straight segments and sees an abrupt `0 -> gcomp` conductance step.
The model is a hard `min()` with extra arithmetic.

**Floor it, in the solver's domain:**

```verilog fragment
localparam real VKNEE_MIN = 10.0 * `VOLTAGE_ABSTOL;   // 1e-5 V
// ... eps specified in the current domain, then floored in the voltage domain:
eps = max(eps_rel * iset_mag, eps_abs);
eps = max(eps, VKNEE_MIN * gcomp);        // gcomp = 1/rcomp
```

Measured on `generic_vlim_isource` with `eps` = 1e-6 A and `rcomp` = 10 mOhm:
knee = **10 nV against a 1 uV abstol**. The derivative went `0 -> -gcomp` inside
±10 nV, two decades below where iterates stop. After the floor, ±20 uV — and the
same sweep shows the derivative passing smoothly through half of `gcomp` at the
corner.

### The corollary that bites: the floor constrains your parameters

Once `eps >= VKNEE_MIN/rcomp`, the *fractional* corner error is at least

    VKNEE_MIN / (2 * rcomp * |iset|)

so a very stiff `rcomp` makes an accurate clamp and a convergent one mutually
exclusive. At `rcomp` = 10 mOhm that floor is 50 % of a 1 mA setpoint. The fix is
not a smaller `eps` — it is a physically larger `rcomp`, or a range abstraction
that raises `rcomp` as the current range falls (`patterns/range_table.md`).

**A parameter that cannot span its required range is the symptom.** A single fixed
`rcomp` cannot serve 1 nA and 9 A: at 1 nA the floored `eps` is 10 000x the
setpoint. The flat region still delivers correctly, so the failure is invisible
unless you look at the knee.

## Rule 2 — use the min-anchored form, not the direct one

The textbook form subtracts two operands to produce the answer:

```verilog fragment
// DON'T: error floor is one ulp of the LARGER operand
smin = 0.5 * (a + b - sqrt((a-b)*(a-b) + eps*eps));
```

When the operands differ by decades — a milliamp source line against a
rail-regulator line worth hundreds of amps — that is catastrophic cancellation.
Use the algebraically identical form that computes only the small correction:

```verilog fragment
// DO: min/max is exact, the correction is small, no large-operand subtraction
analog function real smoothmin;
    input a, b, eps;
    real a, b, eps;
    real d;
    begin
        d = a - b;
        smoothmin = min(a, b) - 0.5 * eps * eps / (abs(d) + hypot(d, eps));
    end
endfunction
```

`smoothmax` is the same with `max` and `+`.

Three things this buys:
- **Accuracy at small setpoints.** The direct form returned a 1 pA setpoint 2.3 %
  high at ±3 V rails, and **exactly zero** at ±300 V rails (an ordinary HV-SMU
  spec). The min-anchored form returns 1 pA bit-exact.
- **`hypot` removes the last overflow path.** `d*d` halves the usable exponent
  range, and overflow there yields `0.5*(a+b-inf)` = `-inf`, then `-inf + inf` =
  NaN in the second stage. `hypot(d,eps)` never forms the square.
- **Exact monotonicity.** A 200 k-point sweep showed the direct form producing
  positive increments of 5.7e-14 A — pure roundoff, but enough to sit above
  `` `CURRENT_ABSTOL`` at small `eps`. The min-anchored form: zero violations.

**The hard `min()` inside does not reintroduce a derivative discontinuity.** The
correction term carries an equal and opposite kink in `|d|` at `d = 0`
(`d(min)/d|d|` = −½ against `d(corr)/d|d|` = +½), so the sum is C¹ even though
neither term is. LRM-2023 §4.4 defines the derivative at the corner: "The min(),
max(), and abs() functions have discontinuous derivatives; it is necessary to
define the behavior of the derivative of these functions at the point of the
discontinuity."

Denominator is `>= eps > 0`, so there is no divide-by-zero and no negative
radicand — provided `eps` is floored above zero (Rule 1).

## Rule 3 — composed smooth min/max is order-dependent

`max(min(a, hi), lo)` is order-independent for **hard** clamps when `lo < hi`. It
is **not** once smoothed. The two orders agree only while the operand separation
dominates `eps`:

| params (V=0) | separation | eps | min→max | max→min | hard |
|---|---|---|---|---|---|
| separation >> eps | 600 A | 1e-6 | 1.000000e-3 | 1.000000e-3 | 1.000000e-3 |
| `rcomp`=1k, `iset`=1 A, **default** eps_rel | 6e-3 A | 1e-3 | **3.0411e-3** | 2.99975e-3 | 3.0000e-3 |
| same, eps_rel=1 | 6e-3 A | 1 A | **4.063e-1** | −1.776e-1 | 3.0e-3 |

Row 2 uses *default* smoothing and lifts the result 1.37 % **above** the upper
clamp line — the clamp stops clamping. Row 3, evaluated 2 V past the upper limit
where the block should *sink* 2 mA, **sources 402 mA**: sign inverted, compliance
gone.

Reachable when `eps * rcomp >~ (hi - lo) / 10`. Guard it:

```verilog fragment
@(initial_step)
    if (eps * rcomp > 0.1 * window_v)
        $error("%m: knee %g V exceeds 10%% of the window %g V", eps * rcomp, window_v);
```

Do **not** "fix" it by capping `eps` against the window if the window comes from
node voltages — that injects V-dependence and a hard switch into the smoothing
width. Report the configuration instead.

### If the clamp bounds come from NETS, pre-order them

Two parameters can be checked once for `hi > lo`. Two node voltages cannot — and
the ordering can fail **transiently**, mid-Newton, even when the converged
solution is well ordered. An inverted window makes the two envelopes fight, which
is a sign-inverted characteristic and a diverging solve.

```verilog fragment
hi_e = smoothmax(V(hi_net), V(lo_net), VKNEE_MIN);
lo_e = smoothmin(V(hi_net), V(lo_net), VKNEE_MIN);
// hi_e >= lo_e is now an IDENTITY at every iterate, not a hypothesis
// and (hi_e - lo_e) == hypot(dv, VKNEE_MIN) >= VKNEE_MIN > 0
```

Bonus: the window can no longer be zero, so nothing downstream divides by it, and
a deliberately crossed pair degrades to a narrow window at the crossing point
instead of diverging.

## Quick triage

1. Compute `eps * dV/dI` for your knee. Is it above `` `VOLTAGE_ABSTOL``? If not,
   the model is a hard `min()` however smooth the algebra looks.
2. Sweep the derivative across the corner with steps finer than
   `` `VOLTAGE_ABSTOL``. A step rather than a ramp is the failure.
3. Are the smoothmin operands within a few decades of each other? If not, use the
   min-anchored form.
4. Is `eps * dV/dI` small compared to the span the clamp is limiting? If not, the
   composition order matters and the clamp may not clamp.
5. Do the clamp bounds come from nets? Pre-order them.

---
**History:** dated entries, including the reproduced numbers behind every figure
above, are in [`smoothing.history.md`](smoothing.history.md). Read them when
reconsidering a rule, not when applying one.
