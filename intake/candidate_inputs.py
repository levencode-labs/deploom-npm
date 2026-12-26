"""Inspect public release bytes offline. Only fixed package paths are opened."""
import base64
import hashlib
import io
import json
import re
import tarfile
import zlib
from datetime import datetime

PACKAGES = ("eslint", "react", "react-dom", "stylelint", "typescript", "vite", "webpack")
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}")
HASH = re.compile(r"[0-9a-f]{64}")
FIELDS = ("engines", "peerDependencies", "peerDependenciesMeta")
MAX_MANIFEST = 512_000
FETCH_ERRORS = {"CONTENT_ENCODING", "SIZE_LIMIT", "TIMEOUT", "INCOMPLETE_RESPONSE", "NETWORK",
                "INVALID_PACKUMENT", "INVALID_LATEST", "NO_PREVIOUS_MAJOR", "RELEASE_IDENTITY",
                "TARBALL_URL", "INVALID_SRI", "SRI_MISMATCH"}


class InvalidInput(ValueError):
    """Only these locally generated reason codes can appear in the report."""


def require(condition, reason):
    if not condition:
        raise InvalidInput(reason)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def parse(raw):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "DUPLICATE_KEY")
        return obj

    def invalid(_):
        raise ValueError("INVALID_NUMBER")

    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid)
    require(isinstance(obj, dict), "NOT_OBJECT")
    return obj


def read(path, limit):
    require(not path.is_symlink() and path.is_file() and path.stat().st_size <= limit, "INPUT_SIZE_OR_PATH")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    require(0 < len(raw) <= limit, "INPUT_SIZE_OR_PATH")
    return raw


def check_sri(value):
    require(isinstance(value, str) and re.fullmatch(r"sha512-[A-Za-z0-9+/]{85}[AQgw]==", value), "INVALID_SRI")


def manifest(raw, sri):
    check_sri(sri)
    require("sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode() == sri, "SRI_MISMATCH")
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    data = decoder.decompress(raw, 100_000_001)
    require(decoder.eof and not decoder.unused_data and len(data) <= 100_000_000, "ARCHIVE_LIMIT_OR_TRUNCATION")
    result = None
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:", errorlevel=2) as archive:
        for i, member in enumerate(archive):
            require(i < 20_000 and 0 <= member.size <= len(data) - member.offset_data, "ARCHIVE_BOUNDS")
            require((member.isdir() or member.isreg()) and member.sparse is None and
                    (member.name.startswith("package/") or (member.isdir() and member.name == "package")) and "\\" not in member.name and
                    not set(member.name.split("/")) & {"", ".", ".."}, "UNSAFE_MEMBER")
            if member.name == "package/package.json":
                require(result is None and member.isreg() and member.size <= MAX_MANIFEST, "AMBIGUOUS_MANIFEST")
                result = parse(archive.extractfile(member).read(MAX_MANIFEST + 1))
        require(data[archive.offset:archive.offset + 1024] == bytes(1024)
                and not data[archive.offset:].strip(b"\0"), "ARCHIVE_TRAILER")
    require(result is not None, "MISSING_MANIFEST")
    return result


def release(root, metadata, name, version, side, fetched):
    dist = metadata["versions"][version]
    url = f"https://registry.npmjs.org/{name}/-/{name}-{version}.tgz"
    require(dist["dist"]["tarball"] == url, "SOURCE_MISMATCH")
    sri = dist["dist"]["integrity"]
    published = metadata["time"][version]
    require(isinstance(published, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}(?:\.[0-9]{1,6})?Z", published)
            and datetime.fromisoformat(published).timestamp() <= fetched + 300, "INVALID_RELEASE_DATE")
    package = manifest(read(root / (side + ".tgz"), 16_000_000), sri)
    for row in (dist, package):
        require((row["name"], row["version"]) == (name, version), "IDENTITY_MISMATCH")
    fields = {k: package[k] for k in FIELDS if k in package}
    require(canonical(fields) == canonical({k: dist[k] for k in FIELDS if k in dist}), "METADATA_MISMATCH")
    return {"version": version, "published": published, "sri": sri,
            "manifestSha256": digest(package), "fields": fields}


def get_pair(root, name, pair, fetched):
    require(name in PACKAGES and set(pair) == {"from", "to"}, "BAD_PAIR")
    before, after = pair["from"], pair["to"]
    require(VERSION.fullmatch(before) and VERSION.fullmatch(after), "BAD_PAIR")
    folder = root / name
    require(not folder.is_symlink() and folder.resolve() == root.resolve() / name, "UNSAFE_SOURCE")
    metadata = parse(read(folder / "packument.json", 32_000_000))
    require(metadata["name"] == name and metadata["dist-tags"]["latest"] == after, "UNEXPECTED_TARGET")
    previous = int(after.split(".")[0]) - 1
    versions = [v for v in metadata["versions"] if VERSION.fullmatch(v) and int(v.split(".")[0]) == previous]
    require(versions and max(versions, key=lambda v: tuple(map(int, v.split(".")))) == before, "UNEXPECTED_BASE")
    return (release(folder, metadata, name, before, "before", fetched),
            release(folder, metadata, name, after, "after", fetched))


def load(root, now):
    index = parse(read(root / "index.json", 8192))
    require(set(index) == {"schema", "fetchedAt", "packages"} and type(index["schema"]) is int
            and index["schema"] == 1 and isinstance(index["packages"], dict)
            and set(index["packages"]) == set(PACKAGES), "INVALID_INDEX")
    fetched = index["fetchedAt"]
    require(type(fetched) is int and 0 <= now - fetched <= 86_400, "STALE_OR_FUTURE_FETCH")
    pairs, errors = {}, {}
    for name in PACKAGES:
        pair = index["packages"][name]
        if isinstance(pair, dict) and set(pair) == {"error"}:
            code = pair["error"]
            known = isinstance(code, str) and (code in FETCH_ERRORS or re.fullmatch(r"HTTP_[1-5][0-9]{2}", code))
            errors[name] = code if known else "FETCH_FAILED"
            continue
        try:
            pairs[name] = get_pair(root, name, pair, fetched)
        except (KeyError, OSError, TypeError, ValueError, IndexError, AttributeError,
                tarfile.TarError, zlib.error, RecursionError, OverflowError) as err:
            errors[name] = str(err) if isinstance(err, InvalidInput) else "INVALID_SOURCE"
    return pairs, errors
