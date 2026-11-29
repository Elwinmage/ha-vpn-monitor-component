#!/usr/bin/env python3
"""Check that every translation holds exactly the keys of strings.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPONENT = ROOT / "custom_components" / "vpn_monitor"


def flatten(payload: object, prefix: str = "") -> set[str]:
    """Return every leaf path of a nested mapping."""
    if not isinstance(payload, dict):
        return {prefix}
    keys: set[str] = set()
    for key, value in payload.items():
        keys |= flatten(value, f"{prefix}.{key}" if prefix else key)
    return keys


def main() -> int:
    reference = flatten(json.loads((COMPONENT / "strings.json").read_text()))
    failed = False
    for path in sorted((COMPONENT / "translations").glob("*.json")):
        keys = flatten(json.loads(path.read_text()))
        for label, diff in (("missing", reference - keys), ("unknown", keys - reference)):
            if diff:
                print(f"{path.name}: {label} {sorted(diff)}")
                failed = True
    if not failed:
        print(f"translations consistent with strings.json ({len(reference)} keys)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
