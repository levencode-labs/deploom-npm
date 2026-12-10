"""Linux source CLI, real isolated second-wave wheel, local profiles, optional public v3."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

WHEEL = "28f1459869a32c5d44c9683fda61db8bc66d9112b2f0bd75340f7f522a69be47"
CORE = "d9f6e149994c9587fe4c375d9e801008bf93e69d"
SKILL = "8d83db8e60c7cb84f4d9a9be4d57054d6383886cfb3aa886fc9eb457435c405c"
QUERY = ['--package','@testing-library/jest-dom','--from-version','5.11.6','--to-version','6.9.1','--manager','npm']


def check(cli, site, work, revision):
    folder = work / 'DepLoom/public'
    versions = folder / 'versions'
    versions.mkdir(parents=True)
    pkg = json.loads((cli/'package.json').read_bytes())['version']
    for label in ('0.0.0-review.1',pkg):
        (versions/label).symlink_to(Path(sys.prefix), target_is_directory=True)
    for name, label in [('codex','0.0.0-review.1'),('opencode',pkg),('claude','0.0.0-review.1')]:
        profile = folder/'clients'/name
        profile.mkdir(parents=True)
        (profile/'active.json').write_text(json.dumps({'version':label}))
    env = {'PATH':os.environ['PATH'], 'XDG_DATA_HOME':str(work),'DEPLOOM_MCP_LOCAL_CACHE_ONLY':'1'}
    if revision:
        from deploom_mcp import shared_records_v3 as v3
        assert v3.refresh(folder/'cache/records'), 'Explicit installed public v3 refresh failed'
    def state():
        return {str(path):hashlib.sha256(path.read_bytes()).hexdigest()
                for path in folder.rglob('*') if path.is_file()}
    before = state()
    rows = []
    for client in ('codex','claude','opencode'):
        args = ['node', str(cli/'bin/deploom.cjs'),'diagnose','--client',client,*QUERY]
        run = subprocess.run([*args,'--json'], env=env, cwd=work, text=True, capture_output=True, timeout=45)
        report = json.loads(run.stdout)
        rt = report['runtime']
        assert rt['installedWheel'] and rt['mcpVersion']=='0.2.36' and rt['coreRevision']==CORE
        assert rt['skill']['bundleSha256']==SKILL and rt['sourceIdentity']['archiveSha256']==WHEEL
        query = report['knowledgeQuery']['diagnosis']['code']
        verdict = report['sources']['knowledgeV3']
        if client=='opencode':
            assert run.returncode == 2 and rt['status']=='INCOMPATIBLE'
            assert 'CLI_MCP_WHEEL_DIGEST_MISMATCH' in rt['reasons']
        else:
            assert run.returncode == 1 and rt['status']=='READY'  # OSV is deliberately absent.
            assert query == ('MATCH_FOUND' if revision else 'MISSING_DATA'), query
            if revision:
                assert verdict['revision'] == revision and verdict['records']==1551
                assert verdict['dimensions']['freshness']=='FRESH' and verdict['dimensions']['signature']=='VERIFIED'
        view = subprocess.run(['node',str(Path(__file__).with_name('diagnostic_projection.cjs').resolve()),
                              str(cli),str(site)],input=run.stdout,text=True,check=True,capture_output=True,timeout=15)
        text = subprocess.run(args, env=env, cwd=work, text=True, capture_output=True, timeout=45)
        assert text.returncode==run.returncode and query in text.stdout
        assert verdict['diagnosis']['explanation'] in text.stdout
        rows.append(dict(profile=client,exitCode=run.returncode,status=report['status'],runtime=rt['status'],
                         reasons=rt['reasons'],pins=rt['expectedPins'],query=query,
                         edition=verdict.get('revision'),dimensions=verdict['dimensions'],view=json.loads(view.stdout)))
    assert before == state()
    return dict(scope='LOCAL_CANDIDATE_WHEEL_WITH_SOURCE_CLI_AND_SYNTHETIC_PROFILES',observations=rows,
                wheelSha256=WHEEL,core=CORE,skillSha256=SKILL,cli=pkg,publicV3=revision,
                clientActivation='NOT_CHECKED',cacheMutations=0,status='PASS')


if __name__ == '__main__':
    if not __debug__ or not sys.flags.isolated or sys.platform != 'linux':
        raise SystemExit('Use Linux and the candidate Python 3.13 -I -B with assertions')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cli',type=Path)
    parser.add_argument('playground',type=Path)
    parser.add_argument('--public-revision',type=int)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(check(args.cli.resolve(),args.playground.resolve(),Path(tmp),args.public_revision),indent=2))
