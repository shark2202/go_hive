#!/usr/bin/env python3
"""Generate go_hive/contracts/env-parse-vectors.json from CPython's parsers.

`internal/pyenv` mirrors Python's `int()`, `float()` and `str.isdigit()` so a
Go reader resolves the same value as the reference implementation. That
mirroring used to be pinned by transcribed Go tables; this generator records
what the *reference interpreter itself* returns for the same raw strings, and
`internal/pyenv` asserts its helpers against every row. A row therefore cannot
drift from CPython without failing the Go test, and the fixture cannot drift
from the generator without failing `--check`.

Rows cover the grammar dimensions the helpers replicate:

  * surrounding whitespace (Unicode space minus U+001C..U+001F, which CPython
    excludes from int()/float()),
  * a leading sign, a decimal point and exponents,
  * single underscores between digits,
  * every Unicode decimal digit (Nd), including mixed ASCII/Nd spellings,
  * spellings CPython rejects: hexadecimal floats, zero-width space, and the
    non-decimal "digit" characters (superscripts, circled digits) that make
    str.isdigit() true while int() raises ValueError.

The `python` field on each row records the reference path (`ok`, `unset`,
`isdigit_false` or `ValueError`); the Go test only needs `result`/`ok`.

Usage:
  python3 go_hive/scripts/gen_env_parse_vectors.py [--root DIR] [--check]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

SCHEMA_VERSION = 1
OUTPUT = Path("go_hive/contracts/env-parse-vectors.json")
INT_FALLBACK = 20
FLOAT_FALLBACK = 1.5

INT_INPUTS = [
    None,
    "",
    "   ",
    "7",
    " 7 ",
    "+7",
    "-7",
    "1_0",
    "_10",
    "10_",
    "1__0",
    "7.0",
    "abc",
    "0x10",
    "\u0663",
    "  \u0663  ",
    "\u0663\u0664",
    "+\u0663",
    "\u0663_\u0664",
    "1\u0663",
    "\u00a07",
    "\u200b7",
    "\u00b2",
    "\u2460",
]

FLOAT_INPUTS = [
    None,
    "",
    "   ",
    "2.5",
    " 2.5 ",
    "+2.5",
    "-2.5",
    "2.5e0",
    "1_0",
    "1_0.5",
    "1e1_0",
    "1_.5",
    "1._5",
    "0x1p-2",
    "0x10",
    "nan",
    "+nan",
    "-nan",
    "inf",
    "+inf",
    "infinity",
    "\u0661\u0662.5",
    "\u0663",
    "  \u0663  ",
    "1\u0663",
    "1e\u0661",
    "\u0661_\u0662",
    "\u00a02.5",
    "\u200b2.5",
    "1e",
    ".",
    "+",
    "1__0",
]

DIGITS_INPUTS = [
    None,
    "",
    " ",
    "0",
    "007",
    "7",
    " 7 ",
    "+7",
    "-7",
    "1_0",
    "7.0",
    "abc",
    "\u0663",
    "\u0663\u0664",
    "1\u0663",
    "\u0663_\u0664",
    "\u00a07",
    "\u200b7",
    "\u00b2",
    "\u2460",
]


def float_token(value: float) -> str:
    """Round-trippable token; NaN/Inf stay textual because JSON has no form."""
    if math.isnan(value):
        return "nan"
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    return repr(value)


def int_row(raw: str | None) -> dict:
    if raw is None:
        return {"input": None, "result": INT_FALLBACK, "python": "unset"}
    try:
        return {"input": raw, "result": int(raw), "python": "ok"}
    except ValueError:
        return {"input": raw, "result": INT_FALLBACK, "python": "ValueError"}


def float_row(raw: str | None) -> dict:
    if raw is None:
        return {"input": None, "result": float_token(FLOAT_FALLBACK), "python": "unset"}
    try:
        return {"input": raw, "result": float_token(float(raw)), "python": "ok"}
    except ValueError:
        return {"input": raw, "result": float_token(FLOAT_FALLBACK), "python": "ValueError"}


def digits_row(raw: str | None) -> dict:
    # Upstream's gate: `raw and raw.isdigit()` then int(raw). A digit string
    # outside Nd (superscripts, circled digits) makes int() raise; Go reports
    # the value as absent, which the row marks with python=ValueError.
    if raw is None or raw == "":
        return {"input": raw, "ok": False, "value": 0, "python": "unset" if raw is None else "empty"}
    if not raw.isdigit():
        return {"input": raw, "ok": False, "value": 0, "python": "isdigit_false"}
    try:
        return {"input": raw, "ok": True, "value": int(raw), "python": "ok"}
    except ValueError:
        return {"input": raw, "ok": False, "value": 0, "python": "ValueError"}


def build() -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "generator": str(OUTPUT.parent.parent / "scripts" / "gen_env_parse_vectors.py"),
        "reference": (
            "CPython int(), float() and str.isdigit(); the same inputs are "
            "asserted by go_hive/go-hive/internal/pyenv"
        ),
        "int": {
            "name": "HIVE_PARSE_VECTOR_INT",
            "fallback": INT_FALLBACK,
            "cases": [int_row(raw) for raw in INT_INPUTS],
        },
        "float": {
            "name": "HIVE_PARSE_VECTOR_FLOAT",
            "fallback": FLOAT_FALLBACK,
            "cases": [float_row(raw) for raw in FLOAT_INPUTS],
        },
        "digits": {
            "name": "HIVE_PARSE_VECTOR_DIGITS",
            "cases": [digits_row(raw) for raw in DIGITS_INPUTS],
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument("--check", action="store_true", help="fail when the fixture is stale")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    output = root / OUTPUT
    payload = json.dumps(build(), indent=2, sort_keys=False, ensure_ascii=False) + "\n"

    if args.check:
        existing = output.read_text(encoding="utf-8") if output.exists() else ""
        if existing != payload:
            print(f"STALE: {output} differs from a fresh generation", file=sys.stderr)
            return 1
        print(f"OK: {output} is up to date")
        return 0

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(payload, encoding="utf-8")
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
