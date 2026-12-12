"""Build the portable runtime in sorted order without host-specific tar/gzip headers."""
import gzip
from pathlib import Path
import sys
import tarfile


def normalize(member):
    member.mtime = member.uid = member.gid = 0
    member.uname = member.gname = ""
    return member


def pack(runtime, destination):
    with destination.open("xb") as output:
        with gzip.GzipFile(filename="", mode="wb", fileobj=output, compresslevel=6, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w|", dereference=False) as archive:
                archive.add(runtime, arcname=".", filter=normalize)


if __name__ == "__main__":
    pack(Path(sys.argv[1]), Path(sys.argv[2]))
