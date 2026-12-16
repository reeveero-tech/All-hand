"""compare.py <baseline.json> <experimental.json> -> markdown capability comparison on stdout.

Exit 1 when the experimental interpreter lacks a module the baseline imports, or the Python version differs. Other
differences (library versions, build flags) are reported, not judged: they are the point of the experiment.
"""
from __future__ import annotations

import json
import sys


def flat(d, prefix=""):
    for k, v in sorted(d.items()):
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            yield from flat(v, key + ".")
        else:
            yield key, v


def main() -> int:
    base, exp = (json.load(open(p, encoding="utf-8")) for p in sys.argv[1:3])
    fail = []
    if base["version_info"] != exp["version_info"]:
        fail.append(f"version {base['version_info']} != {exp['version_info']}")
    lost = [m for m, r in base["modules"].items() if r["ok"] and not exp["modules"].get(m, {}).get("ok")]
    gained = [m for m, r in exp["modules"].items() if r["ok"] and not base["modules"].get(m, {}).get("ok")]
    if lost:
        fail.append(f"modules importable in the baseline but not in the experimental image: {lost}")
    print("| key | python:3.12-slim | experimental |\n|---|---|---|")
    b, e = dict(flat(base)), dict(flat(exp))
    for k in sorted(set(b) | set(e)):
        if k.startswith("modules.") and k.endswith(".file"):
            continue
        if b.get(k) != e.get(k):
            cell = lambda v: str(v).replace("|", "\\|").replace("\n", " ")[:300]
            print(f"| `{k}` | {cell(b.get(k))} | {cell(e.get(k))} |")
    print(f"\nmodules lost: {lost or 'none'}; modules gained: {gained or 'none'}")
    for f in fail:
        print(f"FAIL: {f}")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
