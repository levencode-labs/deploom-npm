"""Offline installed MCP benchmark. Rehydrate with extract_holdout.py first."""
import argparse
import asyncio
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from importlib import metadata
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile

HERE = Path(__file__).resolve().parent
MODES = {"npm":"npm", "pnpm":"pnpm", "yarn-classic":"yarn-classic",
         "yarn-berry":"yarn-berry-node-modules", "yarn-pnp":"yarn-berry-pnp"}
CHECK = {"npm":"npm ci", "pnpm":"pnpm install", "yarn-classic":"--frozen-lockfile",
         "yarn-berry":"node-modules", "yarn-pnp":"pnp"}
SET_HASH = "c9e4137c5dadca2693100a13aac384f6d35c96e8a71f99cd1ead89d793690088"
ORACLE_HASH = "952bebbc0679ca4883b36d87ab40369c121f94fe988486860eb4521b1022a8c2"


def digest(raw):
    return sha256(raw).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path, expected):
    data = (HERE / path).read_bytes()
    require(digest(data) == expected, "frozen input changed: " + path)
    return [json.loads(x) for x in data.splitlines()]


def check_inputs(case):
    root = HERE / "receivers" / case["id"]
    for side in ("base", "head"):
        expected = {"package.json":case["sha256"][side+"Manifest"], case["lock"]:case["sha256"][side+"Lock"]}
        expected.update({k.split(":",1)[1]:v for k,v in case["sha256"].items() if k.startswith(side+":")})
        actual = {f.name:digest(f.read_bytes()) for f in (root/side).iterdir() if f.is_file() and not f.is_symlink()}
        require(expected == actual, "receiver changed: "+case["id"])
    return root / "base"


def verify(root, folder):
    from deploom_mcp import shared_records_v2 as v2, shared_records_v4 as v4, cache_status
    folder = folder.resolve()
    def read(name, limit):
        path = folder / name
        require(path.resolve().is_relative_to(folder) and not path.is_symlink(), "invalid shard")
        with path.open("rb") as f:
            data = f.read(limit+1)
        require(len(data) <= limit, "mirror file over limit")
        return data

    require(v4.refresh_from_mirror(root, read), "installed MCP rejected signed v4 mirror")
    s = cache_status.knowledge_status(root, typed=True)
    require((s["status"],s["freshness"],s["completeness"]) == ("READY","FRESH","COMPLETE"), "snapshot not ready")
    db_path = root / v4.DB
    with v2.stable_read(db_path), closing(sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        index, (raw,sig,_) = v2.read_index(db, domain=v4.DOMAIN, schema=4)
        window = v4.read_freshness(db,index,raw)
        records = [row for key, group in index["buckets"].items() for shard in group
                   for row in v4.read_shard(db,shard,key,window)]
        require(len({row["id"] for row in records})==len(records)==index["recordCount"], "record count or identity")
        info = {"schema":4,"recordCount":len(records),"revision":index["revision"],"indexSha256":digest(raw),
                "sourceSha256":index["sourceSha256"],"indexSignatureSha256":digest(sig),
                "publicKeySha256":digest(bytes.fromhex(v2.public_key_file.read_text().strip())),"window":window}
    by_package = defaultdict(list)
    for row in records:
        by_package[row["package"]].append(row)
    return info,by_package


def miss_axis(records, query):
    rows = records.get(query["package"],[])
    if not rows:
        return "package"
    pair = {"from":query["from_version"],"to":query["to_version"]}
    matches = [r for r in rows if pair in r["verifiedTransitions"]]
    if not matches:
        return "transition"
    if not any(query["package_manager"] in r["packageManagers"] for r in matches):
        return "manager"
    return "applicability"


def score_component(case, truth, manifest, obs, item, axis):
    name, start, target = truth["name"],truth["from"],truth["to"]
    profile = case["profile"]
    expected_mode = MODES[profile]
    manager = profile.split("-")[0]
    d = item.get("diagnostic",{})
    advice = d.get("nextProjectCheck","").lower()
    section = d.get("declarationSection")
    declaration = manifest.get(section,{}).get(name) if section in ("dependencies","devDependencies","optionalDependencies") else None
    flag = d.get("targetInDeclaredRange")
    version = d.get("observedVersion")
    mode = obs.get("managerMode")
    errors = []
    if obs.get("manager") not in (None,manager) or mode not in (None,expected_mode,"yarn-berry" if profile in ("yarn-berry","yarn-pnp") else expected_mode):
        errors.append("profile")
    if section and not declaration:
        errors.append("section")
    if version is not None and version != start:
        errors.append("source")
    if flag is not None and flag is not truth["baseAcceptsTarget"]:
        errors.append("range")
    decision = None
    profile_seen = obs.get("status")=="OBSERVED" and obs.get("manager")==manager and mode==expected_mode
    evidence = (profile_seen and truth["baseAcceptsSource"] is True and truth["headAcceptsTarget"] is True)
    if (evidence and declaration and d.get("status")=="UNKNOWN" and flag is not None
            and name.lower() in advice and target in advice and CHECK[profile] in advice):
        if flag is False and truth["headSpec"] != truth["baseSpec"] and "package.json" in advice and section.lower() in advice:
            decision = "required-declaration-edit"
        if flag is True and version == start:
            decision = "compatible-declaration-observed-lock"
    for card in item.get("knowledge",[]):
        if card.get("applicability",{}).get("status") != "APPLICABLE":
            continue
        if card.get("matchStrength") != "verified-exact-transition" or axis!="applicability" or not profile_seen:
            errors.append("unbound-applicable")
            continue
        for action in card.get("actions",[]):
            if (evidence and isinstance(action,str) and name.lower() in action.lower() and target in action
                    and re.search(r"\b(?:align|upgrade|update|pin|bump)\b",action,re.I)):
                decision = decision or "exact-confirmed-action"
    return {"name":name,"coverageAxis":axis,"decision":decision if not errors else None,
            "errors":errors,"reason":d.get("sourceReason",d.get("reason",item.get("status")))}


async def replay(case, truth, records, info):
    from deploom_mcp.server import get_shared_migration_knowledge_batch_tool
    base = check_inputs(case)
    manager = case["profile"].split("-")[0]
    queries = [{"package":name,"from_version":v[0],"to_version":v[1],"package_manager":manager}
               for name,v in case["changes"].items()]
    oracle = {check["name"]:check for check in truth["checks"]}
    require(set(oracle) == set(case["changes"]) and case["profile"]==truth["profile"], "oracle mismatch")
    manifest = json.loads((base/"package.json").read_bytes())
    try:
        result = await get_shared_migration_knowledge_batch_tool(transitions=queries,project_path=str(base.resolve()))
        body = getattr(result, "structured_content", None) or getattr(result, "structuredContent", None) or {}
        require(body == json.loads(result.content[0].text), "wire/structured mismatch")
    except Exception as exc:
        body = {"ok":False, "status":"handler-error","exception":type(exc).__name__}
    check_inputs(case)
    rows = body.get("results", [])
    trusted = (body.get("ok") is True and body.get("status")=="ready" and body.get("snapshotSchema")==4
               and body.get("snapshotRevision")==info["revision"] and body.get("snapshotSha256")==info["indexSha256"]
               and body.get("sourceSha256")==info["sourceSha256"] and body.get("freshness")=="FRESH"
               and body.get("authority")=="ADVISORY_ONLY" and body.get("snapshotSource")=="verified-pages"
               and len(rows)==len(queries) and all(all(row.get(k)==v for k,v in q.items()) for q,row in zip(queries,rows)))
    obs = body.get("projectObservation",{})
    scores = [score_component(case,oracle[q["package"]],manifest,obs,rows[i] if trusted else {},miss_axis(records,q))
              for i,q in enumerate(queries)]
    ok = trusted and not any(s["errors"] for s in scores)
    useful = ok and any(s["decision"] for s in scores)
    full = ok and all(s["decision"] for s in scores)
    same = all(a.split(".")[0]==b.split(".")[0] for a,b in case["changes"].values())
    patch = all(a.split(".")[:2]==b.split(".")[:2] for a,b in case["changes"].values())
    result = {"id":case["id"],"profile":case["profile"],"trusted":trusted,"useful":useful,"allComponents":full,
              "slice":"patch" if patch else "minor" if same else "major","joint":len(scores)>1,
              "observation":obs.get("status"),"components":scores}
    return result,body


def summary(rows):
    def counts(group):
        return {"total":len(group),"useful":sum(r["useful"] for r in group),
                "allComponents":sum(r["allComponents"] for r in group),
                "requiredEdit":sum(r["useful"] and any(c["decision"]=="required-declaration-edit" for c in r["components"]) for r in group),
                "trusted":sum(r["trusted"] for r in group)}
    table = {"overall":counts(rows)}
    for name in MODES:
        table[name] = counts([r for r in rows if r["profile"]==name])
    for name in ("patch","minor","major"):
        table[name] = counts([r for r in rows if r["slice"]==name])
    table["sameMajor"] = counts([r for r in rows if r["slice"]!="major"])
    table["joint"] = counts([r for r in rows if r["joint"]])
    table["single"] = counts([r for r in rows if not r["joint"]])
    table["missedCaseAxes"] = dict(Counter(c["coverageAxis"] for r in rows if not r["useful"] for c in r["components"]))
    table["decisions"] = dict(Counter(c["decision"] for r in rows if r["useful"] for c in r["components"] if c["decision"]))
    table["errors"] = dict(Counter(e for r in rows for c in r["components"] for e in c["errors"]))
    table["thresholdPassed"] = table["overall"]["useful"]>=57 and all(table[p]["useful"]>=9 for p in MODES)
    return table


async def run(args):
    cases = load("holdout.jsonl",SET_HASH)
    oracle = {row["id"]:row for row in load("independent/checked.jsonl",ORACLE_HASH)}
    require(len(oracle)==len(cases)==75 and Counter(c["profile"] for c in cases)==Counter({p:15 for p in MODES}),"bad cohort")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        os.environ.update(DEPLOOM_MCP_RECORDS_DIR=str(root),DEPLOOM_MCP_KNOWLEDGE_V4="1",
                          DEPLOOM_MCP_RECORDS_MIRROR_ONLY="1",DEPLOOM_MCP_PRIVATE_SCOPES="")
        from deploom_mcp import shared_records_v2 as v2
        if args.test_key:
            v2.public_key_file = args.test_key.resolve()
        package = metadata.distribution("deploom-mcp")
        require(package.locate_file("deploom_mcp/shared_records_v2.py").resolve()==Path(v2.__file__).resolve(),"distribution mismatch")
        info, records = verify(root,args.site / "v4")
        os.environ["DEPLOOM_MCP_LOCAL_CACHE_ONLY"] = "1"
        info["trust"] = "isolated-test-key" if args.test_key else "installed-publisher-key"
        identity = {"python":sys.version.split()[0],"deploomMcp":package.version,
                    "distRecordSha256":digest(package.read_text("RECORD").encode())}
        rows = []
        args.out.mkdir(parents=True,exist_ok=False)
        with (args.out/"responses.jsonl").open("w",encoding="utf-8",newline="\n") as raw:
            for case in cases:
                row,body = await replay(case,oracle[case["id"]],records,info)
                raw.write(json.dumps({"id":case["id"],"response":body},sort_keys=True,separators=(",",":"))+"\n")
                rows.append(row)
        report = {"inputs":{"holdout":SET_HASH,"oracle":ORACLE_HASH,"rubric":digest((HERE/"RUBRIC.md").read_bytes()),
                            "runner":digest(Path(__file__).read_bytes())},
                  "runtime":identity,"edition":info,"responsesSha256":digest((args.out/"responses.jsonl").read_bytes()),
                  "summary":summary(rows),"cases":rows}
        (args.out/"results.json").write_bytes((json.dumps(report,sort_keys=True,indent=2)+"\n").encode())
        print(json.dumps(report["summary"],sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--site",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--test-key",type=Path,help="Isolated test key only. Never qualifies a production signature.")
    asyncio.run(run(parser.parse_args()))
