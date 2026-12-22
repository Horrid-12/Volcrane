#!/usr/bin/env python3
"""Print the highest reasoning variant for a model used by SlipCode.

Reads the models.dev catalogue JSON on stdin (the same source the web
client uses). Prints the variant name, "-" when the model exists but
exposes no reasoning-effort levels, or nothing when the model is unknown
or the catalogue cannot be parsed.
"""

from __future__ import annotations

import json
import sys

RANK = ("none", "minimal", "low", "medium", "high", "xhigh", "max")


def highest(model: str, text: str) -> str:
    provider_id, sep, model_id = model.partition("/")
    if not sep:
        return ""
    try:
        catalog = json.loads(text)
    except json.JSONDecodeError:
        return ""
    if not isinstance(catalog, dict):
        return ""
    provider = catalog.get(provider_id)
    if not isinstance(provider, dict):
        return ""
    models = provider.get("models")
    if not isinstance(models, dict):
        return ""
    entry = models.get(model_id)
    if not isinstance(entry, dict):
        return ""

    values: list[str] = []
    options = entry.get("reasoning_options")
    if isinstance(options, list):
        for option in options:
            if isinstance(option, dict) and option.get("type") == "effort":
                levels = option.get("values")
                if isinstance(levels, list):
                    values.extend(v for v in levels if isinstance(v, str))
    if not values:
        return "-"
    for name in reversed(RANK):
        if name in values:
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
