"""Compare the pinned MCP test bytes in a full clone without importing either checkout."""
from argparse import ArgumentParser
import ast
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "ci"))
from retained_mcp_tests import LIFETIME_TESTS, POLICY_SHA256, STAGE_A_TESTS


def read(root, commit, name, digest):
    raw = subprocess.check_output(["git", "-C", str(root), "show", commit + ":tests/" + name])
    if sha256(raw).hexdigest() != digest:
        raise ValueError("retained test digest mismatch")
    return raw


def review(root):
    procedures = []
    for commit, digest in (STAGE_A_TESTS, LIFETIME_TESTS):
        read(root, commit, "test_shared_records_private_policy.py", POLICY_SHA256)
        data = read(root, commit, "test_shared_knowledge_batch.py", digest)
        cls = next(node for node in ast.parse(data).body
                   if isinstance(node, ast.ClassDef) and node.name == "SignedBatchKnowledgeTests")
        lines = data.splitlines(keepends=True)
        procedures.append({m.name: b"".join(lines[m.lineno - 1:m.end_lineno])
                           for m in cls.body if isinstance(m, ast.FunctionDef)})
    before, after = procedures
    methods = sorted(name for name in before if name.startswith("test_private_"))
    if len(methods) != 5 or any(before[name] != after[name] for name in methods):
        raise ValueError("R02 batch or plan test changed")
    insertion = (b'            if url in (signed.BASE + "freshness.json", signed.BASE + "freshness.sig"):\n'
                 b'                raise FileNotFoundError(url)\n')
    if after["_publish"].count(insertion) != 1 or after["_publish"].replace(insertion, b"") != before["_publish"]:
        raise ValueError("unexpected fixture transport change")
    return {"schema": 1, "status": "PASS", "stageA": {"commit": STAGE_A_TESTS[0], "fixtureSha256": STAGE_A_TESTS[1]},
            "lifetime": {"commit": LIFETIME_TESTS[0], "fixtureSha256": LIFETIME_TESTS[1]},
            "identicalPolicySha256": POLICY_SHA256, "onlyPublishChange": insertion.decode().strip(),
            "identicalMethodSha256": {name: sha256(before[name]).hexdigest() for name in methods}}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mcp", type=Path)
    print(json.dumps(review(parser.parse_args().mcp), indent=2, sort_keys=True))
