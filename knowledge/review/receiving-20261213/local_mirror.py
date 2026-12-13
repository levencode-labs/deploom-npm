"""Offline companion for a restricted registry. Never send outputs outside the source environment.

Use freeze once on locally available complete Git repositories. Use replay on those
exact repositories with an already downloaded signed mirror. No remote, package
installation, project command, user configuration or signing key is needed.
"""
import argparse
import asyncio
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
from extract_training import Source, direct, git, digest


def require(ok, why):
    if not ok:
        raise ValueError(why)


def extra_checks(manifest, names):
    """Describe proof still needed. Never return a registry URL or a raw locator."""
    checks = [{"state":"UNKNOWN","reason":"MIRROR_PARITY",
               "next":"For each exact target compare registry identity, dist.integrity and fetched archive digest in the approved Nexus repository. Keep public fallback disabled."}]
    deps = direct(manifest)
    if set(deps) & {"react","react-dom","typescript","@types/react","@types/react-dom"}:
        checks.append({"state":"UNKNOWN","reason":"RENDERER_AND_COMPILER",
                       "next":"Check the effective React and renderer pair from the importing workspace. Compile the owning tsconfig against the selected React declarations and render a server entry."})
    if any(re.search(r"^(?:git[+:]|ssh:|github:|gitlab:|git@|[\w.-]+/[\w.-]+(?:#|$))|[.]git(?:#|$)", spec, re.I)
           for spec in deps.values()):
        checks.append({"state":"UNKNOWN","reason":"GIT_REVISION",
                       "next":"Resolve the locator in the approved mirror. Compare the immutable commit and package identity to the exact lock entry. Do not substitute a registry version."})
    pnpm = manifest.get("pnpm",{})
    if (manifest.get("resolutions") or manifest.get("overrides") or
            isinstance(pnpm,dict) and pnpm.get("overrides")):
        checks.append({"state":"UNKNOWN","reason":"RESOLUTION_POLICY",
                       "next":"Map each forced selector to its effective owner and provider. Recheck the lock after immutable installation and compare the consumer peer ranges."})
    for name in sorted(names):
        if len(name)<=180 and re.fullmatch(r"@[A-Za-z0-9_-][\w.-]*/[A-Za-z0-9_-][\w.-]*",name):
            checks.append({"state":"UNKNOWN","reason":"SCOPE_ROUTE","package":name,
                           "next":"Check authorization and the exact scoped endpoint in the approved registry. Distinguish a missing version from missing access."})
    return checks


def immutable(repo, row):
    h=row["head"]
    require(re.fullmatch("[a-f0-9]{40}",h) and re.fullmatch("[a-f0-9]{40}",row["base"]),"invalid git id")
    require(git(repo.path,"rev-parse",h+"^1").decode().strip()==row["base"], "parent drift")
    require(row["lock"] in ("yarn.lock","package-lock.json","pnpm-lock.yaml"),"lock name")
    require(re.fullmatch(r"(?:[\w@.-]+/)*package[.]json",row["manifest"]) and
            ".." not in row["manifest"].split("/"),"owner path")
    old,new=[repo.snapshot(row[side],row["lock"]) for side in ("base","head")]
    require(old and new and repo.extract(old,new,row["lock"],row["manifest"])==row, "source drift")
    inputs={"package.json":old["root"],row["lock"]:repo.read(row["base"],row["lock"]),
            row["manifest"]:repo.read(row["base"],row["manifest"])}
    for name in (".yarnrc.yml","pnpm-workspace.yaml"):
        raw=repo.read(row["base"],name)
        if raw:
            inputs[name]=raw
    return inputs


def repositories(paths):
    # These stable, local ordinal IDs avoid embedding repository paths in the payload.
    resolved=[Path(f).resolve(strict=True) for f in paths]
    require(len(set(resolved))==len(paths), "duplicate checkout")
    return {f"local-{i:03d}":p for i,p in enumerate(resolved)}


def freeze(args):
    selected=[]
    heads=set()
    for label, path in repositories(args.repos).items():
        repo=Source(path.parent,path.name)
        repo.repo=label
        try:
            ref=git(path,"rev-parse","HEAD").decode().strip()
            for row in repo.candidates(ref):
                if row["head"] in heads or row["profileEvidence"]=="berry-default":
                    continue
                inputs=immutable(repo,row)
                owner=json.loads(inputs[row["manifest"]])
                checks=extra_checks(owner,row["changes"])
                if row["manifest"]!="package.json":
                    other=extra_checks(json.loads(inputs["package.json"]),[])
                    checks.extend(item for item in other if item not in checks)
                selected.append(dict(case=row,extraChecks=checks,hashes={k:digest(v) for k,v in inputs.items()}))
                heads.add(row["head"])
        finally:
            repo.close()
    report=dict(schema=1,scope="LOCAL_ONLY",cases=selected)
    raw=(json.dumps(report,sort_keys=True)+"\n").encode()
    with args.output.open("xb") as stream:
        stream.write(raw)
    print(json.dumps({"cases":len(selected),"inputSha256":sha256(raw).hexdigest(),
                      "checks":Counter(c["reason"] for x in selected for c in x["extraChecks"])}))
    if len(selected)<50:
        raise SystemExit("INCOMPLETE_LOCAL_COHORT")


async def replay(args):
    from evaluate_receivers import verify
    from deploom_mcp import server
    from deploom_mcp.host_evidence_policy import private_package
    data=args.input.read_bytes()
    require(sha256(data).hexdigest()==args.sha256,"changed frozen cohort")
    panel=json.loads(data)
    require(panel["scope"]=="LOCAL_ONLY" and len(panel["cases"])>=50,"incomplete local cohort")
    for field in ("head","id"):
        require(len({item["case"][field] for item in panel["cases"]})==len(panel["cases"]),"repeated case")
    paths=repositories(args.repos)
    rows=[]
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder).resolve()
        os.environ.update(DEPLOOM_MCP_RECORDS_DIR=str(root), DEPLOOM_MCP_KNOWLEDGE_V4="1",
                          DEPLOOM_MCP_RECORDS_MIRROR_ONLY="1")
        edition,_=verify(root,args.site/"v4")
        require(edition["indexSha256"]==args.index_sha256,"unexpected signed index")
        os.environ["DEPLOOM_MCP_LOCAL_CACHE_ONLY"]="1"
        for item in panel["cases"]:
            row=item["case"]
            path=paths[row["project"]]
            repo=Source(path.parent,path.name)
            repo.repo=row["project"]
            try:
                inputs=immutable(repo,row)
                require(item["hashes"]=={k:digest(v) for k,v in inputs.items()},"input mismatch")
            finally:
                repo.close()
            with tempfile.TemporaryDirectory(dir=root) as name:
                for rel,content in inputs.items():
                    dest=Path(name)/rel
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    dest.write_bytes(content)
                query=[dict(package=p,from_version=a,to_version=b,package_manager=row["profile"].split("-")[0])
                       for p,(a,b) in row["changes"].items()]
                skipped=[q for q in query if private_package(q["package"])]
                eligible=[q for q in query if q not in skipped]
                batches=[]
                for start in range(0,len(eligible),16):
                    part=eligible[start:start+16]
                    result=await server.get_shared_migration_knowledge_batch_tool(transitions=part,project_path=name)
                    body=result.structured_content
                    require(not result.is_error and body["ok"] and body["snapshotSha256"]==args.index_sha256
                            and body["snapshotSchema"]==4 and body["sourceSha256"]==edition["sourceSha256"]
                            and body["status"]=="ready" and body["authority"]=="ADVISORY_ONLY"
                            and body["freshness"]=="FRESH" and len(body["results"])==len(part)
                            and all(all(answer.get(k)==v for k,v in q.items())
                                    for q,answer in zip(part,body["results"])),"unverified response")
                    batches.append(body)
                require(all((Path(name)/rel).read_bytes()==content for rel,content in inputs.items()),"input mutation")
                rows.append(dict(id=row["id"],status="UNKNOWN",observed=batches,
                                 skippedPrivate=len(skipped),required=item["extraChecks"]))
    with args.output.open("x",encoding="utf8") as stream:
        stream.write(json.dumps(dict(edition=edition,cohort=args.sha256,rows=rows),sort_keys=True)+"\n")
    print(json.dumps({"replayed":len(rows),"usefulness":"UNSCORED","profileCount":len(set(x["case"]["profile"] for x in panel["cases"]))}))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    cmd=parser.add_subparsers(dest="mode",required=True)
    freeze_cmd=cmd.add_parser("freeze")
    test=cmd.add_parser("replay")
    test.add_argument("--input",type=Path,required=True)
    test.add_argument("--sha256",required=True)
    test.add_argument("--site",type=Path,required=True)
    test.add_argument("--index-sha256",required=True)
    for child in (test,freeze_cmd):
        child.add_argument("--repos",nargs="+",required=True)
        child.add_argument("--output",type=Path,required=True)
    opt=parser.parse_args()
    os.environ.update(GIT_NO_LAZY_FETCH="1",GIT_ALLOW_PROTOCOL="",GIT_TERMINAL_PROMPT="0")
    os.umask(0o077)
    require(not opt.output.exists() and not opt.output.is_symlink(),"choose a new private output")
    if opt.mode=="freeze":
        freeze(opt)
    else:
        asyncio.run(replay(opt))
