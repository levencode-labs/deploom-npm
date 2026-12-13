"""Append verified release declarations to a new, untrusted staging directory."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path.cwd() / "cache"))
from evidence_scopes import annotate_corpus, input_manifest, record_digest
from shards_v4 import typed_from_reviewed
from deploom_mcp.knowledge_contract_v2 import MAX_CORPUS_BYTES

FIXTURE = "fixtures/receiving-contracts-20261213"
CHECK = FIXTURE + "/check.cjs"
FILES = ("v2/records.json", "v3/evidence-scopes.json", "v4/predicates.json", "coverage-inputs.json")
CONTROLS = {
    "reject-declaration": "assert.throws(() => verify({...r, target: 'tampered'}))",
    "reject-optionality": "assert.throws(() => verify({...r, targetOptional: !r.targetOptional}))",
    "reject-unbound-case": "assert.throws(() => verify({...r, cases: []}))",
}
PROFILES = ["npm", "pnpm", "yarn-classic", "yarn-berry-node-modules", "yarn-berry-pnp"]
FOLLOW_UP = {
    "@types/node": "Trace TypeScript resolution of undici-types from @types/node. Type-check a Node fetch signature with the owning tsconfig.",
    "@types/react": "Trace the React declaration's csstype resolution. Type-check a styled JSX element with the consuming compiler.",
    "vue-tsc": "Check the resolved @vue/language-core version, then run vue-tsc --noEmit on a component with typed props.",
    "eslint": "Inspect the effective config with eslint --print-config on a linted file, then lint a syntax fixture using that config.",
    "vite": "Check the bundler resolved by the Vite package. Build a split entry and verify lazy chunk loading in the recipient.",
    "@babel/core": "Inspect the parser selected by Babel Core. Transform a source file containing the recipient's newest syntax with its active preset.",
    "vitest": "If the v8 provider is enabled, run a covered test with coverage.provider set to v8 and verify its file in the coverage report.",
    "@vitest/coverage-v8": "Invoke Vitest with v8 coverage enabled and confirm the report contains an executed source file.",
    "@vitest/browser-playwright": "Run a recipient browser test with the Playwright provider and confirm that the browser test was executed.",
    "@vitest/ui": "Run the recipient's Vitest UI and check that a selected test is discovered and reruns.",
    "react-dom": "Compare the exact React and renderer versions resolved by the same issuer. Render an escaped string with react-dom/server even if the peer range admits both.",
    "react-router-dom": "Resolve react-router from react-router-dom and check a navigation that changes route parameters and query text.",
    "postcss": "Transform a CSS declaration with source maps enabled, then verify that a generated position maps back to the expected source.",
    "sass": "Run the recipient's Sass watcher on a temporary stylesheet and verify that editing an imported partial triggers a rebuild.",
    "workbox-window": "Resolve workbox-core from workbox-window. In a controlled browser check the active worker version after update and an offline reload.",
    "storybook": "Resolve the icons dependency from the Storybook installation and render a story with its toolbar enabled.",
    "@storybook/nextjs": "Confirm the Storybook core resolved by the Next.js integration, build the preview and run a routed story.",
    "@storybook/react-vite": "Inspect the builder resolved from the React framework, build the static preview and load an interactive story.",
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def git(*args):
    return subprocess.check_output(["git", *args], timeout=60)


def encode(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()


def record_id(row):
    return "release13-" + row["package"].removeprefix("@").replace("/", "-") + "-" + row["from"] + "-" + row["to"]


def guidance(row):
    name, version = row["package"], row["to"]
    package, dep = f"{name}@{version}", row["dependency"]
    value, previous = row["target"], row["before"]
    same = (previous, row["beforeOptional"]) == (value, row["targetOptional"])
    edge = f"{dep} {value}"
    if row["property"] == "engines":
        title = f"{package} declares Node {value}"
        action = f"Compare the install, build and deployment runtimes against {package}'s engines.node {value}. "
        action += ("This edge alone does not require changing a compliant Node version." if same else
                   "Align any older runtime before upgrading the compiler.")
        follow = "Run node --version in each job and invoke the workspace tsc --version and tsc --noEmit against its actual configuration."
    elif row["property"] == "peerDependencies":
        optional = row["targetOptional"]
        title = f"{package} declares {'optional ' if optional else ''}peer {edge}"
        action = f"Check {package} against {'optional ' if optional else ''}peer {edge}. "
        action += ("If enabled, align the provider to that range. Leave an unused optional peer absent." if optional else
                   "Align the importing workspace's peer if its locked provider falls outside this range.")
        follow = FOLLOW_UP[name]
    else:
        require(row["property"] == "dependencies", "unexpected contract")
        title = f"{package} declares {edge}"
        action = f"Check the child of {package} against {edge}. "
        action += ("A child satisfying the original range still fits this edge. Check other consumers before retaining it." if same else
                   "If the current child falls outside this range, review overrides and resolve a matching child in the owning lock.")
        follow = FOLLOW_UP[name]
    old = "absent" if previous is None else ("optional " if row["beforeOptional"] else "") + previous
    summary = (f"{row['property']}.{dep} was {old} at {row['from']}. {title}. "
               "This checks a published declaration only. Resolved versions, installation and behavior need recipient checks.")
    return title, summary, action, follow


def make_record(row, claim, source, digest):
    title, summary, action, follow = guidance(row)
    managers = ["npm", "pnpm", "yarn"]
    name = row["package"]
    require(claim == {"package": name, "from": row["from"], "to": row["to"],
                      "check": "test", "outcome": "passed"}, "wrong transition claim")
    conditions = ["The observed profile is npm, pnpm, Yarn Classic, Berry node_modules or Berry PnP."]
    record = dict(schema=2, id=record_id(row), kind="playbook", package=name,
                  fromMajor=int(row["from"].split(".")[0]), toMajor=int(row["to"].split(".")[0]),
                  packageManagers=managers, verifiedTransitions=[{"from":row["from"], "to":row["to"]}],
                  title=title, summary=summary, conditions=conditions, actions=[action],
                  verification=[follow, f"Compare {row['property']}.{row['dependency']} in the exact {name}@{row['to']} package.json with the effective recipient manifest. Verify any patch or replacement separately."],
                  negativeControls=[dict(name=label,expected="reject",fixtureAssertion=assertion)
                                    for label,assertion in CONTROLS.items()],
                  evidence=dict(source=source,fixtureSha256=digest,claim=claim))
    # Context and exact source ownership are also enforced by the installed reader.
    # No peer satisfaction, installation, engine success or target selection is asserted.
    applicability = dict(schema=1,predicates=[dict(id="release-profile",kind="PACKAGE_MANAGER",
                        names=managers,modes=PROFILES,conditionIndex=0)])
    return record, applicability


def prepare(source, base, out):
    require(source == git("rev-parse","--verify",source+"^{commit}").decode().strip(), "exact evidence commit required")
    git("merge-base","--is-ancestor",source,"HEAD")
    corpus, scopes, ledger, config = [json.loads((base/"knowledge"/f).read_bytes()) for f in FILES]
    git("merge-base","--is-ancestor",config["trustedCommit"],source)
    check = git("show", f"{source}:{CHECK}")
    digest = sha256(check).hexdigest()
    receipt = json.loads(git("show", f"{source}:{FIXTURE}/evidence.json"))
    raw = git("show", f"{source}:{FIXTURE}/contracts.json")
    payload = json.loads(raw)
    require(receipt["fixtureSha256"] == digest and sha256(raw).hexdigest().encode() in check, "evidence digest mismatch")
    require(all(assertion.encode() in check for assertion in CONTROLS.values()), "negative controls differ")
    require(payload["trainingSha256"] == sha256(git("show", f"{source}:knowledge/review/receiving-20261213/training.jsonl")).hexdigest(),
            "working cohort drift")
    require(len(payload["contracts"]) == len(receipt["claims"]) == 158 and len(payload["releases"]) == 204,
            "unexpected contract census")
    review = dict(source=f"https://github.com/levencode-labs/deploom-npm/blob/{source}/{CHECK}",
                  fixtureSha256=digest,inputRoots=[FIXTURE],inputs=input_manifest(source,[FIXTURE]),records=[])
    rules = {}
    for row, claim in zip(payload["contracts"],receipt["claims"],strict=True):
        anchor = "|".join((row["package"],row["from"],row["to"]))
        require(anchor.encode() in check.splitlines(), "missing exact release anchor")
        for side, fact in (("from","before"), ("to","target")):
            package = payload["releases"][row["package"]+"@"+row[side]]
            require(package["fields"][row["property"]][row["dependency"]] ==
                    {"value":row[fact],"optional":row[fact+"Optional"]}, "edge and release disagree")
        record, predicates = make_record(row,claim,review["source"],digest)
        corpus["records"].append(record)
        rules[record["id"]] = predicates
        review["records"].append(dict(id=record["id"], recordSha256=record_digest(record),
            level="source-pinned-metadata", basis=dict(path=CHECK,contains=anchor)))
    config["trustedCommit"] = source
    scopes["sources"].append(review)
    scoped = annotate_corpus(encode(corpus), encode(scopes), trusted_commit=source)
    for row in json.loads(scoped)["records"]:
        if row["id"] in rules:
            ledger["bindings"].append(dict(id=row["id"],scopedRecordSha256=record_digest(row),applicability=rules[row["id"]]))
    typed = typed_from_reviewed(scoped, encode(ledger))
    sizes = [len(encode(corpus)), len(scoped), len(typed)]
    require(max(sizes) <= MAX_CORPUS_BYTES, "edition exceeds publisher limits")
    out.mkdir(parents=True,exist_ok=False)
    for filename, value in zip(FILES, (corpus,scopes,ledger,config),strict=True):
        path = out/"knowledge"/filename
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(encode(value))
    print(json.dumps(dict(source=source, added=len(rules), total=len(corpus["records"]), bytes=sizes,
                          v4Sha256=sha256(typed).hexdigest())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    prepare(args.source,args.base.resolve(),args.output.resolve())
