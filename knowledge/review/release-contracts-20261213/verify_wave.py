"""Exercise the installed reader and native candidate signers on a disposable test trust root.

This program cannot publish. The main-only fixture trust policy and publisher
key remain unchanged. Only the added fixture endpoints need online checks here.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, NoEncryption
from deploom_mcp import shared_records_v2 as v2, shared_records_v3 as v3, shared_records_v4 as v4

sys.path[:0] = ["ci","cache"]
from installed_release_guard import check_installed
from verify_typed_edition import verify
from shards_v2 import write_shards, _TrustedFixtureVerifier, public_version
from shards_v4 import typed_from_reviewed
from evidence_scopes import annotate_corpus
from coverage_map import metrics


def require(ok, why):
    if not ok:
        raise ValueError(why)


def node(*args, secret=None):
    env = {k:v for k,v in os.environ.items() if k != "DEPLOOM_RECORDS_SIGNING_KEY"}
    if secret:
        env["DEPLOOM_RECORDS_SIGNING_KEY"] = secret
    subprocess.run(["node", *args], check=True, env=env, timeout=30)


def confirm(pair):
    for attempt in range(4):
        try:
            return public_version(*pair)
        except OSError:
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision",required=True,type=int,choices=(114,115))
    parser.add_argument("--source",required=True)
    parser.add_argument("--v2-sha256",required=True)
    parser.add_argument("--input",required=True,type=Path)
    parser.add_argument("--site",required=True,type=Path)
    args=parser.parse_args()
    identity=check_installed("ci/mcp-release.json")
    folder=args.input/"knowledge"
    data=(folder/"v2/records.json").read_bytes()
    trusted=json.loads((folder/"coverage-inputs.json").read_bytes())["trustedCommit"]
    subprocess.run(["git","merge-base","--is-ancestor",trusted,"HEAD"],check=True)
    require(trusted==args.source and len(trusted)==40,"unexpected evidence commit")
    require(sha256(data).hexdigest()==args.v2_sha256,"candidate identity")
    base=subprocess.check_output(["git","show","9cc451b49adde7c8215706af2e7a18b41f6c9df0:knowledge/v2/records.json"],timeout=45)
    require(sha256(base).hexdigest()=="b04f397161ef1a1832a97ed715fd498d8d44d92ad4aca6da95d6fc0819f504a3","wrong r111 parent")
    old=json.loads(base)["records"]
    rows=json.loads(data)["records"]
    require(rows[:len(old)]==old and (len(rows)==1618 if args.revision==114 else len(rows)>1618),"unexpected baseline or count")
    added=rows[len(old):]
    require(all(r["id"].startswith(("receiver13-","release13-")) for r in added),"wrong wave")
    endpoints=sorted({(r["package"],r["evidence"]["claim"][k]) for r in added for k in ("from","to")})
    with ThreadPoolExecutor(max_workers=6) as pool:
        require(all(pool.map(confirm, endpoints)), "release mismatch")
    verifier=_TrustedFixtureVerifier(trusted)
    for row in added:
        require(verifier.verify(row), "unverified evidence")
    scoped=annotate_corpus(data,(folder/"v3/evidence-scopes.json").read_bytes(),trusted_commit=trusted)
    typed=typed_from_reviewed(scoped,(folder/"v4/predicates.json").read_bytes())
    site=args.site.resolve()
    site.mkdir(parents=True, exist_ok=False)
    key=Ed25519PrivateKey.generate()
    secret=base64.b64encode(key.private_bytes(Encoding.DER,PrivateFormat.PKCS8,NoEncryption())).decode()
    pin=site/"test-public.hex"
    pin.write_text(key.public_key().public_bytes_raw().hex()+"\n")
    require(pin.read_bytes().strip()!=v2.public_key_file.read_bytes().strip(),"same trust domain")
    # Local monotonically greater sequence for an isolated database, never a release assignment.
    rev=args.revision
    report={"scope":"ISOLATED_TEST_SIGNATURE_ONLY","runtime":identity,"source":trusted,
            "publicVersionsChecked":len(endpoints),"ephemeralPublicKey":pin.read_text().strip(),
            "editions":{},"metrics":metrics(json.loads(scoped)["records"])}
    now=str(int(time.time()))
    with TemporaryDirectory() as td, patch.object(v2,"public_key_file",pin):
        for reader,raw in ((v2,data),(v3,scoped),(v4,typed)):
            name=f"v{reader.SCHEMA}"
            dest=site/name
            index=write_shards(raw,dest,revision=rev,edition_schema=reader.SCHEMA)
            idx,sig,age=dest/"index.json",dest/"index.sig",dest/"freshness.json"
            node("cache/sign-shards-"+name+".cjs",idx,sig,pin,secret=secret)
            node("cache/knowledge-freshness.cjs","prepare",idx,age,now)
            node("cache/knowledge-freshness.cjs","sign",idx,age,dest/"freshness.sig",pin,secret=secret)
            def read(path,limit):
                file=dest/path
                require(file.resolve().is_relative_to(dest) and file.stat().st_size<=limit,"bad shard")
                return file.read_bytes()
            require(reader.refresh_from_mirror(Path(td)/"known",read),"mirror import")
            decoded=reader.verified_index(idx.read_bytes(),sig.read_bytes())
            require(index==decoded and index["sourceSha256"]==sha256(raw).hexdigest(),"source mismatch")
            signed=[r for bucket,ds in index["buckets"].items() for d in ds
                    for r in reader.verified_shard(read(d["path"],d["bytes"]),d,bucket)]
            def ordered(items):
                return sorted(items,key=lambda r:r["id"])
            require(ordered(signed)==ordered(json.loads(raw)["records"]),"shard drift")
            require(not reader.refresh_from_mirror(Path(td)/"damaged",lambda path,n:
                    bytes(64) if path=="index.sig" else read(path,n)),"accepted damaged signature")
            report["editions"][name]=dict(sourceSha256=index["sourceSha256"],indexSha256=sha256(idx.read_bytes()).hexdigest(),
                records=len(signed),shards=sum(map(len,index["buckets"].values())),tamperRejected=True)
        report["installedV4"]=verify(Path(td)/"installed",typed,rev,site)
    for reader in (v2,v3,v4):
        folder=site/f"v{reader.SCHEMA}"
        try:
            reader.verified_index((folder/"index.json").read_bytes(),(folder/"index.sig").read_bytes())
        except v2.ERRORS:
            continue
        raise ValueError("production public key accepted test signature")
    report["productionKeyRefusedTestSignature"]=True
    (site/"preview.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(json.dumps(report["installedV4"]))


if __name__=="__main__":
    main()
