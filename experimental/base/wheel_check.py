"""wheel_check.py <pip-report.json>: every installed distribution's python_requires admits this interpreter, and
every wheel's tags include one this interpreter supports (pip's own packaging.tags). Exit 1 otherwise.
Prints a markdown table: name, version, artifact, tags, requires_python, sha256 (from the report)."""
from __future__ import annotations

import json
import platform
import sys
from urllib.parse import unquote, urlparse

from pip._vendor.packaging.specifiers import SpecifierSet
from pip._vendor.packaging.tags import sys_tags
from pip._vendor.packaging.utils import parse_wheel_filename


def main() -> int:
    report = json.load(open(sys.argv[1], encoding="utf-8"))
    supported = set(sys_tags())
    pyver = platform.python_version()
    bad = []
    print(f"interpreter {sys.version.split()[0]}; {len(supported)} supported tags; first: {next(iter(sys_tags()))}\n")
    print("| name | version | artifact | wheel tags | requires_python | sha256 |\n|---|---|---|---|---|---|")
    for item in report["install"]:
        md = item["metadata"]
        url = item["download_info"]["url"]
        fn = unquote(urlparse(url).path.rsplit("/", 1)[-1])
        rp = md.get("requires_python") or ""
        if rp and pyver not in SpecifierSet(rp):
            bad.append(f"{md['name']} requires_python {rp} excludes {pyver}")
        tags = ""
        if fn.endswith(".whl"):
            wt = parse_wheel_filename(fn)[3]
            tags = ",".join(sorted(str(t) for t in wt))
            if not wt & supported:
                bad.append(f"{fn}: no tag supported here")
        else:
            tags = "(sdist, built locally)"
        sha = item["download_info"].get("archive_info", {}).get("hashes", {}).get("sha256", "")
        print(f"| {md['name']} | {md['version']} | {fn} | {tags} | {rp} | {sha[:16]} |")
    for b in bad:
        print(f"FAIL: {b}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
