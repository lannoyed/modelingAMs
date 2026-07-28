# Pattern: Op-amps / LDOs / Filters (conservative `electrical`)

## When to use
Blocks that load their nodes (draw/source current) and obey KCL/KVL. Modeled with
`electrical` discipline, `V()`/`I()` access, `<+` contributions.

## Spec template
- Ports: inp, inn, out, vdd, vss (all `electrical`).
- Params: gain [V/V], gbw [Hz], rout [Ohm], vos [V], slew [V/s], vmax/vmin (rails).
  Every one range-guarded.
- Equations: single-pole rolloff via `laplace_nd`; slew via `slew()`; output clamp via
  smooth tanh limiter, NOT a hard `if`.

## Vetted skeleton
Live reference: no op-amp is shipped in `src/models/` yet. The smooth-limiter
idiom this skeleton uses for the rail clamp is worked out in full, with its
convergence rationale, in `src/models/analog/generic_vlim_isource.vams`.

```verilog
`timescale 1ns / 1ps
`include "disciplines.vams"
`include "constants.vams"

module opamp1p(inp, inn, out, vdd, vss);
  // Single-pole op-amp macromodel. Why: fastest-converging small-signal model that
  // still captures GBW, slew, and rail clamp for closed-loop AC/tran.
  inout inp, inn, out, vdd, vss;
  electrical inp, inn, out, vdd, vss;

  parameter real gain  = 1.0e5 from (0:inf);      // open-loop DC gain [V/V]
  parameter real gbw   = 10e6  from (0:inf);      // gain-bandwidth [Hz]
  parameter real rout  = 100.0 from (0:inf);      // output resistance [Ohm]
  parameter real vos   = 0.0   from [-10m:10m];   // input offset [V]
  parameter real slewr = 10e6  from (0:inf);      // slew rate [V/s]

  real vin, vpole, vclamp, vhi, vlo, wp;

  analog begin
    wp  = gbw / gain;                             // dominant pole [rad/s] = GBW/A0
    vin = V(inp, inn) + vos;

    // Rails as vss-referred differences, so every quantity below shares one
    // reference. Mixing V(x) (ground-referred) with V(x, vss) in the same
    // expression is how a rail-aware macromodel silently gets the wrong answer
    // the first time it is used on a split or level-shifted supply.
    vhi = V(vdd, vss) - 0.2;                      // rail headroom
    vlo = 0.2;

    // dominant pole: first-order lag, differentiable -> Newton-friendly
    vpole = slew( laplace_nd(vin, {gain}, {1, 1/wp}), slewr );

    // smooth rail clamp (no hard if -> avoids convergence kinks)
    vclamp = vlo + (vhi - vlo)*(0.5 + 0.5*tanh(4.0*(vpole-(vhi+vlo)/2)/(vhi-vlo)));

    // ONE contribution to the output branch, in Norton form: open-circuit it
    // settles at V(out,vss) = vclamp, and loading it drops the output through
    // rout. That is what rout is for.
    I(out, vss) <+ (V(out, vss) - vclamp) / rout;
  end
endmodule
```

**Do not contribute both `V()` and `I()` to the output.** This skeleton carried
```verilog fragment
V(out, vss) <+ vclamp - V(vss);            // WRONG, paired with the next line
I(out)      <+ (V(out) - vclamp) / rout;   // identically zero
```
until 2026-07-28. The potential contribution pins `V(out) = vclamp`, so the
current contribution's numerator is zero by construction: `rout` is dead code and
the modelled output impedance is **zero**, silently. It is the natural thing to
write — one line for the value, one for the resistance — which is exactly why it
needs saying. Pick the branch form (`V(...) <+`, a stiff source) or the Norton
form (`I(...) <+`, a source behind a resistance); never both on one branch.

**Known simplification: `slew()` sits outside `laplace_nd()`**, so it limits the
rate of the *filter output*. A real amplifier slews because a finite tail current
charges the compensation capacitor — the limit lives inside the loop, ahead of
the pole. The macromodel form is standard and good enough for closed-loop
settling work; it is wrong if the question is slew-limited distortion or
overload recovery.

## Stimulus plan (what to drive — report, not a driver module)
- **Small-signal sweep:** differential input swept across its linear range to expose DC
  gain and the onset of clamping. Corners: min/typ/max `gain`, `vos` extremes.
- **Large step:** input step spanning most of the rail range to exercise `slewr` — the
  interesting behavior is the slope limit, so size the step so slewing dominates.
- **Rail approach:** drive the input so the output is pushed toward each rail to
  confirm the smooth clamp engages without a kink.
- Translation: "GBW = how fast the amp reacts; low GBW => sluggish closed-loop response
  and possible ringing." Note this next to whichever sequence probes speed.

## Extensions
- LDO: pass-device `I(out) <+ gm*V(err)` + load-reg loop + PSRR pole.
- Filters: cascade `laplace_nd` biquads; each biquad its own instance (composition).
