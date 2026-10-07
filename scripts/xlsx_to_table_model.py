#!/usr/bin/env python3
"""Flatten 2-D grids from an Excel workbook into `$table_model` data files.

    python3 scripts/xlsx_to_table_model.py tables.xlsx
    python3 scripts/xlsx_to_table_model.py tables.xlsx --sheets F1 F2 F3 -o data/
    python3 scripts/xlsx_to_table_model.py tables.xlsx --allow-nonpositive

Why this exists: `$table_model` has no grid format. LRM-2023 §9.21.1 lays the
data out as one row per sample — independent variables first, ordered from the
outermost (slowest changing) to the innermost, then the dependent value — with
the outer ordinate repeated on every row of its isoline. People keep their
tables as matrices, so the flattening is done here, by machine, instead of by
hand where a transposed row or a mistyped ordinate goes unnoticed.

Expected sheet layout (one grid per sheet, starting at A1):

           A       B      C      D      E
    1   (label)    1      2      3      4       <- column axis (A, inner)
    2     10     R11    R12    R13    R14
    3     20     R21    R22    R23    R24
    4     30     ...
    5     40     ...
          ^ row axis (B, outer)

Output, one file per sheet (`<sheet>.tbl`), with nx*ny rows and 3 columns:

    # row_axis  col_axis  value
    10  1  R11
    10  2  R12
    ...

In the model, pass the inputs in the same order as the columns:

    r = $table_model(V(b_in), V(a_in), "F1.tbl", "1CC,1CC");

Numbers are written with 17 significant digits (round-trip exact for IEEE
doubles). That is deliberate: the LRM warns that an isoline ordinate is matched
by its exact value, so "20" and "20.0000001" become two isolines.

Requires pandas + openpyxl (not stdlib — this is a data-prep tool, not one of
the `check_all.sh` gates).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

# 17 significant digits round-trips any IEEE-754 double exactly.
NUMBER_FORMAT = "%.17g"


class GridError(ValueError):
    """A sheet does not hold a well-formed, flattenable grid."""


@dataclass(frozen=True)
class Grid:
    """A validated 2-D lookup table.

    Attributes:
        name: Source sheet name, used for the output file name and messages.
        row_axis: Outer (slow) axis values, one per grid row, shape (ny,).
        col_axis: Inner (fast) axis values, one per grid column, shape (nx,).
        values: Dependent values, ``values[i, j]`` at
            ``(row_axis[i], col_axis[j])``, shape (ny, nx).
    """

    name: str
    row_axis: np.ndarray
    col_axis: np.ndarray
    values: np.ndarray

    def flatten(self) -> np.ndarray:
        """Return the (ny*nx, 3) isoline listing `$table_model` reads.

        ``indexing="ij"`` keeps the row axis outer, so ``ravel()`` (C order)
        walks one complete isoline of the column axis before advancing the row
        axis — exactly the LRM-2023 §9.21.1 ordering, with no Python loop.
        """
        rr, cc = np.meshgrid(self.row_axis, self.col_axis, indexing="ij")
        return np.column_stack([rr.ravel(), cc.ravel(), self.values.ravel()])


def _numeric(block: pd.DataFrame | pd.Series, what: str, sheet: str) -> np.ndarray:
    """Coerce cells to float, naming the first offending cell on failure.

    Silent coercion (``errors="coerce"``) would turn a stray text cell into NaN
    and ship a hole in the table; this fails loudly instead.
    """
    try:
        return block.to_numpy(dtype=float)
    except (TypeError, ValueError) as exc:
        raise GridError(f"sheet '{sheet}': {what} contains a non-numeric cell ({exc})") from exc


def _check_axis(axis: np.ndarray, what: str, sheet: str) -> None:
    """Reject axes `$table_model` would misread.

    Duplicates are an error per LRM-2023 §9.21 (same independent values,
    different dependent values). Unsorted axes are legal — the tool sorts —
    but in a hand-kept spreadsheet they almost always mean a typo, so they
    are refused rather than silently reordered.
    """
    if axis.size < 2:
        raise GridError(f"sheet '{sheet}': {what} needs at least 2 points, got {axis.size}")
    if not np.all(np.isfinite(axis)):
        raise GridError(f"sheet '{sheet}': {what} has an empty or non-finite cell")
    if np.unique(axis).size != axis.size:
        raise GridError(f"sheet '{sheet}': {what} has duplicate values {axis.tolist()}")
    if not np.all(np.diff(axis) > 0):
        raise GridError(f"sheet '{sheet}': {what} is not strictly increasing {axis.tolist()}")


def parse_grid(raw: pd.DataFrame, sheet: str, require_positive: bool) -> Grid:
    """Validate a raw sheet (read with ``header=None``) and build a Grid.

    Args:
        raw: Sheet contents with no header inference; cell A1 is ``raw.iat[0, 0]``.
        sheet: Sheet name, for error messages.
        require_positive: Refuse values <= 0. On by default because these
            tables feed resistors, and an R <= 0 cell makes ``V/R`` divide by
            zero or turn the resistor into a source.

    Returns:
        The validated grid.

    Raises:
        GridError: If the layout, axes or values are malformed.
    """
    # Trailing blank rows/columns are common in Excel (formatting left behind).
    raw = raw.dropna(how="all").dropna(axis=1, how="all")
    if raw.shape[0] < 3 or raw.shape[1] < 3:
        raise GridError(
            f"sheet '{sheet}': need a header row, a header column and at least "
            f"2x2 values; got {raw.shape[0]}x{raw.shape[1]} cells"
        )

    col_axis = _numeric(raw.iloc[0, 1:], "column axis (row 1)", sheet)
    row_axis = _numeric(raw.iloc[1:, 0], "row axis (column A)", sheet)
    values = _numeric(raw.iloc[1:, 1:], "value block", sheet)

    _check_axis(col_axis, "column axis (row 1)", sheet)
    _check_axis(row_axis, "row axis (column A)", sheet)

    holes = np.argwhere(~np.isfinite(values))
    if holes.size:
        i, j = holes[0]
        raise GridError(
            f"sheet '{sheet}': empty or non-finite value at "
            f"row={row_axis[i]:g}, col={col_axis[j]:g} ({len(holes)} such cell(s))"
        )
    if require_positive and np.any(values <= 0):
        i, j = np.argwhere(values <= 0)[0]
        raise GridError(
            f"sheet '{sheet}': value {values[i, j]:g} <= 0 at row={row_axis[i]:g}, "
            f"col={col_axis[j]:g} (pass --allow-nonpositive if intended)"
        )

    return Grid(name=sheet, row_axis=row_axis, col_axis=col_axis, values=values)


def write_table(grid: Grid, out_dir: Path) -> Path:
    """Write ``<sheet>.tbl`` in `$table_model` format and return its path."""
    path = out_dir / f"{grid.name}.tbl"
    header = (
        f"$table_model data from sheet '{grid.name}' "
        f"({grid.row_axis.size} x {grid.col_axis.size} = {grid.values.size} samples)\n"
        "row_axis(outer)  col_axis(inner)  value"
    )
    np.savetxt(path, grid.flatten(), fmt=NUMBER_FORMAT, delimiter="  ", header=header)
    return path


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Converts every requested sheet or none at all."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("workbook", type=Path, help="input .xlsx file")
    ap.add_argument("--sheets", nargs="+", default=["F1", "F2", "F3"],
                    help="sheet names to convert (default: F1 F2 F3)")
    ap.add_argument("-o", "--out-dir", type=Path, default=Path("."),
                    help="output directory (default: current directory)")
    ap.add_argument("--allow-nonpositive", action="store_true",
                    help="accept values <= 0 (off by default: tables feed resistors)")
    args = ap.parse_args(argv)

    try:
        book = pd.read_excel(args.workbook, sheet_name=None, header=None)
    except (OSError, ValueError) as exc:
        print(f"error: cannot read {args.workbook}: {exc}", file=sys.stderr)
        return 1

    missing = [s for s in args.sheets if s not in book]
    if missing:
        print(f"error: sheet(s) {missing} not found; workbook has {list(book)}", file=sys.stderr)
        return 1

    # Validate every sheet before writing any file, so a bad F3 never leaves a
    # fresh F1.tbl next to a stale F3.tbl from an earlier run.
    try:
        grids = [parse_grid(book[s], s, not args.allow_nonpositive) for s in args.sheets]
    except GridError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for grid in grids:
        path = write_table(grid, args.out_dir)
        print(f"{grid.name}: {grid.row_axis.size}x{grid.col_axis.size} -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
