# Pattern: range table (Factory) — one model, many decades

## When this applies

A leaf model has a parameter that must span far more dynamic range than any one
parameter set can serve. The tell is that some *other* parameter has to move with
it: a smoothing width that must stay resolvable
(`pitfalls/smoothing.md` Rule 1), an output impedance, a ceiling.

Concrete case: `generic_vlim_isource` had to accept `iset` from 1 nA to 9 A. Its
compliance knee is only resolvable while `eps * rcomp > `` `VOLTAGE_ABSTOL``, so a
single fixed `rcomp` made the knee 10 000x the setpoint at 1 nA. `rcomp` *has* to
rise as the current range falls.

## The shape

Two layers. **Do not reparameterise the leaf** (see the traps below).

- **Leaf** — unchanged, parameters independent and directly measurable. It stays
  usable as an on-chip bias source or cascode leg, where "range" is meaningless.
- **Wrapper** (`<leaf>_wrapper`) — owns the ladder as a `case` on an index,
  instantiates exactly one leaf, and drives it. Pure composition: no `analog`
  block, no contributions, no node access.

```verilog fragment
localparam integer IDX_MIN = 0;
localparam integer IDX_MAX = 10;

parameter integer param_range_idx = 6 from [0:10];
parameter real    param_iset      = 1e-3 from [-inf:inf];

integer range_idx;              // forceable: this is the rotary switch
real    iset;
real ROW_FS, ROW_RCOMP, ROW_ROUT, ROW_IMAX, ROW_ISMOOTH;

task select_row(input integer idx);
    integer i;
    begin
        // Clamp BEFORE the case: an out-of-range force lands on the nearest
        // valid row so the maths stays defined; check_range() reports it.
        i = (idx < IDX_MIN) ? IDX_MIN : ((idx > IDX_MAX) ? IDX_MAX : idx);
        case (i)
             0: begin ROW_FS = 1e-9; ROW_RCOMP = 5e7; ROW_ROUT = 1e11; ROW_IMAX = 1.05e-9; ROW_ISMOOTH = 2e-13; end
             // ... one arm per decade ...
            10: begin ROW_FS = 1e1;  ROW_RCOMP = 5e-3; ROW_ROUT = 1e4; ROW_IMAX = 1.05e1;  ROW_ISMOOTH = 2e-3;  end
            // Unreachable after the clamp. Present so that widening IDX_MAX
            // without adding a row fails loudly instead of leaving ROW_* stale.
            default: begin
                ROW_FS = 1e-3; ROW_RCOMP = 5e1; ROW_ROUT = 1e8; ROW_IMAX = 1.05e-3; ROW_ISMOOTH = 2e-7;
                $error("%m: no ladder row for index %0d", i);
            end
        endcase
    end
endtask

initial begin
    range_idx = param_range_idx;  iset = param_iset;
    select_row(range_idx);
    check_range(range_idx, iset, ROW_FS, ROW_IMAX);
end

// Follow a forced index. EXPLICIT sensitivity, not @(*): this block writes
// ROW_* and then reads them at the check_range call site, which under @(*)
// would put them in their own inferred sensitivity list and retrigger it.
always @(range_idx) begin
    select_row(range_idx);
    check_range(range_idx, iset, ROW_FS, ROW_IMAX);
end

always @(iset)                  // forced setpoint: recheck, same row
    check_range(range_idx, iset, ROW_FS, ROW_IMAX);

<leaf> u_core ( .p(p), .n(n) /* ... */ );

// force is a procedural continuous assignment, so the leaf TRACKS ROW_* for
// the whole run rather than sampling once.
initial begin
    force u_core.rcomp       = ROW_RCOMP;
    force u_core.ismooth_abs = ROW_ISMOOTH;
    force u_core.ismooth_rel = 0.0;        // constants forced too - see below
    // ... EVERY live value of the leaf ...
end
```

## Five things that are not optional

1. **`case`, not a parameter array.** Arrays are legal (LRM-2023 §3.4.4) and
   unusable in Symphony — three escalating failures, one of which only appears
   during AC. `symphony_deviations.md` row 3.
2. **Force everything, including the constants.** An array element is rejected in
   a parameter override, so there are no overrides — and anything you *don't*
   force silently keeps the **leaf's** default. This bit the first
   implementation: `ismooth_rel` stayed at the leaf's `1e-3` instead of `0`,
   making smoothing 5x too large and reintroducing exactly the setpoint
   dependence the table existed to remove. Add a parameter to the leaf and it
   must be added to the force block.
3. **The index is forceable, and reaches the leaf by `force`, not by override.**
   An override resolves at elaboration (LRM-2023 §6.3) and cannot change later,
   so overrides alone freeze the range and the `ROW_*` variables become
   decoration. `force` is a procedural continuous assignment (§8.5) and tracks.
4. **Clamp the index at the point of use.** `from [0:10]` catches a bad
   elaboration-time value; only a runtime clamp catches a forced one. Two guards
   for two arrival paths — same division of labour a leaf uses for its divisors.
5. **The wrapper does the forcing, not the caller.** If your header tells the
   caller to `force u_core.<x> = ...` by hand, the wrapper is encapsulating
   nothing. That is a design smell with a specific cause: treating the wrapper as
   a *configuration* layer (runs once at elaboration) when the requirement needs
   an *active driver*.

## Choosing the range ratio

**1:10.** Three independent arguments converge, and it is what Keithley
2400/2600 and Keysight B2900 ship:

- **Corner error** at the bottom of a range is `(eps/FS) * R / 2` — *linear* in
  the ratio. At `eps/FS` = 2e-4: 0.10 % at R=10, 1.0 % at R=100, 10 % at R=1000.
- **Resolution** under 0.1 % at the bottom of a range needs `R <= 1e-3 * 2^N`:
  14 bit for 1:10, 17 for 1:100, 20 for 1:1000. Real instrument DACs are 18–20
  bit, so 1:100 is barely feasible with no margin.
- **Overrange** of 1.05 is the literal instrument convention (±1.05 A, 105 mA,
  10.5 mA...). Verify it does not eat your setpoint: at 90 % of full scale the
  smooth clamp cost 1.71 ppm.

## Generating the rows

Pick one constant per column and derive every row from it, then **write the
literals into the `case` and check them back against the rule**. The rule is
documentation; the literals are what runs.

The row invariant worth stating in the file: whatever makes the leaf converge
must hold on every row. For the SMU case that is `ROW_RCOMP * ROW_ISMOOTH` =
1e-5 V (the knee width, `pitfalls/smoothing.md` Rule 1) and
`ROW_IMAX / ROW_FS` = 1.05 — both verified by parsing the arms back out of the
file.

## Two reasoning traps this pattern exists to avoid

**The bijection fallacy.** It is tempting to *reparameterise* the leaf instead —
replace `{rout, rcomp, imax}` with `{irange, vreg, vdroop}` and derive the first
three. The pitch writes itself: "now every reachable combination is physical."
**It cannot be true.** The map is invertible (`irange = imax/1.05`,
`vreg = rcomp*irange`, `vdroop = rout*irange`), and a change of coordinates
cannot shrink a reachable set. Every unphysical combination stays reachable, just
spelled differently — `irange=1e-3, vreg=1e3, vdroop=1e-6` gives `rcomp` = 1 MOhm
against `rout` = 1 mOhm and passes every check the proposal defined.

Whatever a reparameterisation appears to buy, check whether the benefit is
actually coming from the *validation you added alongside it*. If so, add the
validation and keep the parameters.

**The tautological invariant.** If you write two quantities as `a/x` and `b/x`,
their ratio is `a/b` on every row — by construction, carrying zero information.
The rejected design presented exactly that as an "invariant that fell out" and
treated it as evidence the derivation was right. The real ratio in that case
spanned 4e6 to 1e17 and varied *monotonically* with range. Before believing an
invariant, ask whether you built it.

## Be honest about what is physics and what is not

The `rcomp` column here is a **modelling device the solver requires**, not an
output impedance. A real compliance regulator is a closed-loop
`~r_o/(1+T)` with T~1e5 — 0.1–1 mOhm, and range-*independent*, because the sense
resistor sits inside the voltage loop. A real SMU on its 1 nA range still holds
20 V into a dead short. Scaling `rcomp` with a current range is numerically
necessary and physically fictional at the same time, and the header must say so
in those words. Otherwise the next reader takes `rcomp` = 5e7 Ohm as a hardware
claim.

Same discipline for the ladder's span: no single real output stage covers ten
decades. A Keysight B1500A does it by swapping plug-in modules with physically
incompatible connectors. If your table interpolates across that boundary, say
so in Limitations rather than implying one instrument.

## Stimulus notes

- Walk **every** row at full scale; the table is only as good as its worst row.
- Sweep the derivative through the knee with steps finer than
  `` `VOLTAGE_ABSTOL`` on each row — a step rather than a ramp is the failure
  `pitfalls/smoothing.md` Rule 1 describes, and nothing coarser sees it.
- Below full scale within a row, corner error grows as `FS/|iset|`. Confirm the
  downrange warning fires.
- Force the index mid-run, including out of bounds.
- Probe the leaf's forced values at `t > 0` and confirm none fell back to a leaf
  default (trap 2).
- **Run AC on every row.** The array-based first implementation passed
  compilation, DC and transient, then died in AC.
