"""Capability probe of a Python interpreter, printed as JSON (docs/security/BASE_FROM_SNAPSHOT.md).

Run with the SAME script under python:3.12-slim and under the experimental image; compare.py diffs the two. Only the
standard library is used. Nothing is imported from the repository.
"""
from __future__ import annotations

import importlib
import json
import locale
import os
import platform
import subprocess
import sys
import sysconfig

MODULES = ["ssl", "_hashlib", "hashlib", "sqlite3", "zlib", "bz2", "lzma", "readline", "ctypes", "uuid", "_uuid",
           "decimal", "_decimal", "dbm", "dbm.gnu", "dbm.ndbm", "curses", "curses.panel", "tkinter", "_tkinter",
           "zoneinfo", "ensurepip", "venv", "pyexpat", "xml.etree.ElementTree", "_ctypes", "_curses", "_lzma",
           "_bz2", "_sqlite3", "_ssl", "_socket", "_multiprocessing", "_posixshmem", "crypt", "nis", "spwd",
           "audioop", "ossaudiodev", "_crypt", "unicodedata", "_zoneinfo", "mmap", "resource", "termios", "syslog"]
CONFIG_VARS = ["CONFIG_ARGS", "CC", "CFLAGS", "LDFLAGS", "Py_ENABLE_SHARED", "SOABI", "EXT_SUFFIX", "MULTIARCH",
               "HOST_GNU_TYPE", "LIBDIR", "WITH_DOC_STRINGS", "Py_DEBUG", "PY_ENABLE_SHARED", "WITH_PYMALLOC",
               "HAVE_LIBREADLINE", "WITH_READLINE", "LIBMPDEC_INTERNAL" if sys.version_info >= (3, 13) else "LIBMPDEC_A",
               "MODULE__DECIMAL_STATE", "MODULE__CTYPES_STATE", "MODULE__SQLITE3_STATE", "MODULE__SSL_STATE",
               "MODULE__TKINTER_STATE", "MODULE_READLINE_STATE", "MODULE__UUID_STATE", "MODULE_NIS_STATE",
               "MODULE__DBM_STATE", "MODULE__GDBM_STATE", "MODULE__CURSES_STATE", "MODULE_PYEXPAT_STATE"]


def _mod(name: str) -> dict:
    try:
        m = importlib.import_module(name)
    except Exception as e:  # report, never hide: the comparison shows which side lacks what
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    return {"ok": True, "file": getattr(m, "__file__", None)}


def main() -> None:
    out: dict = {"executable": sys.executable, "version": sys.version, "version_info": list(sys.version_info[:3]),
                 "implementation": sys.implementation.name, "platform": platform.platform(),
                 "libc": list(platform.libc_ver()), "abiflags": getattr(sys, "abiflags", ""),
                 "maxunicode": sys.maxunicode, "float_repr_style": sys.float_repr_style,
                 "byteorder": sys.byteorder, "filesystem_encoding": sys.getfilesystemencoding(),
                 "preferred_encoding": locale.getpreferredencoding(False), "LANG": os.environ.get("LANG"),
                 "locale_ctype": locale.setlocale(locale.LC_CTYPE, ""), "sys_flags_utf8": sys.flags.utf8_mode,
                 "sysconfig_platform": sysconfig.get_platform(), "sysconfig_paths": sysconfig.get_paths(),
                 "config_vars": {k: sysconfig.get_config_var(k) for k in CONFIG_VARS},
                 "modules": {m: _mod(m) for m in MODULES}}
    import ssl
    out["ssl"] = {"OPENSSL_VERSION": ssl.OPENSSL_VERSION, "HAS_TLSv1_3": ssl.HAS_TLSv1_3,
                  "default_verify_paths": ssl.get_default_verify_paths()._asdict(),
                  "default_context_cert_store": ssl.create_default_context().cert_store_stats()}
    import hashlib
    out["hashlib_algorithms"] = sorted(hashlib.algorithms_available)
    import sqlite3
    con = sqlite3.connect(":memory:")
    out["sqlite3"] = {"sqlite_version": sqlite3.sqlite_version,
                      "json1": con.execute("select json('{\"a\":1}')").fetchone()[0],
                      "fts5": bool(con.execute("select sqlite_compileoption_used('ENABLE_FTS5')").fetchone()[0]),
                      "load_extension": hasattr(con, "enable_load_extension")}
    import zlib, bz2, lzma, decimal, ctypes, ctypes.util, uuid
    out["zlib"] = {"ZLIB_VERSION": zlib.ZLIB_VERSION, "ZLIB_RUNTIME_VERSION": zlib.ZLIB_RUNTIME_VERSION}
    out["bz2_roundtrip"] = bz2.decompress(bz2.compress(b"x" * 100)) == b"x" * 100
    out["lzma"] = {"roundtrip": lzma.decompress(lzma.compress(b"y" * 100)) == b"y" * 100,
                   "check_sha256": lzma.is_check_supported(lzma.CHECK_SHA256)}
    out["decimal"] = {"__libmpdec_version__": getattr(decimal, "__libmpdec_version__", None),
                      "c_impl": decimal.__name__ == "decimal" and hasattr(decimal, "__libmpdec_version__"),
                      "MAX_PREC": decimal.MAX_PREC}
    out["ctypes"] = {"libc": ctypes.util.find_library("c"), "strlen": ctypes.CDLL(None).strlen(b"abcd")}
    out["uuid"] = {"safe_uuid1": str(uuid.uuid1().is_safe), "_uuid_c": _mod("_uuid")["ok"]}
    try:
        import readline
        out["readline"] = {"_READLINE_LIBRARY_VERSION": getattr(readline, "_READLINE_LIBRARY_VERSION", None),
                           "backend": getattr(readline, "backend", "readline")}
    except Exception as e:
        out["readline"] = {"error": str(e)}
    import zoneinfo
    out["tzdata"] = {"TZPATH": list(zoneinfo.TZPATH), "zones": len(zoneinfo.available_timezones()),
                     "riyadh_offset": str(__import__("datetime").datetime(2026, 12, 16, tzinfo=zoneinfo.ZoneInfo(
                         "Asia/Riyadh")).utcoffset()),
                     "tzdata_pkg": _first_line(["dpkg-query", "-W", "-f=${Version}", "tzdata"])}
    out["locale_a"] = _first_line(["locale", "-a"], all_lines=True)
    out["pip"] = _first_line([sys.executable, "-m", "pip", "--version"])
    print(json.dumps(out, indent=1, sort_keys=True, default=str))


def _first_line(cmd: list[str], all_lines: bool = False):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except Exception as e:
        return f"error: {e}"
    text = r.stdout.strip()
    return text.splitlines() if all_lines else (text.splitlines()[0] if text else f"rc={r.returncode} {r.stderr.strip()[:200]}")


if __name__ == "__main__":
    main()
