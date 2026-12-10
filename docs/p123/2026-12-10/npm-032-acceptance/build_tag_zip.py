"""Build a single-use handoff from reviewed source and one accepted commit."""
import argparse
import json
from pathlib import Path
import subprocess
import zipfile
import re
from hashlib import sha256

args = argparse.ArgumentParser()
args.add_argument('checkout', type=Path)
args.add_argument('commit')
args.add_argument('output', type=Path)
a = args.parse_args()
assert re.fullmatch('[0-9a-f]{40}', a.commit)
def git(*args):
    return subprocess.check_output(['git','-C',str(a.checkout),*args])
def raw(name):
    return git('show', a.commit+':'+name)
pkg = json.loads(raw("package.json"))
assert (pkg["name"],pkg["version"]) == ('@levencode/deploom','0.2.32')
lock = json.loads(raw('ci/mcp-release.json'))
assert lock == dict(repository='levencode-labs/deploom-mcp', tag='v0.2.35', version='0.2.35',
                    url='https://github.com/levencode-labs/deploom-mcp/releases/download/v0.2.35/deploom_mcp-0.2.35-py3-none-any.whl',
                    commit='3cca15d1aa968464182fdd6efa172796eb92e873',
                    coreRevision='c82cc9ff459960f8e814516ef90a262243df32d6',
                    sha256='b5f0d55a716e61e16b9a765f28ee52f32c54cf882abb4cc97e1a42e50c947269')
s = raw("qualification/p123/tag_wave1.py").decode()
header = '''"""Check the single reviewed npm 0.2.32 commit and publish only its annotated tag with --push."""
import argparse
import json
import os
import re
import subprocess

'''
s = header + s[s.index('def git('):]
s = s.replace("    parser.add_argument('component', choices=('core', 'mcp'))\n","")
s = s[:s.index('    version, sha, _ =')] + f'''    version, sha = '0.2.32', '{a.commit}'
    repo = 'levencode-labs/deploom-npm'
    tag = 'npm-v' + version
''' + s[s.index("    ref = 'refs/tags/"):]
s = s[:s.index("    metadata = tomllib")] + f'''    metadata = json.loads(git('show', sha + ':package.json'))
    require(metadata['name'] == '@levencode/deploom' and metadata['version'] == version,
            'Unexpected npm package or version')
    lock = json.loads(git('show', sha + ':ci/mcp-release.json'))
    require(lock == {lock!r}, 'Windows release lock mismatch')
    pins = [p for p in git('show', sha + ':bin/posix-requirements.txt').splitlines()
            if re.match(r'\\s*deploom[-_.]+mcp\\b', p, re.I)]
    require(pins == ['deploom-mcp @ ' + lock['url'] + ' --hash=sha256:' + lock['sha256']],
            'POSIX release lock mismatch')
''' + s[s.index("    def remote():"):]
s = s.replace('check Component release','check Publish verified npm package').replace("['git', '-c', 'push.followTags=false', 'push', 'origin'", "['git', '-c', 'push.followTags=false', '-c', 'remote.origin.mirror=false', 'push', '--no-recurse-submodules', 'origin'")
s = s.replace('    if args.repo:',"    os.environ['GIT_NO_REPLACE_OBJECTS'] = '1'\n    if args.repo:")
s = s.replace('ArgumentParser(description=__doc__)', 'ArgumentParser(description=__doc__, allow_abbrev=False)')
compile(s, '__main__.py', 'exec')
with zipfile.ZipFile(a.output,'w') as out:
    out.writestr(zipfile.ZipInfo('__main__.py'),s.encode())
print(a.output, sha256(a.output.read_bytes()).hexdigest())
