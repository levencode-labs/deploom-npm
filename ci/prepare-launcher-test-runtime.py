"""Prepare only the checksum-locked embedded Python for native ownership tests."""
import argparse
import tempfile
from pathlib import Path

from assemble import LOCK, python_runtime
from fetch_inputs import fetch

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
args = parser.parse_args()
if args.output.exists():
    parser.error("The isolated test runtime directory must be new")
args.output.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(dir=args.output.parent) as work:
    source = Path(work) / "python-embed.zip"
    fetch(LOCK["python"]["url"], source, LOCK["python"]["sha256"])
    python_runtime(source, args.output, Path(work) / "notices")
print("Prepared exact embedded Python", LOCK["python"]["version"], LOCK["python"]["sha256"])
