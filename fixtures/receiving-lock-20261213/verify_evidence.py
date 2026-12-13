"""Offline validation of the retained five profiles and their training provenance."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROFILES = ("npm", "pnpm", "yarn-classic", "yarn-berry", "yarn-pnp")
TRAINING = "037131002e3dc6b6bf1ac1d308257675c7922a386b2b905dc2826cffe8dc15bb"


def load(path):
    return json.loads(path.read_bytes())


def require(test, reason):
    if not test:
        raise ValueError(reason)


def check_files(folder, files):
    for name, digest in files.items():
        path = folder / name
        require(path.resolve().is_relative_to(folder.resolve()), "Invalid input path")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == digest, name)


def verify(profile, training):
    path = ROOT.parent / (ROOT.name + "-" + profile)
    receipt = load(path / "receipt.json")
    selection = load(path / "selection.json")
    review = load(path / "review.json")
    evidence = load(path / "evidence.json")
    require(receipt["profile"] == selection["profile"] == profile, "Profile")
    require(receipt["manager"] == selection["manager"], "Manager")
    require(receipt["node"] == ["24.24.0", "linux", "x64"], "Host")
    require(receipt["lockMutation"] is False, "Lock mutation")
    check_files(path, receipt["inputs"])
    require(evidence["fixtureSha256"] == receipt["inputs"]["check.cjs"], "Fixture")
    require(len(evidence["claims"]) == len(selection["changes"]), "Claim count")
    claims = {c["package"]: [c["from"], c["to"]] for c in evidence["claims"]}
    require(claims == selection["changes"] and set(claims) == set(review), "Claim mapping")
    require(all(c["outcome"] == "passed" for c in evidence["claims"]), "Claim outcome")
    upstream = {}
    for source in selection["upstream"]:
        case = training[source["case"]]
        require(case["profile"] == profile, "Training profile")
        require(source["url"] == f"https://github.com/{case['project']}/commit/{case['head']}", "Commit")
        for name in source["packages"]:
            require(name not in upstream, "Duplicate source")
            upstream[name] = case["changes"][name]
    require(upstream == claims, "Source version transitions")
    require(len(receipt["observations"]) == 2, "Arm count")
    for index, arm in enumerate(("before", "after")):
        row = receipt["observations"][index]
        require(row["arm"] == arm, "Arm identity")
        pins = {k: v[index] for k, v in claims.items()} | selection["retained"]
        manifest = load(path / arm / "package.json")
        require(row["versions"] == pins == manifest["dependencies"], "Installed pins")
        require(manifest["packageManager"] == selection["manager"], "Declared manager")
        require(row["rejectedVersionControls"] == len(pins) * 2, "Control count")
        for item in review.values():
            require(item["contains"] in row["checks"], "Observed assertion")
    return len(claims)


def verify_peers():
    rows = load(ROOT / "peers" / "summary.json")
    by_case = {(r["profile"], r["arm"]): r for r in rows}
    require(len(rows) == len(by_case) == 11, "Peer matrix size")
    for profile in PROFILES:
        held, aligned = [by_case[profile, arm] for arm in ("held", "aligned")]
        for row in (held, aligned):
            check_files(ROOT / "peers" / profile / row["arm"], row["files"])
        reject = profile in {"npm", "pnpm"}
        require((held["installerExit"] != 0) == reject, "Strict resolution")
        require(held["ssr"] == ("not installed" if reject else "incompatible renderer 19.3.0"), "Held SSR")
        require(aligned["installerExit"] == 0 and aligned["ssr"] == "aligned SSR 19.3.1", "Aligned SSR")
    frozen = by_case["pnpm", "held-frozen"]
    require(frozen["lockSha256"] == by_case["pnpm", "held"]["files"]["pnpm-lock.yaml"], "Held lock identity")
    require(frozen["installerExit"] == 0 and frozen["ssr"] == "incompatible renderer 19.3.0", "Frozen SSR")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training", type=Path, default=ROOT.parents[1] /
                        "knowledge/review/receiving-20261213/training.jsonl")
    path = parser.parse_args().training
    require(hashlib.sha256(path.read_bytes()).hexdigest() == TRAINING, "Frozen training digest")
    training = {r["id"]: r for r in map(json.loads, path.read_bytes().splitlines())}
    claims = sum(verify(profile, training) for profile in PROFILES)
    verify_peers()
    print(f"Verified {claims} training-backed claims and 11 renderer observations.")
