"""Check POSIX PR/main differences from local GitHub ZIPs and three 0.2.31 tgzs.

Run python -B check.py ../release-032 PATH_TO_PREVIOUS_TGZS. No extraction or execution.
"""
import base64, csv, hashlib, io, json, posixpath, re, sys, tarfile, zipfile
from pathlib import Path

SRC, OLD = map(Path, sys.argv[1:])
RUNS = {"pr": ("7b4aca1e", 48528227549), "main": ("bac5bc7f", 48530061832)}
PRIOR = {"darwin-arm64": "6d19a9775dd23ab4b46100ef3f1819023cf8693436aed72fea87ca917ef42b2f",
         "linux-arm64": "db80ff7105a0218386f1d3daee69ee62e15ad307447b791cf65ffc9e541ffc67",
         "linux-x64": "27baf7093e5fa3ec1683a1bdb8a96153c96f6db8480f32fa45ad7e5ba3c9465e"}
BASE = json.loads((SRC / "posix-archives.json").read_bytes())
SITE = "lib/python3.13/site-packages/"
PORTABLE, RECEIPT = "package/portable-runtime.tar.gz", "package/posix-offline.json"
SCRIPTS = {"bin/" + name for name in ("cffi-gen-src cvss_calculator deploom-install-skill deploom-mcp "
                                     "httpx2 idna jsonschema mcp normalizer uvicorn").split()}
WORK = "bin/deploom-workspace"
SH = b'#!/bin/sh\nexec "$(dirname "$0")/python3.13" -I -B -m deploom_mcp.workspace_edits "$@"\n'


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_zip(target, key):
    prefix, run = RUNS[key]
    checks = json.loads((SRC / f"checks-npm-{prefix}.json").read_bytes())
    job, = [r for r in checks["runs"] if r["id"] == run]
    item, = [a for a in job["artifacts"] if a["name"] == "cli-postmerge-" + target]
    check(job["state"] == "success" and item["workflow_run"]["head_sha"] == checks["sha"], "source")
    file = SRC / str(run) / (str(item["id"]) + ".zip")
    with file.open("rb") as stream:
        check("sha256:" + hashlib.file_digest(stream, "sha256").hexdigest() == item["digest"], "zip digest")
    with zipfile.ZipFile(file) as z:
        raw = z.read(f"archives/deploom-{target}-0.2.32.tgz")
        receipt = json.loads(z.read("result/lifecycle/receipt.json"))
        lines = z.read("result/installed.log").decode().splitlines()
        clients = [json.loads(s) for s in lines if s.startswith('{"client"')]
        check(receipt["status"] == "PASS" and receipt["lifecycle"]["updated"][0] == "0.2.35"
              and sorted(c["client"] for c in clients) == ["claude", "codex", "opencode"]
              and all(c["tools"] == 17 and c["skill"] == "2.0.33" for c in clients)
              and sum("installed workspace command applied the manifest patch" in s for s in lines) == 3, "smoke")
    check(sha(raw) == BASE[target][key], "tgz digest")
    return raw, dict(run=run, source=checks["sha"], artifact=item["id"], zipDigest=item["digest"],
                     installedClientChecks=len(clients), workspacePatchChecks=3)


def inventory(raw):
    nodes, data, times = {}, {}, {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r|gz") as tar:
        for m in tar:
            path = m.name.removeprefix("./")
            check(path not in nodes, "duplicate " + path)
            contents = tar.extractfile(m).read() if m.isfile() else b""
            nodes[path] = (m.type, m.mode, m.linkname, sha(contents), len(contents), m.uid, m.gid)
            times[path] = m.mtime
            if m.isfile() and (path.endswith((".dist-info/RECORD", ".dist-info/entry_points.txt", ".cjs"))
                               or path in {PORTABLE, RECEIPT, "package/package.json"}
                               or (path.startswith("bin/") and len(contents) < 4096)):
                data[path] = contents
    return nodes, data, times


def record_fields(raw):
    digest = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b"=").decode()
    return ["sha256=" + digest, str(len(raw))]


def inspect(raw, target, version, info):
    outer, package, _ = inventory(raw)
    portable = package[PORTABLE]
    check(json.loads(package[RECEIPT]) == dict(version=version, target=target, sha256=sha(portable)), "receipt")
    check(package[RECEIPT] == (json.dumps(dict(version=version, target=target, sha256=sha(portable)),
          separators=(",", ":")) + "\n").encode(), "noncanonical receipt")
    pkg = json.loads(package["package/package.json"])
    check(pkg["bin"] == {"deploom": "bin/deploom.cjs"} and pkg["version"] == version, "npm bin")
    launch, cli = package["package/bin/launch.cjs"], package["package/bin/deploom.cjs"]
    check(all(snippet in launch for snippet in [b"'bin/python3.13'", b"spawn(pythonBin(runtime)",
                                               b"['-I', '-B', '-m', 'deploom_mcp']"]), "MCP launch")
    check(b"scripts/install_skill.py" in cli and b"execFileSync(pythonBin(versionDir(version))" in cli, "Skill")
    install = package["package/bin/posix-runtime.cjs"]
    check(b"bin/python3.13" in install and b"'-m', 'pip'" in install and b"run(python, " in install
          and b"bin/deploom-workspace" in install and b"fs.renameSync(runtime, dest)" in cli, "bootstrap")
    check(b"'-m', 'deploom_mcp.public_cache'" in cli, "cache")
    if version == "0.2.32":
        diagnose = package["package/bin/diagnose.cjs"]
        check(b"'-m', 'deploom_mcp.coverage_diagnosis'" in cli and b"pythonBin(runtime)" in diagnose
              and b"'-m', 'deploom_mcp.installed_diagnostics'" in diagnose, "diagnostic")
    check(not any(s.encode() in v for k,v in package.items() if k.endswith(".cjs") for s in SCRIPTS),
          "direct npm runtime script reference")
    inner, data, times = inventory(portable)
    stage = {p: v.split(b"\n", 1)[0] for p,v in data.items() if p.startswith("bin/") and v.startswith(b"#!")
             and b"/stage-" in v.split(b"\n", 1)[0]}
    check(set(stage) == SCRIPTS and len(set(stage.values())) == 1, "staging scripts")
    header = next(iter(stage.values()))
    check(re.fullmatch(rb"#!/[a-zA-Z/_.-]+/stage-[A-Za-z0-9]{6}/runtime/bin/python3\.13", header), "shebang")
    check(data[WORK] == SH and all(inner[s][1] == 0o755 for s in SCRIPTS | {WORK}), "launcher modes")
    # Reconstruct the original pip workspace entry point from its peer and entry_points.txt.
    original = data["bin/deploom-mcp"].replace(b"deploom_mcp.server", b"deploom_mcp.workspace_edits")
    records, rows, checked = {}, {}, 0
    for path, content in data.items():
        if not path.endswith(".dist-info/RECORD"):
            continue
        entries = list(csv.reader(io.StringIO(content.decode())))
        if not any(row[0].removeprefix("../../../") in SCRIPTS for row in entries):
            continue
        records[path] = []
        for name, digest, size in entries:
            node = posixpath.normpath(SITE + name)
            if not digest:
                check(node == path and not size, "missing hash " + node)
                continue
            if node in SCRIPTS | {WORK}:
                check(node not in rows, "duplicate row")
                rows[node] = [digest, size]
                records[path].append(node)
            if node == WORK:
                check(b"deploom-workspace = deploom_mcp.workspace_edits:main" in data[path[:-6] + "entry_points.txt"]
                      and [digest, size] == record_fields(original) != record_fields(SH), "workspace RECORD")
            else:
                actual = inner[node]
                expected = "sha256=" + base64.urlsafe_b64encode(bytes.fromhex(actual[3])).decode().rstrip("=")
                check([digest, size] == [expected, str(actual[4])], "unexpected stale RECORD " + node)
                checked += 1
    check(set(rows) == SCRIPTS | {WORK} and len(records) == 9, "RECORD coverage")
    info.update(sha256=sha(raw), portableSha256=sha(portable), shebang=header.decode(),
                matchingHashedRowsInNineRecords=checked, workspaceRecorded=rows[WORK],
                workspaceActual=record_fields(SH), workspaceOriginalReconstructed=True)
    return outer, inner, data, times, records, rows


def compare(target):
    info = {}
    old = (OLD / f"deploom-{target}-0.2.31.tgz").read_bytes()
    check(sha(old) == PRIOR[target], "0.2.31 digest")
    inspect(old, target, "0.2.31", info.setdefault("previous", {}))
    results = []
    for key in RUNS:
        raw, info[key] = read_zip(target, key)
        results.append(inspect(raw, target, "0.2.32", info[key]))
    (outer, left, a, at, records, ar), (outer2, right, b, bt, records2, br) = results
    check(re.sub("stage-......", "stage-XXXXXX", info["pr"]["shebang"]) ==
          re.sub("stage-......", "stage-XXXXXX", info["main"]["shebang"]), "different prefixes")
    check(outer.keys() == outer2.keys() and left.keys() == right.keys(), "tree changed")
    check({n for n in outer if outer[n] != outer2[n]} == {PORTABLE, RECEIPT}, "outer changes")
    changed = {n for n in left if left[n] != right[n]}
    check(records == records2 and changed == SCRIPTS | records.keys(), "unexpected portable changes")
    check(all(left[n][:3] == right[n][:3] and left[n][4:] == right[n][4:] for n in changed), "metadata")
    for path in SCRIPTS:
        check(a[path].split(b"\n", 1)[1] == b[path].split(b"\n", 1)[1], "script body " + path)
    for record, names in records.items():
        patched = a[record]
        for name in names:
            check(ar[name][0] != br[name][0] and ar[name][1] == br[name][1], "row " + name)
            patched = patched.replace(ar[name][0].encode(), br[name][0].encode(), 1)
        check(patched == b[record], "non-hash RECORD change " + record)
    count = sum(n.startswith(SITE + "deploom_mcp/") and left[n][0] == b"0" for n in left)
    check(count == 310, "MCP file count")
    info.update(scriptsChangedOnlyInShebang=sorted(SCRIPTS), recordHashChanges=records,
                changedRecordRows=sum(map(len, records.values())), unchangedModesAndLinks=True,
                outerFilesChanged=[PORTABLE, RECEIPT], innerPayloadBytesOutsideListedFilesIdentical=True,
                portableFilesChanged=len(changed), portableMtimeChanges=sum(at[k] != bt[k] for k in at),
                portableMemberOrderChanged=list(left) != list(right), identicalMcpFiles=count,
                identicalWorkspaceLauncher=True)
    return info


report = {target: compare(target) for target in PRIOR}
findings = {
    "scope": "Local evidence only. No downloaded code was executed. PASS means the delta was accounted for.",
    "normalNpmUse": "No direct use of the ten wrappers was found. npm exposes only deploom. Setup runs "
                    "pip and install_skill.py via the staged or installed Python. Registered clients use "
                    "Node and bin/python3.13 -I -B -m deploom_mcp. Cache and diagnostics also select Python. "
                    "The mcp token in codex mcp list is a client argument.",
    "directUseRisk": "The ten pip wrappers name an absolute temporary interpreter. Direct execution after "
                     "relocation normally fails and could run a different interpreter if that path exists.",
    "recordRisk": "The shell wrapper for deploom-workspace finds its sibling Python. Its pip RECORD row "
                  "still describes the prior generated script. Strict RECORD verification would flag it. "
                  "The other hashed rows of the nine affected RECORDs match. The same defect exists in 0.2.31.",
    "reproducibility": "Runtime tar timestamps and sometimes order differ. The six-character stage suffix "
                       "changes ten shebangs and eleven RECORD hashes. Keep each archive's own digest.",
}
print(json.dumps(dict(scope="STATIC_LOCAL_ARCHIVE_COMPARISON", status="PASS", findings=findings, platforms=report),
                 indent=2, sort_keys=True))
