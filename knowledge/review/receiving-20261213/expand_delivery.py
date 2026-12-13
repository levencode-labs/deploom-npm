"""Post-score audit. Retrieve the full, snapshot-bound evidence for compacted APPLICABLE rows."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from check_delivery import check
from evaluate_receivers import MODES, SET_HASH, check_inputs, digest, load, require, verify
from verify_stdio import canonical


async def main(args):
    cohort = load("holdout.jsonl", SET_HASH)
    receipt = check(args.receipt, cohort)
    sys.path.insert(0, str(args.ci.resolve()))
    from installed_release_guard import check_installed
    require(check_installed(args.ci/"mcp-release.json") == receipt["reader"], "reader changed")
    from deploom_mcp import server, shared_records_v2 as v2
    raw = (args.arm / "responses.jsonl").read_bytes()
    require(digest(raw) == receipt["stdio"]["handlerResponsesSha256"], "arm changed")
    with TemporaryDirectory() as td:
        root = Path(td).resolve()
        os.environ.update(DEPLOOM_MCP_RECORDS_DIR=str(root), DEPLOOM_MCP_KNOWLEDGE_V4="1",
                          DEPLOOM_MCP_RECORDS_MIRROR_ONLY="1", DEPLOOM_MCP_PRIVATE_SCOPES="")
        trust = "installed-publisher-key"
        if args.test_key:
            pin = args.test_key.resolve()
            require(pin == (args.site/"test-public.hex").resolve() and
                    pin.read_text().strip() != v2.public_key_file.read_text().strip(), "wrong test pin")
            v2.public_key_file = pin
            trust = "isolated-test-key"
        info, _ = verify(root, args.site/"v4")
        require(dict(info,trust=trust) == receipt["edition"], "unexpected signed data")
        os.environ["DEPLOOM_MCP_LOCAL_CACHE_ONLY"] = "1"
        output = []
        for case, line, sample in zip(cohort,raw.splitlines(),receipt["samples"],strict=True):
            response = json.loads(line)
            require(response["id"] == case["id"] and digest(canonical(response["response"])) == sample["sha256"],
                    "response digest or order mismatch")
            for item in response["response"]["results"]:
                for short in item["knowledge"]:
                    if short["applicability"]["status"] != "APPLICABLE":
                        continue
                    require(short["matchStrength"] == "verified-exact-transition", "weak match")
                    path = check_inputs(case)
                    expanded = "actions" not in short
                    card = short
                    if expanded:
                        result = await server.get_shared_migration_evidence_tool(
                            **item["evidenceRequest"],record_id=short["recordId"],project_path=str(path.resolve()))
                        data = result.structured_content
                        require(not result.is_error and data == json.loads(result.content[0].text)
                                and data["ok"] and data["status"] == "found"
                                and data["snapshotSha256"] == info["indexSha256"] and data["freshness"] == "FRESH"
                                and data["snapshotRevision"] == info["revision"] and data["snapshotSchema"] == 4
                                and data["projectObservation"]["managerMode"] == MODES[case["profile"]]
                                and data["authority"] == "ADVISORY_ONLY", "wrong evidence response")
                        card, = data["knowledge"]
                        require(card["recordId"] == short["recordId"] and card["title"] == short["title"]
                                and card["verification"] == short["verification"], "compact mismatch")
                        check_inputs(case)
                    require(card["applicability"]["status"] == "APPLICABLE"
                            and card["matchStrength"] == "verified-exact-transition"
                            and card["applicability"]["nextProjectCheck"] and card["actions"], "unverified action")
                    output.append(dict(id=case["id"],name=item["package"],record=card["recordId"],
                                       expanded=expanded,action=card["actions"][0],
                                       check=card["applicability"]["nextProjectCheck"]))
        require(len(output) == receipt["exactCards"].get("APPLICABLE", 0), "missing applicable rows")
    with args.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(dict(snapshot=info["indexSha256"],observations=output),f,indent=2,sort_keys=True)
        f.write("\n")
    print(len(output), "actions verified,", sum(x["expanded"] for x in output), "via evidence lookup")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ci","site","arm","receipt","out","test-key"):
        parser.add_argument("--"+name,type=Path,required=name!="test-key")
    asyncio.run(main(parser.parse_args()))
