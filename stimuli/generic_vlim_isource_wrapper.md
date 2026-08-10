# Stimulus Plan — `generic_vlim_isource_wrapper`

Written plan only — no testbench, no `.do` scripts, no driver module.

This module contains no physics: it selects a row of a range table and
instantiates one `generic_vlim_isource`. So this plan deliberately does **not**
re-test the envelope, the sign convention, or monotonicity —
[`stimuli/generic_vlim_isource.md`](generic_vlim_isource.md) owns those, and
re-testing them here would just be testing the core twice. What this plan tests
is **the claim the wrapper exists to make**: that every row of the ladder is
usable, and that the row boundaries behave.

## Ports to drive

| Port | Kind | Not supplied by the module |
|---|---|---|
| `p`, `n` | electrical (conservative) | the load. `n` needs a DC path to ground |
| `vlim_hi`, `vlim_lo` | electrical (read, never loaded) | **the rails.** Nets, not parameters — two DC sources for a fixed window, ramps for a moving one. A floating rail net is a singular node |
| `en` | digital `wire` | edge generation |

## Core sequences

1. **Walk the ladder (the defining measurement).** For each `range_idx` 0…10, set
   `iset` = full scale for that row and run the load-resistance sweep from
   [`stimuli/generic_vlim_isource.md`](generic_vlim_isource.md) sequence 1.
   Expected, on **every** row: a flat plateau at `iset`, a knee, then a rail
   plateau — with the *fractional* knee sharpness looking identical on a
   normalised plot. That invariance across ten decades is the whole point of the
   table. Reference numbers: corner error 0.010% of full scale, knee width 1e-5 V,
   on all eleven rows.

2. **The two requirement endpoints, explicitly.** `range_idx` = 0 with
   `iset` = 1 nA, and `range_idx` = 10 with `iset` = 9 A. Expected delivered
   current 9.99995122e-10 A (−4.88e-6 relative) and 8.99999938 A (−6.84e-8). These
   are the two numbers the whole design exists to produce; check them before
   anything else.

3. **Knee resolvability, per row.** On each row, sweep `V(p,n)` finely (steps
   ≤ 1 µV) through the corner at `V ≈ V(vlim_hi) − rcomp·isrc` and differentiate
   numerically. Expected: `dI/dV` transitions smoothly from ~0 to `gcomp` over
   roughly ±1e-5 V, passing through half of `gcomp` at the corner. **A step rather
   than a ramp means the knee has fallen below solver resolution on that row** —
   which is precisely the failure the ladder exists to prevent, and it will not
   show up in any measurement that does not step finer than 1 µV.

4. **Below-full-scale operation within a row.** Hold `range_idx` = 6 (1 mA) and
   sweep `iset` = 1 mA, 100 µA, 10 µA, 1 µA. Expected: corner error grows as
   `FS/|iset|` — 0.010% at full scale, 0.10% at FS/10, 1.0% at FS/100 — because
   `ismooth` is pinned to the *range*, not the setpoint. The `$warning` must fire
   from FS/10 downward. This sequence is what makes the downranging convention
   concrete rather than advisory.

5. **Range boundary, both directions.** With `iset` fixed at, say, 8e-4 A, compare
   `range_idx` = 6 (in range, 76% of FS) against `range_idx` = 7 (in range but at
   7.6% of FS, so the warning fires) and `range_idx` = 5 (`|iset|` above that
   row's `imax` = 105 µA, so the error fires). Exposes all three checks and shows
   that the *same* setpoint on adjacent rows gives measurably different corner
   error — the visible cost of picking the wrong range.

6. **Overrange headroom.** On any row, set `iset` between FS and `1.05·FS` — e.g.
   `range_idx` = 6 with `iset` = 1.02 mA. Expected: accepted without error (that
   is what overrange is *for*), delivered correctly, and the `imax` clamp not yet
   engaging. Then `iset` = 1.06 mA must error. Confirms the bound is `imax` and
   not full scale.

7. **A disabled instance beside a live one, on different rows.** The sequence this
   module makes possible and that nothing else covers. Put a `range_idx` = 10
   instance (`rout` = 1e4 Ω) and a `range_idx` = 0 instance (`rout` = 1e11 Ω) on
   the same node; enable only the low-current one; leave the load open. Expected:
   the live instance rails at `V(vlim_hi)` — **3 V, not 10 µV**. Before the
   shunt-gating fix of 2026-08-05 the disabled instance shunted its row's `rout`
   and collapsed the live one by 3e7×. Then repeat with the enables swapped.

8. **Mid-run range change — the autorange sequence.** Force the wrapper's own
   knob: `force iwrap.range_idx = 9;` mid-run. Expected: `ROW_*` follow within the
   same timestep, the core's live values track them through the wrapper's
   `force`s, and the delivered current lands on the new row's characteristic. This
   is the sequence that proves the `force`-based drive works at all — with only
   the `#( ... )` overrides the range would be frozen at elaboration and `ROW_*`
   would be decoration.

   Raise `iwrap.tsmooth` to something relay-like (1 µs–1 ms) **before** the switch:
   the 1 ns default commands ten decades of node time constant inside a
   nanosecond. Expected with a realistic edge: a smooth transition, no timestep
   collapse, and `|isrc|` never exceeding the larger of the two `imax` values at
   any instant (`transition()` is a monotone interpolator with no overshoot, so
   this is a real bound, not a hope).

   Also force `iwrap.iset` on its own, without changing range, and confirm the
   downrange warning fires when it crosses FS/10 — the checks must follow a forced
   setpoint, not only an elaboration-time one.

   Finally, force `iwrap.range_idx` **out of bounds** (−1, 11). Expected: the
   `$error` from `check_range`, *and* `select_row()`'s clamp putting the run on
   the nearest valid row so it continues rather than leaving `ROW_*` stale. This
   is the point-of-use guard, and it is the one an elaboration-time `from [0:10]`
   cannot provide.

9. **Every row elaborates.** Sweep `range_idx` 0…10 with `iset` = 0 and no load.
   A cheap smoke test that every literal in the table is well-formed and that no
   row produces a singular matrix at `t = 0`. `iset` = 0 must not trigger the
   downrange warning.

9b. **The force block covers every core value.** Probe `u_core.ismooth_rel` and
   `u_core.cout` at `t > 0` and confirm they read **0** and **200 pF**, not the
   core's own defaults of 1e-3 and 1 pF. Because there are no parameter
   overrides, anything the wrapper forgets to `force` silently keeps the core's
   default — this already happened once, and at row 6 it made smoothing 5× too
   large (1e-6 A instead of 2e-7 A). Re-run this probe whenever a parameter is
   added to the core.

9c. **Row-invariant spot check.** For each row, read `u_core.rcomp` and
   `u_core.ismooth_abs` and confirm their product is **1e-5 V** — the knee width
   the solver needs, and the one relation that must survive any future edit to a
   `case` arm. Confirm `u_core.imax / ROW_FS` = 1.05 on every row too. These
   replace the `@(initial_step)` ladder assertion the array-based version needed;
   with one statement of the ladder there is nothing left to cross-check, so the
   invariant is checked directly instead.

9d. **AC analysis on every row.** Run a small-signal AC sweep at each
   `range_idx`. The array-based version of this module passed compilation and
   then died at `(vasim-4224) Internal Error ... (analog AC computation in
   progress)`; nothing in a DC or transient sequence would have caught it. Any
   structural change to this file should re-run this.

10. **Out-of-range index at elaboration.** `param_range_idx` = 11 or −1.
    Expected: rejected at **elaboration** by `from [0:10]`, before any simulation
    runs. Distinct from the forced case in sequence 8, which cannot be caught that
    way and is why `bound_idx` exists as well — two guards for two different
    arrival paths, exactly as the core bounds its divisors both at seed time and
    at point of use.

## Corners / parameter settings to exercise

| Parameter | Corner values | Why |
|---|---|---|
| `range_idx` | every value 0…10, at elaboration **and** forced mid-run | sequences 1 and 8. The table is only as good as its worst row, and the bottom three (where `rout` is capped at `rout_max`) are the ones to distrust |
| `iset` | FS, 0.9·FS, FS/10, FS/100, 0, negative, 1.02·FS | sequences 2, 4, 6. Negative on any row checks the sink path still works when `ismooth` comes from the range rather than the setpoint |
| `V(vlim_hi)`, `V(vlim_lo)` | ±3 V, asymmetric (0/3.3), narrow (100 mV), crossed, and ramping | inherited from the core, but worth re-running on rows 0 and 10 — the `@(initial_step)` knee-vs-window check has a very different margin at `rcomp` = 5e7 Ω than at 5e-3 Ω |
| `en` | clean 0/1, `x`, and staggered between two instances | sequence 7 |
| `trise`, `tfall` | 0.1 ns vs the load time constant | edge speed must not change the steady-state delivered current |
| `u_core.rout_off` | default 1 TΩ, and deliberately below `rout` | the second case must produce the core's `$warning` — a disabled state stiffer than the enabled one is nonsense |

## Translation notes

- **Range (sequences 1, 5):** "which rotary-switch position the instrument is on."
  It does not change what the source is *asked* to deliver — it changes the
  hardware delivering it, and therefore output impedance, ceiling and resolution
  floor together. That togetherness is why it is one index and not four knobs.
- **Why `rcomp` grows on low ranges (sequence 3):** not physics. A real
  compliance regulator is 0.1–1 mΩ on every range, and a real SMU on its 1 nA
  range still holds 20 V into a dead short. `rcomp` is inflated here so the knee
  stays wide enough *in volts* for the solver to see. Anyone reading `rcomp` =
  5e7 Ω as an output impedance will draw the wrong conclusion about the hardware.
- **Corner error vs setpoint (sequence 4):** "how much current the model gives up
  at the knee, as a fraction of what you asked for." Pinned to the range, so it
  degrades as you turn the setpoint down within a row — which is exactly why real
  instruments autorange, and what the warning is telling you.
- **The 1 nA floor (sequence 2):** not a modelling choice.
  `` `CURRENT_ABSTOL``/reltol = 1e-9 A exactly, so at 1 nA the solver's absolute
  tolerance has caught up with its relative one. Tightening `abstol` is not an
  escape: it is a *nature* attribute, and a node takes the smallest `abstol` of
  every nature attached to it — so one low-range port drags every node it touches
  with it, including one shared with a 10 A instance.
