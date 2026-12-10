"""Offline: pass an Actions archive, the local dist/ folder and optional user-path ZIPs."""
import argparse
import base64
import csv
import hashlib
import io
import json
from pathlib import Path
import tarfile
import zipfile

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def wheel(data):
    with zipfile.ZipFile(io.BytesIO(data)) as obj:
        require(len(obj.namelist()) == len(set(obj.namelist())), "Duplicate wheel members")
        files = {name: obj.read(name) for name in obj.namelist() if not name.endswith("/")}
        record, = [p for p in files if p.endswith(".dist-info/RECORD")]
        metadata = record[:-6] + "WHEEL"
        rows = list(csv.reader(io.StringIO(files[record].decode("utf-8"))))
        require(len(rows)==len(files) and {row[0] for row in rows} == files.keys(), "RECORD inventory")
        for name,checksum,size in rows:
            if name == record:
                require(not checksum and not size,"RECORD self reference")
                continue
            expect = base64.urlsafe_b64encode(hashlib.sha256(files[name]).digest()).rstrip(b"=").decode()
            require(checksum == "sha256="+expect and size == str(len(files[name])), name)
        generator, = [line for line in files[metadata].decode().splitlines() if line.startswith("Generator: ")]
        return files, generator, {record,metadata}

def source(data):
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        members = [m for m in archive if not m.isdir()]
        require(all(m.isfile() for m in members), "Unexpected sdist entry")
        files = {m.name:archive.extractfile(m).read() for m in members}
        require(len(members) == len(files),"Duplicate sdist member")
        return files, None, set()

def compare(archive, local, receipts):
    raw = archive.read_bytes()
    require(digest(raw)=="a293d7cf62de30d9eebd96b6a02e734bfdc2f7865622417164effde6f50fa17c","Actions archive")
    out = dict(source="4369b4b09c4bf62b356168846695654cfa73d0a5",scope="NONPUBLISHING_CANDIDATE_COMPARISON",
               artifact=16388850741,artifactSha256=digest(raw),distributions={},receipts=[])
    with zipfile.ZipFile(io.BytesIO(raw)) as obj:
        require(len(obj.namelist())==2, "Unexpected distribution inventory")
        for name in sorted(obj.namelist()):
            parse = wheel if name.endswith(".whl") else source
            a = (local/name).read_bytes()
            b = obj.read(name)
            left,gen1,meta1 = parse(a)
            right,gen2,meta2 = parse(b)
            require(left.keys()==right.keys() and meta1==meta2, "File name mismatch")
            diff = sorted(k for k in left if left[k]!=right[k])
            require(set(diff) <= meta1, "Different payload: "+str(diff))
            out["distributions"][name] = dict(
                local=dict(sha256=digest(a),bytes=len(a),generator=gen1),
                actions=dict(sha256=digest(b),bytes=len(b),generator=gen2),
                files=len(left),identical=len(left)-len(diff),different=diff)
            if parse == wheel:
                modules = right
    for item in receipts:
        with zipfile.ZipFile(item) as obj:
            r=json.loads(obj.read("stage-c-installed-user-path.json"))
            require(r["status"]=="PASS" and r["runtime"]["origin"]=="INSTALLED_WHEEL"
                    and r["runtime"]["version"]=="0.2.36" and r["localStateUnchanged"]
                    and not r["productionReleaseAcceptance"] and not r["productionSignatureAcceptance"], "Scope")
            hashes=r["runtime"]["moduleSha256"]
            for mod,sha in hashes.items():
                path=mod.replace(".","/")
                require(digest(modules.get(path+".py",modules.get(path+"/__init__.py",b"")))==sha,mod)
            out["receipts"].append(dict(artifact=int(item.stem),sha256=digest(item.read_bytes()),
                                        bytes=item.stat().st_size,status=r["status"],moduleSha256=hashes))
    return out

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("local",type=Path)
    p.add_argument("receipts",type=Path,nargs="*")
    args=p.parse_args()
    print(json.dumps(compare(args.archive,args.local,sorted(args.receipts)),indent=2))
