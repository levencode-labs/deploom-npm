"""Confirm installed stdio JSON-RPC parity with the stored handler responses.

Uses the installed publisher pin unless explicitly run in isolated test mode.
"""
import argparse
import asyncio
from importlib.metadata import distribution
import json
import os
from pathlib import Path
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters, stdio_client
from evaluate_receivers import SET_HASH, check_inputs, digest, load, require, verify


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


async def execute(args, root):
    cases = load("holdout.jsonl", SET_HASH)
    report = json.loads((args.arm / "results.json").read_bytes())
    raw = (args.arm / "responses.jsonl").read_bytes()
    require(digest(raw) == report["responsesSha256"], "response digest differs")
    records = [json.loads(row) for row in raw.splitlines()]
    wheel = distribution("deploom-mcp")
    record = digest(wheel.read_text("RECORD").encode())
    require(wheel.version == report["runtime"]["deploomMcp"], "installed version differs")
    os.environ.update(DEPLOOM_MCP_RECORDS_DIR=str(root),DEPLOOM_MCP_KNOWLEDGE_V4="1",
                      DEPLOOM_MCP_RECORDS_MIRROR_ONLY="1",DEPLOOM_MCP_PRIVATE_SCOPES="")
    trust = "installed-publisher-key"
    launcher = ["-m","deploom_mcp"]
    if args.test_key:
        # Isolated subprocess only. A candidate pin must be distinct and match the
        # independently recorded, clearly labelled experimental edition.
        from deploom_mcp import shared_records_v2 as v2
        pin = args.test_key.resolve()
        public = bytes.fromhex(pin.read_text().strip())
        require(len(public)==32 and public!=bytes.fromhex(v2.public_key_file.read_text().strip()),"not a test pin")
        require(report["edition"]["trust"]=="isolated-test-key" and digest(public)==report["edition"]["publicKeySha256"],
                "wrong experimental trust domain")
        trust = "isolated-test-key"
        v2.public_key_file = pin
        launcher = ["-c", "import sys; from pathlib import Path; "
                    "from deploom_mcp import shared_records_v2 as v2; v2.public_key_file=Path(sys.argv.pop()); "
                    "from deploom_mcp.server import main; raise SystemExit(main())",str(pin)]
    edition, _ = verify(root, args.site / "v4")
    require(report["edition"] == dict(edition, trust=trust), "different trust or edition")
    env = dict(os.environ, DEPLOOM_MCP_LOCAL_CACHE_ONLY="1",DEPLOOM_MCP_STATE_DIR=str(root/"state"))
    params = StdioServerParameters(command=sys.executable, args=launcher, cwd=str(root), env=env)
    tool = "get_shared_migration_knowledge_batch"
    observed = []
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader,writer) as session:
            await session.initialize()
            require(tool in {t.name for t in (await session.list_tools()).tools}, "MCP batch tool absent")
            for case, expected in zip(cases,records,strict=True):
                require(case["id"] == expected["id"], "case order differs")
                queries = [{"package": name,"from_version": pair[0],"to_version":pair[1],
                            "package_manager":case["profile"].split("-")[0]} for name,pair in case["changes"].items()]
                result = await session.call_tool(tool, arguments={"project_path":str(check_inputs(case).resolve()),"transitions":queries})
                body = getattr(result, "structured_content", None) or getattr(result,"structuredContent",None)
                check_inputs(case)
                require(body and body == json.loads(result.content[0].text), "inconsistent JSON-RPC content")
                observed.append({"id":case["id"],"digest":digest(canonical(body)),
                                 "queries":len(queries),"equal":body == expected["response"]})
    receipt = {"transport":"stdio","tool":tool,"cases":len(observed),"cohort":SET_HASH,
               "installedRecordSha256":record,"recordMatches":record==report["runtime"]["distRecordSha256"],
               "handlerResponsesSha256":digest(raw),"indexSha256":edition["indexSha256"],
               "queries":sum(o["queries"] for o in observed),"equal":sum(o["equal"] for o in observed),"observed":observed}
    if args.test_key:
        receipt.update(trust=trust, publicKeySha256=edition["publicKeySha256"],publisherVerified=False)
    (args.arm/"stdio.json").write_bytes((json.dumps(receipt,sort_keys=True,indent=2)+"\n").encode())
    print({k:v for k,v in receipt.items() if k!="observed"})
    require(receipt["equal"] == receipt["cases"] == 75 and receipt["queries"] == 285,"stdio mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site",type=Path,required=True)
    parser.add_argument("--arm",type=Path,required=True)
    parser.add_argument("--test-key",type=Path,help="Isolated experimental pin only. No production approval.")
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(execute(parser.parse_args(),Path(tmp).resolve()))
