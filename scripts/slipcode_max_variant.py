#!/usr/bin/env python3
"""Print the highest reasoning variant for a model used by SlipCode.

Reads the output of `opencode models --verbose` on stdin. Prints the variant
name, "-" when the model exists but exposes no variants, or nothing when the
model is unknown or its block cannot be parsed.
"""

from __future__ import annotations

import json
import re
import sys

RANK = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def highest(model: str, text: str) -> str:
    lines = ANSI.sub("", text).splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.strip() == model:
            start = index + 1
            break
    if start is None:
        return ""

    block = []
    for line in lines[start:]:
        block.append(line)
        if line == "}":
            break

    try:
        data = json.loads("\n".join(block))
    except json.JSONDecodeError:
        return ""

    variants = data.get("variants") or {}
    if not variants:
        return "-"
    for name in reversed(RANK):
        if name in variants:
            return name
    return "-"


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: slipcode_max_variant.py MODEL", file=sys.stderr)
        return 2
    print(highest(sys.argv[1], sys.stdin.read()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
