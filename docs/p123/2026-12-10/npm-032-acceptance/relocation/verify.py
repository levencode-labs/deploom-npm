from pathlib import Path
import base64, csv, hashlib, json, sys
base = Path(sys.executable).parent.parent
site = base / 'lib/python3.13/site-packages'
root = Path(__file__).parent
prior = json.loads((root / 'before.json').read_bytes())
post = {n:hashlib.sha256((base/n).read_bytes()).hexdigest() for n in prior}
changed = [name for name in prior if prior[name] != post[name]]
assert len(changed) == 20,changed
count = 0
for name in changed:
    raw=(base/name).read_bytes()
    assert b'stage with spaces' not in raw and b'stage-' not in raw
    if name.startswith('bin/'):continue
    with (base/name).open(newline='') as fh:
        for n,d,s in csv.reader(fh):
            if not n.startswith('../../../bin/'):continue
            script=(site/n).read_bytes()
            assert d == 'sha256='+base64.urlsafe_b64encode(hashlib.sha256(script).digest()).decode().rstrip('='),n
            assert s==str(len(script))
            count+=1
assert count == 11
assert post['bin/deploom-workspace']==json.loads((root/'original.json').read_bytes())['bin/deploom-workspace']
print('Verified 11 scripts and 9 RECORDs. All other bin/*, CPython, pip, z3 unchanged.')
(root / 'after.json').write_text(json.dumps(post))
