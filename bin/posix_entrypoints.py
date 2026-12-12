"""Relocate the console scripts installed by the locked wheels in a fresh POSIX stage."""
import base64
import csv
import hashlib
import io
from pathlib import Path
import sys


# Never infer write targets from RECORD. In particular, leave the standalone
# CPython distribution (including pip) and the z3 executable untouched.
SCRIPTS = {
    "cffi": ("cffi-gen-src",),
    "charset_normalizer": ("normalizer",),
    "cvss": ("cvss_calculator",),
    "deploom_mcp": ("deploom-install-skill", "deploom-mcp", "deploom-workspace"),
    "httpx2": ("httpx2",),
    "idna": ("idna",),
    "jsonschema": ("jsonschema",),
    "mcp": ("mcp",),
    "uvicorn": ("uvicorn",),
}
# A shell exec and a Python triple-quoted string, as in pip's long-path wrappers.
HEADER = b"#!/bin/sh\n'''exec' \"${0%/*}/python3.13\" -I -B \"$0\" \"$@\"\n' '''\n"
WORKSPACE = b'#!/bin/sh\nexec "$(dirname "$0")/python3.13" -I -B -m deploom_mcp.workspace_edits "$@"\n'


def plain_file(path):
    info = path.lstat()
    if path.resolve(strict=True) != path or not path.is_file() or info.st_nlink != 1:
        raise ValueError("Linked or non-regular console script or RECORD")
    return path.read_bytes()


def identity(data):
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
    return ["sha256=" + digest, str(len(data))]


def relocate(python):
    root = python.parent.parent.resolve(strict=True)
    site = root / "lib/python3.13/site-packages"
    exe = str(python).encode("utf-8")
    quoted = b'"' + exe + b'"' if b" " in exe else exe
    prefixes = (b"#!" + exe + b"\n", b"#!/bin/sh\n'''exec' " + quoted + b" \"$0\" \"$@\"\n' '''\n")
    updates = {}
    for owner, names in SCRIPTS.items():
        info, = site.glob(owner + "-*.dist-info")
        record = info / "RECORD"
        rows = list(csv.reader(io.StringIO(plain_file(record).decode("utf-8"), newline=""), strict=True))
        for name in names:
            script = root / "bin" / name
            raw = plain_file(script)
            row, = (r for r in rows if r and r[0] == "../../../bin/" + name)
            if row[1:] != identity(raw) or not script.stat().st_mode & 0o111:
                raise ValueError("Invalid console script or RECORD for " + name)
            prefix, = (p for p in prefixes if raw.startswith(p))
            body = raw[len(prefix):]
            if not body.startswith(b"import sys\n") or exe in body:
                raise ValueError("Unexpected pip console script for " + name)
            updates[script] = WORKSPACE if name == "deploom-workspace" else HEADER + body
            row[1:] = identity(updates[script])
        output = io.StringIO(newline="")
        csv.writer(output).writerows(rows)
        updates[record] = output.getvalue().encode("utf-8")
    # Validate every input before touching the private, disposable staging tree.
    for path, data in updates.items():
        path.write_bytes(data)


if __name__ == "__main__":
    relocate(Path(sys.executable))
