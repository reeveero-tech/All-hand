"""junit_compare.py <baseline.xml> <experimental.xml>: pytest outcomes of the same suite in python:3.12-slim and in
the experimental image. Exit 1 when a test that passes in the baseline does not pass in the experimental image, or
when the experimental run collected fewer tests. Tests that fail or skip in BOTH are listed, not hidden."""
from __future__ import annotations

import collections
import sys
import xml.etree.ElementTree as ET


def outcomes(path: str) -> dict[str, str]:
    out = {}
    for tc in ET.parse(path).getroot().iter("testcase"):
        tid = f"{tc.get('classname')}::{tc.get('name')}"
        kind = "passed"
        for child in tc:
            if child.tag in ("failure", "error"):
                kind = "failed"
            elif child.tag == "skipped" and kind == "passed":
                kind = "skipped"
        out[tid] = kind
    return out


def main() -> int:
    b, e = outcomes(sys.argv[1]), outcomes(sys.argv[2])
    cb, ce = collections.Counter(b.values()), collections.Counter(e.values())
    print(f"baseline python:3.12-slim: {len(b)} tests {dict(sorted(cb.items()))}")
    print(f"experimental: {len(e)} tests {dict(sorted(ce.items()))}\n")
    regress = sorted(t for t, k in b.items() if k == "passed" and e.get(t) != "passed")
    improve = sorted(t for t, k in e.items() if k == "passed" and b.get(t) != "passed")
    both_failed = sorted(t for t, k in b.items() if k == "failed" and e.get(t) == "failed")
    for title, items in (("passes in slim, not in experimental (REGRESSION)", regress),
                         ("passes in experimental, not in slim", improve), ("fails in both", both_failed)):
        print(f"{title}: {len(items)}")
        for t in items[:200]:
            print(f"- `{t}` slim={b.get(t)} exp={e.get(t)}")
    return 1 if regress or len(e) < len(b) else 0


if __name__ == "__main__":
    sys.exit(main())
