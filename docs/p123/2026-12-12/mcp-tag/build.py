import hashlib
from pathlib import Path
import zipfile

dest = Path("DepLoom-Tag-mcp-0.2.36.zip")
source = Path("__main__.py").read_bytes()
compile(source, "__main__.py", "exec")
with zipfile.ZipFile(dest, "w") as f:
    info = zipfile.ZipInfo("__main__.py", date_time=(2026,12,12,0,0,0))
    info.external_attr = 0o100644 << 16
    f.writestr(info, source, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
with zipfile.ZipFile(dest) as f:
    assert f.testzip() is None
    assert f.namelist() == ["__main__.py"]
    assert f.read("__main__.py") == source
for path in [dest, Path("__main__.py")]:
    print(hashlib.sha256(path.read_bytes()).hexdigest(), path, path.stat().st_size)
