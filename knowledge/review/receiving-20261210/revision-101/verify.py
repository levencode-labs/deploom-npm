"""Verify the archived production bytes and signed lifetimes offline.

Run with the public MCP verifier from
levencode-labs/deploom-mcp@3cca15d1aa968464182fdd6efa172796eb92e873 on PYTHONPATH.
This verifies the historical identity; it does not claim that the edition is
still fresh. Supply the SHA256 from a separately trusted revision of the index.
"""
from hashlib import sha256
from pathlib import Path
import argparse
import io
import json
import zipfile

from deploom_mcp import shared_records_v2, shared_records_v3

def identity(data):
    return {"bytes": len(data), "sha256": sha256(data).hexdigest()}

def require(value, message):
    if not value:
        raise ValueError(message)

def bounded(data):
    file = zipfile.ZipFile(io.BytesIO(data))
    require(len(file.infolist()) <= 2000 and len(file.namelist()) == len(set(file.namelist())), "ambiguous members")
    require(sum(x.file_size for x in file.infolist()) <= 30_000_000, "excess uncompressed size")
    return file

def check(path, expected):
    require(path.stat().st_size <= 10_000_000, "archive size")
    raw = path.read_bytes()
    require(identity(raw)["sha256"] == expected, "outer SHA-256")
    outer = bounded(raw)
    manifest = json.loads(outer.read("manifest.json"))
    require(set(outer.namelist()) == {*manifest, "manifest.json"}, "unlisted member")
    for filename, item in manifest.items():
        require(identity(outer.read(filename)) == item, "manifest: " + filename)
    summary = json.loads(outer.read("observed-wave.json"))
    for run in ("preparedData", "pages"):
        source = summary[run]
        prefix = "actions/" + str(source["id"]) + "/"
        observed = json.loads(outer.read(prefix + "github-observation.json"))
        require(observed["run"]["head_sha"] == source["commit"] and observed["run"]["conclusion"] == "success", "workflow")
        for metadata in source["verifiedDownloads"]:
            original, = [i for i in observed["artifacts"]["artifacts"] if i["id"] == metadata["id"]]
            require(metadata["bytes"] == original["size_in_bytes"] and metadata["sha256"] == original["digest"].removeprefix("sha256:"), "artifact index")
            if metadata["name"] == "signed-candidate":
                subset = metadata["archivedSubset"]
                data = outer.read(prefix + subset["path"])
                require(all(subset[k] == v for k, v in identity(data).items()), "signed data subset")
            else:
                data = outer.read(prefix + metadata["name"] + ".zip")
                require(all(metadata[k] == v for k, v in identity(data).items()), "artifact bytes")
    signed = bounded(outer.read(prefix + "signed-editions.zip"))
    candidate = bounded(outer.read(prefix + "installed-candidate-acceptance.zip"))
    public = bounded(outer.read(prefix + "installed-public-data-verification.zip"))
    approval = json.loads(candidate.read("installed-candidate.json"))
    require(approval["sourceCommit"] == summary["pages"]["commit"], "signed reported commit")
    installed = json.loads(public.read("public-data-verification.json"))
    released = json.loads(public.read("released-public-data-verification.json"))
    require(installed["mcpVersion"] == "0.2.35" and installed["installedRuntime"]["runtimeReleaseAccepted"] is False, "data reader")
    require(released["mcpVersion"] == "0.2.34", "published reader")
    require(approval["legacyV2"]["legacyConsumer"] == "0.2.33" and approval["legacyV2"]["installedLegacyWheel"] is True, "legacy")
    for prefix, fresh in (("released-", False), ("", True)):
        observations = json.loads(public.read(prefix + "public-data-verification-diagnostics.json"))
        require(observations["status"] == "passed" and not observations["verifierFailures"], "installed observations")
        require(all(observations[k] == 0 for k in ("droppedRequests", "droppedFailures", "observationErrors")), "observation loss")
        expected_files = {name for name in signed.namelist() if name.startswith(("v1/", "v2/", "v3/"))
                          and (fresh or "/freshness." not in name)}
        requests = [x for x in observations["requests"] if x.get("finalHost") == "levencode-labs.github.io"]
        observed_files = {x["route"].removeprefix("/deploom-npm/") for x in requests}
        require(observed_files == expected_files and len(requests) == len(expected_files), "installed capture routes")
        for request in requests:
            require(request["outcome"] == "BODY" and request["httpCode"] == 200, "installed capture HTTP response")
            name = request["route"].removeprefix("/deploom-npm/")
            require(identity(signed.read(name)) == {"bytes": request["bytes"], "sha256": request["bodySha256"]}, "HTTP received bytes: " + name)
        print("Installed HTTP public snapshot bytes matched:", len(expected_files), "including all 480 shards.")
    for name in ("coverage-map.json", "COVERAGE.md", "COVERAGE.ru.md"):
        require(signed.read(name) == outer.read("public-wave-after/" + name), "deployed docs")
    require(sha256(shared_records_v2.public_key_file.read_bytes()).hexdigest() == "3ddcec9f928f7d6d7748072e82069fe8c7115eb45857e3bf1186da5716b748bd", "public verifier key")
    by_edition = {}
    for reader in (shared_records_v2, shared_records_v3):
        edition = "v" + str(reader.SCHEMA)
        def read(name):
            return signed.read(edition + "/" + name)
        def live(name):
            return outer.read("public-wave-after/" + edition + "/" + name)
        def prior(name):
            return outer.read("public-wave-before/" + edition + "/" + name)
        for filename in ("index.json", "index.sig", "freshness.json", "freshness.sig"):
            require(read(filename) == live(filename), edition + " deployment " + filename)
        old = reader.verified_index(prior("index.json"), prior("index.sig"))
        reader.verified_freshness(prior("freshness.json"), prior("freshness.sig"), prior("index.json"), old)
        require((old["revision"], old["recordCount"]) == (99, 1541), "prior signed revision")
        idx = reader.verified_index(read("index.json"), read("index.sig"))
        window = reader.verified_freshness(read("freshness.json"), read("freshness.sig"), read("index.json"), idx)
        require((idx["revision"], idx["recordCount"]) == (101, 1551), "signed revision")
        for report in (released, installed):
            claim = report["knowledge"][edition]
            require(report["knowledge"]["reviewedRecordParity"] is True and report["aggregateRefresh"]["status"] == "READY", "installed parity")
            require(claim["sourceSha256"] == idx["sourceSha256"] and claim["revision"] == idx["revision"] and claim["signatureVerified"] is True, "installed identity")
        for field, value in {"indexSha256": sha256(read("index.json")).hexdigest(), "freshnessSha256": sha256(read("freshness.json")).hexdigest(), "freshnessSignatureSha256": sha256(read("freshness.sig")).hexdigest(), "issuedAt": window["issuedAt"], "expiresAt": window["expiresAt"]}.items():
            require(approval["knowledge"][edition][field] == installed["knowledge"][edition][field] == value, edition + " " + field)
        rows = {}
        for bucket, descriptors in idx["buckets"].items():
            for descriptor in descriptors:
                for row in reader.verified_shard(read(descriptor["path"]), descriptor, bucket):
                    require(row["id"] not in rows, "duplicate record")
                    require(("evidenceScope" in row) == (edition == "v3"), "scope")
                    rows[row["id"]] = {k: v for k, v in row.items() if k != "evidenceScope"}
        require(len(rows) == 1551, "record count")
        by_edition[edition] = rows
        print(edition, "1,551 verified records; source:", idx["sourceSha256"])
    require(by_edition["v2"] == by_edition["v3"], "unscoped projection parity")
    new = {k for k in by_edition["v3"] if k.startswith("receiving-20261210-")}
    require(new == {x["id"] for x in json.loads(outer.read("cohort.json"))} and len(new) == 10, "cohort")
    print("PASS: archived production revision 101. Historical identity only, no assertion of current freshness.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("sha256")
    args = parser.parse_args()
    check(args.bundle, args.sha256)
