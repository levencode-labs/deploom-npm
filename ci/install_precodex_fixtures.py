"""Install the exact selected fixture arms without lifecycle scripts."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "fixtures/precodex-major-contracts"
manifest = json.loads((ROOT / "cases.json").read_bytes())
if len(sys.argv) != 2 or sys.argv[1] not in manifest["cases"]:
    raise SystemExit("Expected one retained case name")
for tool, expected in (("node", "v" + manifest["node"]), ("npm", manifest["npm"])):
    observed = subprocess.check_output([tool, "--version"], text=True, timeout=15).strip()
    if observed != expected:
        raise SystemExit(f"Expected {tool} {expected}, observed {observed}")
for arm in ["tools", *manifest["cases"][sys.argv[1]]["arms"]]:
    arguments = ["npm", "ci", "--prefix", str(ROOT / arm), "--ignore-scripts", "--no-audit", "--no-fund",
                 "--engine-strict", "--strict-peer-deps"]
    # Keep one installation policy in baseline, held target and repaired arms.
    # DOM is a dependency in v15 and an explicit dependency in the repaired v16.
    if arm.startswith("testing-library-"):
        arguments.append("--omit=peer")
    subprocess.run(arguments, check=True, timeout=300)
