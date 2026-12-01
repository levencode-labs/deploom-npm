"""Install the exact selected fixture arms without lifecycle scripts."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "fixtures/precodex-major-contracts"
ARMS = {
    "angular": ("angular-before", "angular-after"),
    "babel": ("babel-before", "babel-after"),
    "i18next": ("i18next-before", "i18next-after"),
    "jest-dom": ("jest-dom-before", "jest-dom-after"),
    "testing-library": ("testing-library-before", "testing-library-held", "testing-library-after"),
    "typescript": ("typescript-before", "typescript-after"),
    "vite-react": ("vite-react-before", "vite-react-after"),
    "vue": ("vue-before", "vue-after"),
    "webpack": ("webpack-before", "webpack-after"),
}


def install_arguments(case, manifest, root=ROOT):
    if case not in ARMS or set(manifest.get("cases", {})) != set(ARMS):
        raise ValueError("Expected the complete retained case allowlist")
    if (manifest.get("node"), manifest.get("npm")) != ("24.18.0", "11.16.0"):
        raise ValueError("Unexpected fixture toolchain")
    if manifest["cases"][case].get("arms") != list(ARMS[case]):
        raise ValueError("Case arms differ from the literal allowlist")
    if root.is_symlink():
        raise ValueError("Fixture root must not be a symlink")
    root = root.resolve(strict=True)
    commands = []
    for arm in ("tools", *ARMS[case]):
        directory = root / arm
        if directory.is_symlink() or directory.resolve(strict=True).parent != root:
            raise ValueError("Fixture arm escapes its owning directory")
        for name in ("package.json", "package-lock.json"):
            if not (directory / name).is_file() or (directory / name).is_symlink():
                raise ValueError("Expected regular retained package inputs")
        arguments = ["npm", "ci", "--prefix", str(directory), "--ignore-scripts", "--no-audit", "--no-fund",
                     "--engine-strict", "--strict-peer-deps"]
        # Keep one policy across baseline, held target and repaired arms.
        if arm.startswith("testing-library-"):
            arguments.append("--omit=peer")
        commands.append(arguments)
    return commands


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        raise SystemExit("Expected one retained case name")
    manifest = json.loads((ROOT / "cases.json").read_bytes())
    commands = install_arguments(argv[0], manifest)
    for tool, expected in (("node", "v24.18.0"), ("npm", "11.16.0")):
        observed = subprocess.check_output([tool, "--version"], text=True, timeout=15).strip()
        if observed != expected:
            raise SystemExit(f"Expected {tool} {expected}, observed {observed}")
    for arguments in commands:
        subprocess.run(arguments, shell=False, check=True, timeout=300)


if __name__ == "__main__":
    main()
