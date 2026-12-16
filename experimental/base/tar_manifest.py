"""tar_manifest.py <archive.tar> -> TSV on stdout: one line per member (name, type, mode, uid, gid, mtime, size,
link target, sha256 of the content). Two manifests diff to the exact entry that makes two archives differ, which is
how a reproducibility failure (within a run or across runs) is explained without keeping the archives."""
from __future__ import annotations

import hashlib
import sys
import tarfile


def main() -> int:
    with tarfile.open(sys.argv[1]) as tf:
        for m in tf:
            digest = ""
            if m.isreg():
                h = hashlib.sha256()
                f = tf.extractfile(m)
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
                digest = h.hexdigest()
            print("\t".join([m.name, m.type.decode(errors="replace"), oct(m.mode), str(m.uid), str(m.gid),
                             str(int(m.mtime)), str(m.size), m.linkname, digest]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
