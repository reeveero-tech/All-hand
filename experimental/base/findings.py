"""findings.py <label> <grype.json> -> one markdown block: counts by severity, and every fixable Critical/High.

A measurement, not the gate (the gate is app/vuln_gate.py in ci.yml). Fails only on unreadable input.
"""
from __future__ import annotations

import collections
import json
import sys


def main() -> int:
    label, path = sys.argv[1:3]
    doc = json.load(open(path, encoding="utf-8"))
    matches = doc["matches"]
    sev = collections.Counter(m["vulnerability"]["severity"] for m in matches)
    fixable = [m for m in matches if m["vulnerability"]["severity"] in ("Critical", "High")
               and m["vulnerability"].get("fix", {}).get("state") == "fixed"]
    unfixed = [m for m in matches if m["vulnerability"]["severity"] in ("Critical", "High") and m not in fixable]
    db = doc.get("descriptor", {}).get("db", {})
    print(f"\n### {label}\n")
    print(f"grype {doc.get('descriptor', {}).get('version')}, db built {db.get('status', db).get('built', db.get('built'))}; "
          f"{len(matches)} matches; by severity: {dict(sorted(sev.items()))}")
    print(f"fixable Critical/High: **{len(fixable)}**; Critical/High without a fix: {len(unfixed)}")
    for m in sorted(fixable, key=lambda m: (m["artifact"]["name"], m["vulnerability"]["id"])):
        v, a = m["vulnerability"], m["artifact"]
        print(f"- FIXABLE {v['severity']} {v['id']} {a['name']} {a['version']} ({a['type']}) fix "
              f"{','.join(v.get('fix', {}).get('versions', []))}")
    by_pkg = collections.Counter((m["artifact"]["name"], m["artifact"]["version"], m["vulnerability"]["severity"],
                                  m["vulnerability"].get("fix", {}).get("state")) for m in unfixed)
    for (name, ver, s, state), n in sorted(by_pkg.items()):
        print(f"- no fix: {name} {ver}: {n} {s} (fix state {state})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
