"""Deterministically partition the trusted v2-native migration-knowledge corpus.

The source is repository-maintained, immutable first-party fixture evidence.
No user contributions or LLM-generated records enter the signed publisher.
"""
import argparse
import hashlib
import json
import re
import subprocess
from functools import lru_cache
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, build_opener
from collections import defaultdict
from pathlib import Path

from deploom_mcp.knowledge_contract_v2 import SOURCE

from evidence_scopes import validate_public_corpus

MAX_SHARD = 256_000
MAX_MANIFEST = 2_000_000
MAX_TOTAL = 32_000_000
MAX_SHARDS = 2048


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")


def git(*args, cwd=None):
    return subprocess.check_output(["git", *args], cwd=cwd, timeout=60)


class NoRegistryRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Anonymous npm metadata must not redirect")


@lru_cache(maxsize=4096)
def public_version(package, version):
    """Prove that this is an exact, anonymously visible npm package version."""
    name = quote(package, safe="@")
    release = quote(version, safe=".-")
    url = f"https://registry.npmjs.org/{name}/{release}"
    with build_opener(NoRegistryRedirect()).open(url, timeout=15) as response:
        if response.status != 200:
            raise ValueError("Unexpected public npm response")
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Unbounded npm metadata response")
    metadata = json.loads(raw)
    if not isinstance(metadata, dict) or metadata.get("name") != package or metadata.get("version") != version:
        raise ValueError("Public npm did not confirm package/version")
    return True


class _TrustedFixtureVerifier:
    """Reuse immutable source bytes only within one publisher invocation.

    Each instance binds one trusted commit and repository. Claims, recorded
    hashes, public versions and negative controls remain per-record checks.
    """

    def __init__(self, trusted_commit):
        if not re.fullmatch(r"[a-f0-9]{40}", trusted_commit):
            raise ValueError("Invalid immutable fixture identity")
        self.trusted_commit = trusted_commit
        self.cwd = Path.cwd()
        self.sources = {}

    def _source(self, source):
        match = SOURCE.fullmatch(source)
        if not match:
            raise ValueError("Invalid immutable fixture identity")
        if source not in self.sources:
            commit, path = match.groups()
            subprocess.run(["git", "merge-base", "--is-ancestor", commit, self.trusted_commit],
                           cwd=self.cwd, stdout=subprocess.DEVNULL, check=True, timeout=30)
            raw = git("show", f"{commit}:{path}", cwd=self.cwd)
            if len(raw) > 16_000:
                raise ValueError("Oversized fixture source")
            actual_sha = hashlib.sha256(raw).hexdigest()
            receipt_path = path.removesuffix("check.cjs") + "evidence.json"
            receipt_raw = git("show", f"{commit}:{receipt_path}", cwd=self.cwd)
            if len(receipt_raw) > 64_000:
                raise ValueError("Oversized evidence receipt")
            receipt = json.loads(receipt_raw)
            if (not isinstance(receipt, dict) or set(receipt) != {"fixtureSha256", "claims"}
                    or receipt["fixtureSha256"] != actual_sha):
                raise ValueError("No independently reviewed matching source-exact fixture claim")
            self.sources[source] = actual_sha, receipt["claims"], raw.decode("utf-8")
        return self.sources[source]

    def verify(self, record):
        actual_sha, claims, text = self._source(record["evidence"]["source"])
        if actual_sha != record["evidence"]["fixtureSha256"]:
            raise ValueError("Fixture identity differs from recorded SHA256")
        claim = record["evidence"]["claim"]
        if claim not in claims:
            raise ValueError("No independently reviewed matching source-exact fixture claim")
        for transition in record["verifiedTransitions"]:
            public_version(record["package"], transition["from"])
            public_version(record["package"], transition["to"])
        for expected in (claim["package"], claim["from"], claim["to"],
                         *(item["fixtureAssertion"] for item in record["negativeControls"])):
            if expected not in text:
                raise ValueError("Missing negative control or version claim in pinned fixture")
        return True


def trusted_fixture(record, trusted_commit):
    """Verify source/receipt from a pinned ancestor of trusted main, never PR files."""
    return _TrustedFixtureVerifier(trusted_commit).verify(record)


def write_shards(raw, destination, *, revision, trusted_commit=None, max_shard_bytes=MAX_SHARD,
                 edition_schema=2):
    if type(revision) is not int or not 25 <= revision < 2**53:
        raise ValueError("Invalid signed edition revision")
    if not 512 <= max_shard_bytes <= MAX_SHARD:
        raise ValueError("Invalid shard size budget")
    if type(edition_schema) is not int or edition_schema not in (2, 3, 4):
        raise ValueError("Invalid signed knowledge edition schema")
    if edition_schema == 4:
        # Older strict consumers need not import the typed contract.
        from shards_v4 import validate_typed_corpus
        data = validate_typed_corpus(raw)
    else:
        data = validate_public_corpus(raw)
    record_schema = 3 if edition_schema == 4 else 2
    for row in data["records"]:
        if ("evidenceScope" in row) != (edition_schema >= 3):
            raise ValueError("Scoped evidence belongs only in a complete scoped edition")
    grouped = defaultdict(list)
    for record in data["records"]:
        bucket = hashlib.sha256(record["package"].encode("ascii")).hexdigest()[:2]
        grouped[bucket].append(encode(record)[:-1])
    manifest = {"schema": edition_schema, "revision": revision, "sourceSha256": hashlib.sha256(raw).hexdigest(),
                "recordCount": len(data["records"]), "buckets": {}}
    blobs, total = {}, 0
    empty = encode({"schema": record_schema, "records": []})
    prefix, suffix = empty.split(b"[]")
    for bucket in sorted(grouped):
        pieces, current, size = [], [], len(empty)
        for record in sorted(grouped[bucket]):
            single_size = len(empty) + len(record)
            if single_size > max_shard_bytes:
                raise ValueError("One record exceeds the per-shard limit")
            if current and size + 1 + len(record) > max_shard_bytes:
                pieces.append(current)
                current, size = [], len(empty)
            size += len(record) + bool(current)
            current.append(record)
        pieces.append(current)
        descriptors = []
        for rows in pieces:
            blob = prefix + b"[" + b",".join(rows) + b"]" + suffix
            total += len(blob)
            if total > MAX_TOTAL or len(blobs) >= MAX_SHARDS:
                raise ValueError("Edition exceeds signed reader shard count or download budget")
            sha = hashlib.sha256(blob).hexdigest()
            rel = f"shards/{bucket}/{sha}.json"
            blobs[rel] = blob
            descriptors.append({"path": rel, "sha256": sha, "bytes": len(blob), "records": len(rows)})
        manifest["buckets"][bucket] = descriptors
    raw_manifest = encode(manifest)
    if len(raw_manifest) > MAX_MANIFEST:
        raise ValueError("Edition exceeds signed reader index budget")
    if trusted_commit is not None:
        verifier = _TrustedFixtureVerifier(trusted_commit)
        for row in data["records"]:
            verifier.verify(row)
    destination = Path(destination)
    for rel, blob in blobs.items():
        file = destination / rel
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(blob)
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "index.json").write_bytes(raw_manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trusted_v2_corpus", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--revision", type=int, required=True)
    parser.add_argument("--trusted-commit", required=True)
    args = parser.parse_args()
    manifest = write_shards(args.trusted_v2_corpus.read_bytes(), args.destination,
                            revision=args.revision, trusted_commit=args.trusted_commit)
    print(json.dumps({"revision": manifest["revision"], "records": manifest["recordCount"],
                      "shards": sum(map(len, manifest["buckets"].values()))}, sort_keys=True))


if __name__ == "__main__":
    main()
