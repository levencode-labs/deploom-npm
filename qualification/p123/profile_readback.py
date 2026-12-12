"""Linux source CLI, isolated second-wave wheel, synthetic profiles, optional public v3.

Keep the original candidate/old-lock negative control by default. For the released
MCP and source CLI 0.2.33, use Python 3.13 -I -B with --published-wave2. Only
--public-revision requests a fresh download into the disposable profile store.
"""
import argparse
import hashlib
from importlib.metadata import distribution
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

WHEEL = "28f1459869a32c5d44c9683fda61db8bc66d9112b2f0bd75340f7f522a69be47"
RELEASE_WHEEL = "762b090387d148fe5b3f547eeb940a642ed6a6a2a90348f727bab62695d31934"
RELEASE_URL = ("https://github.com/levencode-labs/deploom-mcp/releases/download/v0.2.36/"
               "deploom_mcp-0.2.36-py3-none-any.whl")
MCP = "435cd5be866336cc832aaa37163ba20cf8e58fff"
MANIFEST = "60c1eeafe442d93a90e9b8e698ae954e17fe135c997e3baa222aa6132dee7a08"
CORE_INVENTORY = "bbfc53fc9ae76486c574d8a4d359cb31777be285e4fadb30696ce1fd410088f8"
CORE = "d9f6e149994c9587fe4c375d9e801008bf93e69d"
SKILL = "8d83db8e60c7cb84f4d9a9be4d57054d6383886cfb3aa886fc9eb457435c405c"
QUERY = ['--package','@testing-library/jest-dom','--from-version','5.11.6','--to-version','6.9.1','--manager','npm']


def published_inputs(cli, pkg):
    """Bind the CLI and installer metadata to the reviewed wave-two release."""
    assert sys.version_info[:2] == (3, 13) and sys.flags.dont_write_bytecode
    assert pkg == '0.2.33'
    assert json.loads((cli/'ci/mcp-release.json').read_bytes()) == {
        'repository': 'levencode-labs/deploom-mcp', 'version': '0.2.36', 'tag': 'v0.2.36',
        'commit': MCP, 'coreRevision': CORE, 'url': RELEASE_URL, 'sha256': RELEASE_WHEEL}
    lines = (cli/'bin/posix-requirements.txt').read_text(encoding='utf-8').splitlines()
    assert [line for line in lines if line.lstrip().startswith('deploom-mcp')] == [
        f'deploom-mcp @ {RELEASE_URL} --hash=sha256:{RELEASE_WHEEL}']
    dist = distribution('deploom-mcp')
    origin = json.loads(dist.read_text('direct_url.json'))
    assert dist.version == '0.2.36' and origin['url'] == RELEASE_URL
    assert origin['archive_info']['hashes']['sha256'] == RELEASE_WHEEL


def published_report(report, client, pkg, revision):
    rt = report['runtime']
    selected = pkg if client == 'opencode' else '0.0.0-review.1'
    assert report['cli'] == {'version': pkg, 'source': 'RUNNING_NPM_CLI'}
    assert report['selection'] == {'client': client, 'version': selected, 'source': 'SELECTED_ACTIVE_PROFILE'}
    assert not rt['reasons'] and rt['installOrigin']['kind'] == 'OFFICIAL_RELEASE_URL'
    assert rt['sourceIdentity']['manifestSha256'] == MANIFEST
    assert rt['coreVersion'] == '0.1.23' and rt['coreInventorySha256'] == CORE_INVENTORY
    assert rt['skill']['contractVersion'] == '2.0.34' and rt['skill']['loadedByClient'] == 'NOT_OBSERVED'
    assert rt['coreIntegrity'] == rt['skill']['status'] == 'MATCHES_RELEASE_INVENTORY'
    if client == 'opencode':
        assert report['expectedRelease'] == {'source': 'PACKAGED_MCP_LOCK', 'mcpVersion': '0.2.36',
                                             'coreRevision': None, 'wheelSha256': RELEASE_WHEEL}
        assert rt['expectedPins'] == {'core': 'NOT_SUPPLIED', 'mcp': 'MATCH', 'wheel': 'MATCH'}
    else:
        assert report['expectedRelease']['source'] == 'NOT_AVAILABLE_FOR_SELECTED_PROFILE'
        assert rt['expectedPins'] == {'core': 'NOT_SUPPLIED', 'mcp': 'NOT_SUPPLIED'}
    assert report['status'] == ('PARTIAL' if revision else 'UNKNOWN')
    assert report['sources']['osv']['status'] == 'UNKNOWN'
    assert report['sources']['knowledgeV4']['status'] == 'NOT_CONFIGURED'
    if revision:
        verdict = report['sources']['knowledgeV3']
        assert verdict['status'] == 'READY' and verdict['dimensions']['publicationSignature'] == 'VERIFIED'
        assert verdict['dimensions']['completeness'] == 'COMPLETE'
        query = report['knowledgeQuery']
        assert query['snapshotSchema'] == 3 and query['snapshotSha256'] == verdict['sha256']
        assert query['matchingCount'] > 0


def check(cli, site, work, revision, *, published=False):
    folder = work / 'DepLoom/public'
    versions = folder / 'versions'
    versions.mkdir(parents=True)
    pkg = json.loads((cli/'package.json').read_bytes())['version']
    wheel = RELEASE_WHEEL if published else WHEEL
    if published:
        published_inputs(cli, pkg)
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
        assert rt['skill']['bundleSha256']==SKILL and rt['sourceIdentity']['archiveSha256']==wheel
        query = report['knowledgeQuery']['diagnosis']['code']
        verdict = report['sources']['knowledgeV3']
        if published:
            published_report(report, client, pkg, revision)
        if client=='opencode' and not published:
            assert run.returncode == 2 and rt['status']=='INCOMPATIBLE'
            assert 'CLI_MCP_WHEEL_DIGEST_MISMATCH' in rt['reasons']
        else:
            assert run.returncode == 1 and rt['status']=='READY'  # OSV is deliberately absent.
            assert query == ('MATCH_FOUND' if revision else 'MISSING_DATA'), query
            if revision:
                assert verdict['revision'] == revision and verdict['records']==1551
                assert verdict['dimensions']['freshness']=='FRESH' and verdict['dimensions']['signature']=='VERIFIED'
        view = subprocess.run(['node',str(Path(__file__).with_name('diagnostic_projection.cjs').resolve()),
                              str(cli),str(site)],input=run.stdout,text=True,check=True,capture_output=True,timeout=15,env=env)
        text = subprocess.run(args, env=env, cwd=work, text=True, capture_output=True, timeout=45)
        assert text.returncode==run.returncode and query in text.stdout
        assert verdict['diagnosis']['explanation'] in text.stdout
        rows.append(dict(profile=client,exitCode=run.returncode,status=report['status'],runtime=rt['status'],
                         reasons=rt['reasons'],pins=rt['expectedPins'],query=query,
                         edition=verdict.get('revision'),dimensions=verdict['dimensions'],view=json.loads(view.stdout)))
        if published:
            assert f"CLI {pkg}; selected runtime {report['selection']['version']} " in text.stdout
            assert 'MCP 0.2.36; Core 0.1.23; INSTALLED_WHEEL' in text.stdout and wheel in text.stdout
            rows[-1].update(selection=report['selection'], cliText='PASS', playgroundProjection='PASS',
                            osv=report['sources']['osv']['status'], v4=report['sources']['knowledgeV4']['status'],
                            indexSha256=verdict.get('sha256'), records=verdict.get('records'),
                            matches=report['knowledgeQuery']['matchingCount'])
    assert before == state()
    result = dict(scope='LOCAL_CANDIDATE_WHEEL_WITH_SOURCE_CLI_AND_SYNTHETIC_PROFILES',observations=rows,
                  wheelSha256=wheel,core=CORE,skillSha256=SKILL,cli=pkg,publicV3=revision,
                  clientActivation='NOT_CHECKED',cacheMutations=0,status='PASS')
    if published:
        result.update(scope='PUBLISHED_MCP_WHEEL_WITH_SOURCE_CLI_AND_SYNTHETIC_PROFILES',
                      mcp='0.2.36', mcpCommit=MCP, manifestSha256=MANIFEST, skill='2.0.34',
                      coreVersion='0.1.23', coreInventorySha256=CORE_INVENTORY,
                      playgroundModelSha256=hashlib.sha256((site/'docs/diagnostics-model.js').read_bytes()).hexdigest())
    return result


if __name__ == '__main__':
    if not __debug__ or not sys.flags.isolated or sys.platform != 'linux':
        raise SystemExit('Use Linux and the candidate Python 3.13 -I -B with assertions')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cli',type=Path)
    parser.add_argument('playground',type=Path)
    parser.add_argument('--public-revision',type=int)
    parser.add_argument('--published-wave2', action='store_true',
                        help='Require the published MCP 0.2.36 wheel and source CLI 0.2.33 locks')
    args=parser.parse_args()
    if args.public_revision is not None and args.public_revision < 1:
        parser.error('Expected a positive public revision')
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(check(args.cli.resolve(),args.playground.resolve(),Path(tmp),args.public_revision,
                               published=args.published_wave2),indent=2))
