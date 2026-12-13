"""Build reviewed additions for the public reader. Resolve all evidence from pinned Git bytes."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "cache"))
from evidence_scopes import canonical, input_manifest, record_digest, annotate_corpus
from shards_v4 import typed_from_reviewed
from semantic_version import NpmSpec, Version

HERE = ROOT / "knowledge/review/receiving-20261213"
PROFILES = {"npm": "npm", "pnpm": "pnpm", "yarn-classic": "yarn-classic",
            "yarn-berry": "yarn-berry-node-modules", "yarn-pnp": "yarn-berry-pnp"}
VERIFY = {
    "npm": "Review the owning package-lock.json entry and run npm ci --strict-peer-deps with the proposed lock.",
    "pnpm": "Compare pnpm-lock.yaml importer and peer suffixes. Run pnpm install --frozen-lockfile --strict-peer-dependencies with auto-install-peers=false.",
    "yarn-classic": "Inspect all matching yarn.lock v1 selectors and peer warnings after yarn install --frozen-lockfile.",
    "yarn-berry": "Confirm nodeLinker node-modules and run yarn install --immutable and yarn explain peer-requirements. Inspect the resolved provider at the importing workspace.",
    "yarn-pnp": "Confirm nodeLinker pnp and run yarn install --immutable. Resolve the peer from the consuming issuer under yarn node and inspect yarn explain peer-requirements."
}
TESTS = {
    "react": "Render the same component to static HTML and verify escaped text. Check that the consuming workspace resolves the same React and renderer versions.",
    "react-dom": "Render escaped text with react-dom/server. A successful install alone does not establish that the renderer can load the React runtime.",
    "react-router-dom": "Navigate between route parameters and check the query string. Confirm undeclared react-router access still fails under PnP.",
    "postcss": "Transform a declaration with a real PostCSS visitor. Compare emitted CSS and verify an unclosed block still produces a parser error.",
    "typescript": "Type-check node:buffer with module and resolution set to Node16 and types set to node. Retain the negative TS2322 control for an incompatible assignment.",
    "@types/node": "Compile the node:buffer contract and check the intentional TS2322 mismatch. Resolve the declaration provider from the importing workspace.",
    "vite": "Build the ESM entry and compare its named export and output string. Check the recipient chunk names separately.",
    "vitest": "Run the recipient path assertion and compare the passed and failed test counts in the JSON reporter.",
    "workbox-window": "Check messageSW over MessageChannel with GET_VERSION. Test the active service worker and offline reload separately in the recipient browser.",
    "eslint": "Load the effective flat configuration, lint an undeclared identifier, and confirm no-undef still reports it while a declared variable passes.",
    "prettier": "Format a TypeScript declaration and compare the exact formatted output. Confirm that malformed input still fails.",
    "storybook": "Run storybook/test interaction mocks. Inspect YN0086 for @storybook/icons and its React provider before building the preview."
}
COMPANIONS = {
    "react": ("react-dom",), "react-dom": ("react",), "react-router-dom": ("react", "react-dom"),
    "vite": ("vitest",), "vitest": ("vite",), "typescript": ("@types/node",),
    "@types/node": ("typescript",), "storybook": ("react", "react-dom")
}


def require(test, why):
    if not test:
        raise ValueError(why)


def git(*args):
    return subprocess.check_output(["git", *args], timeout=60)


def encode(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()


def binding(mode, version):
    manager = mode.split("-")[0]
    return [{"id":"profile", "kind":"PACKAGE_MANAGER", "names":[manager], "modes":[PROFILES[mode]],
             "conditionIndex":0, **({"range":version} if version else {})}]


def review(source, root, group):
    def content(name):
        return git("show", f"{source}:{root}/{name}")
    def read(name):
        return json.loads(content(name))
    check = content("check.cjs")
    digest = sha256(check).hexdigest()
    evidence = read("evidence.json")
    require(evidence["fixtureSha256"] == digest, "stale check")
    url = f"https://github.com/levencode-labs/deploom-npm/blob/{source}/{root}/check.cjs"
    roots = [root]
    if group in {"pnpm", "npm", "yarn-berry"}:
        roots.insert(0, "fixtures/receiving-lock-20261213")
    catalog = {"source":url,"fixtureSha256":digest,"inputRoots":roots,
               "inputs":input_manifest(source,roots),"records":[]}
    peers = group == "peers"
    if peers:
        rows = read("peers.json")
        controls = ["assert.throws(() => confirm({...r, heldFits: !r.heldFits}))",
                    "assert.throws(() => confirm({...r, to: '0.0.0-invalid'}))"]
    else:
        selected, levels, receipt = map(read, ("selection.json","review.json","receipt.json"))
        require(receipt["lockMutation"] is False and receipt["profile"] == selected["profile"] == group
                and selected["manager"] == receipt["manager"] and receipt["node"] == ["24.24.0","linux","x64"],
                "fixture identity")
        for name, expected in receipt["inputs"].items():
            require(sha256(content(name)).hexdigest() == expected, "receipt input mismatch")
        for index, arm in enumerate(("before","after")):
            expected = {p:ab[index] for p,ab in selected["changes"].items()} | selected["retained"]
            observed = receipt["observations"][index]
            require(observed["versions"] == expected and observed["arm"] == arm
                    and observed["rejectedVersionControls"] == 2*len(expected)
                    and all(d["contains"] in observed["checks"] for d in levels.values()), "arm evidence")
        rows = [{"package":p,"from":a,"to":b,"profile":group,"managerVersion":selected["manager"].split("@")[1]}
                for p,(a,b) in selected["changes"].items()]
        controls = ["assert.throws(() => verifyVersions(wrongVersion), /version mismatch/)",
                    "assert.throws(() => verifyVersions(missing), /missing dependency/)"]
    records, rules = [], {}
    for entry in rows:
        p,a,b,mode = (entry[k] for k in ("package","from","to","profile"))
        manager = mode.split("-")[0]
        claim, = [c for c in evidence["claims"] if (c["package"],c["from"],c["to"]) == (p,a,b)]
        require(all(s.encode() in check for s in (p,a,b,*controls)), "missing fixture assertion")
        ident = "receiver13-" + ("peer-" if peers else "lock-") + mode + "-" + p.replace("@","").replace("/","-") + "-" + a + "-" + b
        version = entry["managerVersion"]
        predicates = binding(mode,version)
        conds = [f"Profile {PROFILES[mode]}" + (f" at {version}." if version else ".")]
        if peers:
            peer, ran, x, y = [entry[k] for k in ("peer","range","before","after")]
            require(NpmSpec(ran).match(Version(y)) and NpmSpec(ran).match(Version(x)) == entry["heldFits"],
                    "semver decision mismatch")
            title = f"Check {peer} before moving {p} to {b}"
            summary = (f"{p}@{b} declares " + ("an optional" if entry["optional"] else "a") +
                       f" {peer} peer of {ran}. {entry['project']} resolved {peer}@{y}. "
                       "This checks one release manifest constraint. Installation and API behavior are unverified.")
            conds.append(f"The current {peer} provider is {x}.")
            predicates.append(dict(id="peer-source",kind="PEER_VERSION",package=peer,state="ANY",range=x,conditionIndex=1))
            action = (f"Keep {peer}@{x} as a candidate for this edge. It satisfies {ran}. "
                      "Check the other consumers before deciding whether to hold it." if entry["heldFits"] else
                      f"Do not hold {peer}@{x} with this provider present. Align it to a version satisfying {ran} "
                      f"when upgrading {p} to {b}. The observed pair used {peer}@{y}.")
            actions = [action]
            verification = [f"Inspect {p}@{b} peerDependencies for {peer} and compare the provider at the importing workspace with {ran}.",VERIFY[mode]]
            if p=="react-dom":
                verification.insert(0,"Match react and react-dom versions exactly and run a server render. Check the actual renderer even when the declared peer range is satisfied.")
            level = "source-pinned-metadata"
            anchor = "|".join([p,a,b,mode,peer,x,y])
        else:
            title = f"Check {p} {a} to {b} under {PROFILES[mode]}"
            summary = f"The locked {mode} fixture exercised {levels[p]['contains']} on both sides. The receiver still needs its own checks."
            conds.extend(["The observed Node version is 24.24.0.", "The host is Linux x64."])
            predicates.extend([dict(id="tested-node",kind="NODE_VERSION",range="24.24.0",conditionIndex=1),
                               dict(id="tested-host",kind="PLATFORM",os=["linux"],architectures=["x64"],conditionIndex=2)])
            actions = [f"Stage {p}@{b} from {a} in the owning manifest. Compare the exact before and after lock entries."]
            if p=="@types/node" and mode=="npm":
                conds.append("A workspace consumes the Node types.")
                predicates.append(dict(id="workspace",kind="WORKSPACE",mode="WORKSPACE",conditionIndex=len(conds)-1))
            targets=[]
            for peer in COMPANIONS.get(p,()):
                held = peer in selected["retained"]
                x,y = [selected["retained"][peer]]*2 if held else selected["changes"][peer]
                predicates.append(dict(id=f"companion-{len(conds)}",kind="TOOLCHAIN_VERSION",package=peer,
                    state="HELD" if held else "SELECTED",range=x,conditionIndex=len(conds)))
                conds.append(f"{peer}@{x} is " + ("held." if held else "included in the update."))
                if not held:
                    predicates[-1]["coverage"]="PARTIAL"
                    conds[-1]=f"The plan moves {peer} from {x} to {y}."
                    targets.append(f"{peer}@{y}")
                if held:
                    actions.append(f"Keep {peer}@{x} for this check. The frozen fixture retained that exact provider.")
                elif p in ("react","react-dom"):
                    actions.append(f"Align {peer} from {x} to {y} in the same change. Check version equality before SSR.")
                else:
                    actions.append(f"Replay the tested pair with {peer} moving from {x} to {y}. Independent movement was not established.")
            if mode=="pnpm" and p in ("react","react-dom"):
                actions.append("Check the renderer with react-dom/server even after a strict frozen install. A pre-existing mismatched lock can pass installation and still fail SSR.")
            if mode=="yarn-berry" and p=="storybook":
                actions.append("The fixture reported YN0086 for Storybook. Resolve the importing workspace's React peer before treating the install as clean.")
            next_test = ("Verify selected targets " + ", ".join(targets) + " in the plan. " if targets else "") + TESTS[p]
            verification = [next_test,VERIFY[mode]]
            if p in ("react","react-dom"):
                verification.append("Renderer guard source https://github.com/react/react/blob/61aa00df822d0eb76d0362eb8b6fdd3527693efe/packages/react-dom/src/shared/ensureCorrectIsomorphicReactVersion.js")
            if p=="workbox-window":
                verification.append("Message protocol source https://github.com/GoogleChrome/workbox/blob/62b9d8ba8eb3c1a2ab8aac9d84c90cda7865d6a3/packages/workbox-window/src/messageSW.ts")
            level,anchor = levels[p]["level"],levels[p]["contains"]
        row = dict(schema=2,id=ident,kind="playbook",package=p,fromMajor=int(a.split('.')[0]),
                   toMajor=int(b.split('.')[0]),packageManagers=[manager],verifiedTransitions=[{"from":a,"to":b}],
                   title=title,summary=summary,conditions=conds,actions=actions,verification=verification,
                   negativeControls=[dict(name=f"reject-mutation-{i}",expected="reject",fixtureAssertion=item)
                                     for i,item in enumerate(controls)],
                   evidence=dict(source=url,fixtureSha256=digest,claim=claim))
        records.append(row)
        rules[ident] = {"schema":1,"predicates":predicates}
        catalog["records"].append(dict(id=ident,recordSha256=record_digest(row),level=level,
                                        basis=dict(path=root+"/check.cjs",contains=anchor)))
    return records,rules,catalog


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    source=git("rev-parse","--verify",args.source+"^{commit}").decode().strip()
    require(source == args.source, "exact source commit required")
    git("merge-base","--is-ancestor",source,"HEAD")
    corpus,scopes,ledger,config=[json.loads((ROOT/"knowledge"/f).read_bytes()) for f in
        ("v2/records.json","v3/evidence-scopes.json","v4/predicates.json","coverage-inputs.json")]
    old=len(corpus["records"])
    rules={}
    for profile in ("peers",*PROFILES):
        root="fixtures/receiving-"+("peers-20261213" if profile=="peers" else "lock-20261213-"+profile)
        records,bindings,reviewed=review(source,root,profile)
        corpus["records"].extend(records)
        scopes["sources"].append(reviewed)
        rules.update(bindings)
    require(len(rules)==len(corpus["records"])-old, "duplicate record")
    config["trustedCommit"]=source
    scoped=annotate_corpus(encode(corpus),encode(scopes),trusted_commit=source)
    for row in json.loads(scoped)["records"]:
        if row["id"] in rules:
            ledger["bindings"].append({"id":row["id"],"scopedRecordSha256":record_digest(row),"applicability":rules[row["id"]]})
    typed=typed_from_reviewed(scoped,encode(ledger))
    out=args.output.resolve()
    require(not out.exists(), "choose a new output directory")
    for path,obj in [("v2/records.json",corpus),("v3/evidence-scopes.json",scopes),("v4/predicates.json",ledger),("coverage-inputs.json",config)]:
        target=out/"knowledge"/path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(encode(obj))
    print(json.dumps({"source":source,"added":len(rules),"total":len(corpus["records"]),
                      "v4Sha256":sha256(typed).hexdigest(),"v4Bytes":len(typed)}))


if __name__ == "__main__":
    main()
