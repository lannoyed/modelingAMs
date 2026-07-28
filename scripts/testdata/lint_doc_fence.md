# Fixture: --docs mode fence handling

Three blocks, each exercising one branch of `lint_doc()`. Expected findings:
`{untagged-fragment, realtime}`.

## 1. A well-formed skeleton — no findings

Carries the `timescale, declares a module. `modname` must NOT fire (the module
name cannot match a `.md` filename stem), and `timescale` must NOT fire either,
since the line is present.

```verilog
`timescale 1ns / 1ps
`include "disciplines.vams"

module fixture_good (p, n);
  inout p, n;
  electrical p, n;

  parameter real r = 1.0;

  analog begin
    I(p, n) <+ V(p, n) / r;
  end
endmodule
```

## 2. A tagged excerpt — skipped

No module, so nothing structural can be judged. The `fragment` tag says that is
deliberate and the block is skipped entirely.

```verilog fragment
localparam real gon = 1.0 / ron;   // derived once, at elaboration
```

## 3. An untagged excerpt — `untagged-fragment`

Identical shape to block 2, without the tag. This is the check that keeps the
tag from being forgotten silently.

```verilog
localparam real goff = 1.0 / roff;
```

## 4. A skeleton with a real defect — `realtime`

Uses `$realtime` inside an analog block, where `$abstime` is the analog clock.
The point of the fixture: a defect inside a fence is found and reported at its
true `.md` line number.

```verilog
`timescale 1ns / 1ps

module fixture_bad (p, n);
  inout p, n;
  electrical p, n;

  analog begin
    V(p, n) <+ $realtime;
  end
endmodule
```
