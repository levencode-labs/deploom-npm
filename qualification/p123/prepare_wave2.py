"""Prepare a separate npm 0.2.33 native qualification from verified release receipts.

Use the reviewed wave2 read_components.py and read_npm.py before changing
any delivery inputs. Run from the checkout on Python 3.11 or newer.

    python -B qualification/p123/read_components.py --channel wave2 > ../components.json
    python -B qualification/p123/read_npm.py --commit bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8 > ../npm.json
    python -B qualification/p123/prepare_wave2.py --npm-readback ../npm.json --mcp-readback ../components.json

Omitting --output runs the checks in a temporary directory. Add --output
../review-033 to retain the six proposed files in a new directory for review.
Exit 2 means a public prerequisite is unavailable. Exit 1 indicates a mismatch.
The independent npm readback verifies provenance. This helper rechecks the public
identities and runs staging tests. It never modifies the checkout, changes the
installed runtime allowlist, runs native qualification, or publishes anything.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

import read_components as public

ROOT = Path(__file__).resolve().parents[2]
# The accepted .32 main commit has exactly the reviewed 7b4aca1 source tree.
NPM_COMMIT = 'bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8'
NPM_TREE = '6d9ef661f8dd6b1d9aa639805832c845a3517646'
CORE = 'd9f6e149994c9587fe4c375d9e801008bf93e69d'
MCP = '435cd5be866336cc832aaa37163ba20cf8e58fff'
SOURCE = 'b2801564794a873c117dab9d6c9b59671628a2e0447f38298e3182c6fc37176a'
MANIFEST = '60c1eeafe442d93a90e9b8e698ae954e17fe135c997e3baa222aa6132dee7a08'
BUNDLE = 'bbfc53fc9ae76486c574d8a4d359cb31777be285e4fadb30696ce1fd410088f8'
SKILL = '8d83db8e60c7cb84f4d9a9be4d57054d6383886cfb3aa886fc9eb457435c405c'
REPO = 'levencode-labs/deploom-npm'
COMPONENT = 'levencode-labs/deploom-mcp'
WHEEL = 'deploom_mcp-0.2.36-py3-none-any.whl'
TARGETS = ('win32-x64', 'linux-x64', 'linux-arm64', 'darwin-arm64')
OLD = 'qualification/postmerge-cli'
NEW = OLD + '-wave2'
FLOW = '.github/workflows/postmerge-cli-qualification.yml'
WINDOWS = '.github/workflows/windows-package.yml'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def exact(row, **expected):
    require(isinstance(row, dict), 'Expected a JSON object')
    for key, value in expected.items():
        require(type(row.get(key)) is type(value) and row[key] == value, 'Identity mismatch: ' + key)


# Hash the seven templates themselves so shallow clones work without fetching git objects.
TEMPLATES = {
    'ci/mcp-release.json': 'b77c12f59bdbf770d646ef669e7f65dcfd877ea2e2011ac19b92a49cdd85c520',
    OLD + '/stage.py': 'a3a593b2ea1b9e0d5119fbc3ea939f6a1aba45fb1e369a85428c3440c8d37da4',
    OLD + '/aggregate.py': '6ae391425196cc6239c41d7b42f61cad06d2eecec907d49b163c43efd4e0e79b',
    OLD + '/installed.py': '62056d8f00190f0ba2f7f192a379cd50f45022e760edf91f1e2e3c7372e79aee',
    OLD + '/test_stage.py': 'ff63f66a7d9668af889d404becbed43ca69526b27374d20344416830651b13c5',
    WINDOWS: '9ee3bbbb0160d06ea35afc913717bac7ff33349b502ee8259ac679f26042dbc3',
    FLOW: '472d6372d6f96ec8a164c51f2c2e738709a64907a916cbcb46b242ae740e19f5',
}


def original(path):
    raw = (ROOT / path).read_bytes().replace(b'\r\n', b'\n')
    require(public.sha(raw) == TEMPLATES[path], 'Review changed qualification source before generating: ' + path)
    return raw.decode()


def run_id(url, repo):
    match = re.fullmatch(r'https://github\.com/' + re.escape(repo) + r'/actions/runs/([1-9][0-9]{0,18})', url)
    require(match, 'Invalid workflow run')
    return int(match[1])


def previous(data, commit):
    require(commit == NPM_COMMIT, 'Expected the accepted npm main SHA')
    exact(data, schema=1, scope='PUBLIC_NPM_READBACK_ONLY', status='PASS',
          repository=REPO, name='@levencode/deploom', version='0.2.32', tag='npm-v0.2.32',
          commit=commit, provenanceVerified=True, hostImmutable=True, releaseOnMain=True,
          release=f'https://github.com/{REPO}/releases/tag/npm-v0.2.32',
          registryTarball='https://registry.npmjs.org/@levencode/deploom/-/deploom-0.2.32.tgz',
          coreVersion='0.1.23', embeddedManifestSha256=public.MCP['wave1'][1],
          skillBundleSha256='b0b7736e705ce670728e7c1718f961d56f53b4750a420bc5132c4681df10b250')
    require(type(data['releaseId']) is int and data['releaseId'] > 0
            and re.fullmatch('[a-f0-9]{64}', data['trustedRootSha256']), 'Incomplete npm provenance')
    require(re.fullmatch('[0-9a-f]{40}', data['tagObject']), 'Invalid npm tag object')
    run_id(data['run'], REPO)
    exact(data['distTags'], latest='0.2.32')
    old = public.parse(original('ci/mcp-release.json'))
    require(data['mcp'] == old, 'npm 0.2.32 must contain the published 0.2.35 release')
    archives = data['archives']
    require(set(archives) == set(TARGETS), 'Four published npm archives required')
    for target, row in archives.items():
        name = 'levencode-deploom' if target == 'win32-x64' else 'deploom-' + target
        exact(row, name=name + '-0.2.32.tgz', files=310)
        require(type(row['bytes']) is int and row['bytes'] > 0 and re.fullmatch('[0-9a-f]{64}', row['sha256']),
                'Invalid npm archive identity')
        require(re.fullmatch(r'sha512-[a-zA-Z0-9+/]{86}==', row['integrity'])
                and len(base64.b64decode(row['integrity'][7:], validate=True)) == 64,
                'Invalid npm integrity')
    require(data['integrity'] == archives['win32-x64']['integrity']
            and data['registrySha256'] == archives['win32-x64']['sha256'], 'Registry and Windows bytes differ')
    return {row['name']: row['sha256'] for row in archives.values()}


def component(data):
    exact(data, schema=1, scope='PUBLIC_COMPONENT_READBACK_ONLY', status='PASS', channel='wave2')
    rows = data['components']
    require(isinstance(rows, list) and len(rows) in (1, 2), 'Invalid component readback')
    for row in rows:
        exact(row, status='PASS')
        if row['package'] != 'deploom-mcp':
            exact(row, package='deploom-core', version='0.1.23', commit=CORE)
    mcp, = [r for r in rows if r['package'] == 'deploom-mcp']
    exact(mcp, repository=COMPONENT, version='0.2.36', tag='v0.2.36', commit=MCP,
          coreVersion='0.1.23', coreRevision=CORE, coreFiles=164, coreSha256=BUNDLE,
          skillContract='2.0.34', skillBundleSha256=SKILL, skillFiles=13,
          manifestSha256=MANIFEST, sourceInventorySha256=SOURCE, sourceFiles=304,
          release=f'https://github.com/{COMPONENT}/releases/tag/v0.2.36')
    require(re.fullmatch('[a-f0-9]{40}', mcp['tagObject']) and type(mcp['releaseId']) is int
            and mcp['releaseId'] > 0, 'Invalid MCP tag or release')
    require(set(mcp['mainCiRuns']) == {'ci.yml', 'audit.yml'}, 'MCP main checks missing')
    for url in [mcp['run'], *mcp['mainCiRuns'].values()]:
        run_id(url, COMPONENT)
    require(set(mcp['assets']) == {WHEEL, 'deploom_mcp-0.2.36.tar.gz', public.SUMS, public.EVIDENCE},
            'Missing MCP release assets')
    for name, asset in mcp['assets'].items():
        exact(asset, url=f'https://github.com/{COMPONENT}/releases/download/v0.2.36/{name}')
        require(re.fullmatch('sha256:[a-f0-9]{64}', asset['digest']) and type(asset['size']) is int
                and asset['size'] > 0, 'Invalid MCP asset identity')
    return mcp


def live(npm, mcp):
    # Receipts are input, never authority for a new distribution hash.
    # Recheck the public MCP assets, source payload, tag and workflows.
    targets = dict(core=public.TARGETS['wave1']['core'], mcp=('0.2.36', MCP, SOURCE))
    require(public.TARGETS.get('wave2') == targets and public.MCP.get('wave2') == (CORE, MANIFEST),
            'Reviewed wave2 read_components.py required')
    verified = public.check('mcp', 'wave2')
    if verified['status'] == 'BLOCKED':
        raise public.Blocked('MCP_LIVE_VERIFICATION_UNAVAILABLE')
    require(verified == mcp, 'MCP readback differs from public verification')
    # The independent npm verifier has checked attestations and all four files.
    # Bind its results again to immutable GitHub digests and current npm metadata.
    source = public.api(REPO, 'git/commits/' + NPM_COMMIT, 'NPM_SOURCE')
    exact(source, sha=NPM_COMMIT)
    exact(source['tree'], sha=NPM_TREE)
    tag = npm['tag']
    ref = public.api(REPO, 'git/ref/tags/' + tag, 'NPM_TAG')
    exact(ref, ref='refs/tags/' + tag)
    exact(ref['object'], type='tag', sha=npm['tagObject'])
    annotated = public.api(REPO, 'git/tags/' + npm['tagObject'], 'NPM_ANNOTATION')
    exact(annotated, tag=tag, sha=npm['tagObject'])
    exact(annotated['object'], type='commit', sha=npm['commit'])
    release = public.api(REPO, 'releases/tags/' + tag, 'NPM_RELEASE')
    exact(release, id=npm['releaseId'], immutable=True, draft=False, prerelease=False, tag_name=tag)
    assets = {a['name']: a for a in release['assets']}
    require(len(assets) == len(release['assets']) == 5, 'Expected upstream.json and four archives')
    upstream = public.get(f'https://github.com/{REPO}/releases/download/{tag}/upstream.json', 65536, 'UPSTREAM')
    require(public.sha(upstream) == npm['upstreamSha256'], 'Upstream digest differs')
    exact(assets['upstream.json'], digest='sha256:' + npm['upstreamSha256'], state='uploaded')
    contract = public.parse(upstream)
    exact(contract, repository=REPO, name=npm['name'], version=npm['version'], commit=npm['commit'],
          mcp=npm['mcp'], integrity=npm['integrity'])
    rows = [contract, *contract['platformArchives']]
    require(len(rows) == 4 and {r['platform'] for r in rows} == set(TARGETS), 'Upstream platforms differ')
    for item in rows:
        exact(npm['archives'][item['platform']], name=item['tarball'], bytes=item['bytes'],
              integrity=item['integrity'])
    for row in npm['archives'].values():
        exact(assets[row['name']], digest='sha256:' + row['sha256'], size=row['bytes'], state='uploaded')
    run = public.api(REPO, 'actions/runs/' + str(run_id(npm['run'], REPO)), 'NPM_PUBLISH')
    exact(run['repository'], full_name=REPO)
    exact(run, id=run_id(npm['run'], REPO), html_url=npm['run'],
          head_sha=npm['commit'], event='push', path='.github/workflows/publish-npm.yml',
          head_branch=tag, status='completed', conclusion='success')
    registry = public.parse(public.get('https://registry.npmjs.org/@levencode%2fdeploom',
                                       8 * public.MIB, 'NPM_REGISTRY'))
    exact(registry, name=npm['name'])
    exact(registry['dist-tags'], latest='0.2.32')
    exact(registry['versions']['0.2.32']['dist'], integrity=npm['integrity'], tarball=npm['registryTarball'])
    require('0.2.33' not in registry['versions'], 'npm 0.2.33 already exists')
    # The generated registry gate must still independently require an exact 404.


def section(text, start, stop):
    return text[text.index(start):text.index(stop, text.index(start) + len(start))]


def render(npm, mcp, archives):
    """Derive a release-only suite. The original CI and .32 suite remain executable."""
    source = original(OLD + '/stage.py')
    digest = mcp['assets'][WHEEL]['digest'].removeprefix('sha256:')
    run = run_id(mcp['run'], COMPONENT)
    stage = section(source, '"""', 'MCP_VERSION =').replace(
        'the exact MCP CI artifact or the separately published wheel', 'the published second-wave wheel')
    stage += f'''MCP_VERSION = "0.2.36"
MCP_HEAD = "{MCP}"
CORE_HEAD = "{CORE}"
WHEEL_NAME = "{WHEEL}"
RELEASE_WHEEL_SHA = "{digest}"
RELEASE_URL = "{mcp['assets'][WHEEL]['url']}"
RELEASE_RUN = {run}
CORE_CONTENT_SHA = "{BUNDLE}"
SKILL_SHA = "{SKILL}"
NPM_VERSION = "0.2.33"
PREVIOUS = "0.2.32"
PREVIOUS_INTEGRITY = "{npm['integrity']}"
PREVIOUS_ARCHIVES = {json.dumps(archives, sort_keys=True, indent=4)}
PREVIOUS_CORE = "{npm['mcp']['coreRevision']}"
PREVIOUS_WHEEL = "{npm['mcp']['sha256']}"
'''
    stage += section(source, 'NPM_URL = ', 'MCP_API = ') + '\n\n'
    stage += section(source, 'def charge(', '    if url in (')
    stage += section(source, '    with urlopen(request', '    encode(output, {"scope": "STAGING_ONLY"')
    stage += '''    if integrity != PREVIOUS_INTEGRITY or tags.get("latest") != PREVIOUS:
        raise ValueError("Previous published package or latest tag differs")
'''
    stage += section(source, '    encode(output, {"scope": "STAGING_ONLY"', 'def verify_artifact_metadata')
    stage += section(source, 'def wheel_identity', '    return {**common, "wheelSha256": WHEEL_SHA')
    stage += '''    raise ValueError("Wave two requires the published wheel")


'''
    stage += section(source, 'def verify_published_inputs', 'def extract(')
    stage += section(source, 'def stage(wheel', 'def stage_ci_candidate(').replace(
        'stage_ci_candidate(wheel, directory)', 'raise ValueError("Release lock required")')
    stage += section(source, 'def main():', '    commands.add_parser("artifact-metadata")')
    stage += section(source, '    commands.add_parser("registry")', '    unpack = commands.add_parser')
    stage += section(source, '    pack = commands.add_parser', '    if args.command == "artifact-metadata"').replace(
        'action="store_true"', 'action="store_true", required=True')
    stage += section(source, '    elif args.command == "registry"', '    elif args.command == "extract"').replace(
        'elif args.command == "registry"', 'if args.command == "registry"')
    stage += source[source.index('    elif args.command == "installed"'):]
    installed = original(OLD + '/installed.py').replace('PREVIOUS_MCP = "0.2.34"', 'PREVIOUS_MCP = "0.2.35"')
    installed = installed.replace('        PREVIOUS,\n', '        PREVIOUS, PREVIOUS_ARCHIVES, PREVIOUS_CORE, charge,\n')
    installed = installed.replace('    # Run the standard registered-server smoke', '''    if expected == PREVIOUS_MCP:
        same(seen[1], PREVIOUS_CORE, "previous installed Core")
    # Run the standard registered-server smoke''')
    installed = installed.replace('        old = install(previous,', '''        same(charge(previous), PREVIOUS_ARCHIVES[previous.name], "previous published archive")
        old = install(previous,''')
    tests = original(OLD + '/test_stage.py')
    release_tests = tests[:tests.index('    def test_artifact_')]
    release_tests += section(tests, '    def test_published_', '    def test_actions_').replace(
        'stage.WHEEL_SHA', 'stage.PREVIOUS_WHEEL')
    release_tests += section(tests, '    def test_installed_payload_is_', '    def test_workflow_token_')
    release_tests += section(tests, '    def test_registry_', '    def test_unbound_zip').replace(
        '0.2.32', '0.2.33').replace('0.2.31', '0.2.32').replace(
        '"sha512-" + "A" * 86 + "=="', 'stage.PREVIOUS_INTEGRITY')
    release_tests += '''
    def test_actions_and_previous_wheels_are_not_accepted(self):
        with self.assertRaises(ValueError):
            stage.wheel_identity(False)
        with patch.object(stage, "charge", return_value=stage.PREVIOUS_WHEEL):
            with self.assertRaisesRegex(ValueError, "wheel name or digest"):
                stage.verify_wheel(Path(stage.WHEEL_NAME), published=True)
'''
    workflow = original(FLOW).replace('Postmerge CLI offline qualification', 'Wave 2 CLI offline qualification')
    workflow = workflow.replace('postmerge-cli-qualification.yml', 'postmerge-cli-wave2.yml').replace(OLD, NEW)
    workflow = workflow.replace('0.2.32', '0.2.33').replace('0.2.31', '0.2.32').replace('0.2.35', '0.2.36')
    command = 'python3 -B -m unittest discover -s '
    workflow = workflow.replace(command + NEW, command + OLD + " -p 'test_*.py'\n          " + command + NEW)
    windows = original(WINDOWS).replace("$version -eq '0.2.32'", "$version -in @('0.2.32', '0.2.33')")
    windows = windows.replace(npm['mcp']['commit'], MCP)
    return {NEW + '/stage.py': stage, NEW + '/installed.py': installed,
            NEW + '/aggregate.py': original(OLD + '/aggregate.py'), NEW + '/test_stage.py': release_tests,
            '.github/workflows/postmerge-cli-wave2.yml': workflow, WINDOWS: windows}


def prepare(npm_path, mcp_path, commit, output):
    if not npm_path.is_file() or not mcp_path.is_file():
        raise public.Blocked('PUBLIC_RECEIPTS_REQUIRED')
    npm = public.parse(npm_path.read_bytes())
    result = public.parse(mcp_path.read_bytes())
    require(isinstance(npm, dict) and isinstance(result, dict), 'Malformed readback')
    if npm.get('status') == 'BLOCKED' or result.get('status') == 'BLOCKED':
        raise public.Blocked('PUBLIC_READBACK_INCOMPLETE')
    mcp = component(result)
    archives = previous(npm, commit)
    if output is not None:
        require(not output.exists() and not output.is_symlink() and not output.resolve().is_relative_to(ROOT),
                'Use a new review directory outside this checkout')
    live(npm, mcp)
    files = render(npm, mcp, archives)
    result = {'scope': 'LOCAL_REVIEW_ONLY', 'mode': 'dry-run' if output is None else 'overlay',
              'previousCommit': commit, 'previousRun': npm['run'], 'releaseRun': mcp['run'],
              'wheelDigest': mcp['assets'][WHEEL]['digest'], 'hostImmutable': mcp['hostImmutable'],
              'files': {path: hashlib.sha256(value.encode()).hexdigest() for path, value in files.items()}}
    with TemporaryDirectory(dir=output.parent if output else None) as work:
        tree = Path(work) / 'review'
        for name, content in files.items():
            path = tree / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(content, encoding='utf-8', newline='\n')
            if name.endswith('.py'):
                compile(content, name, 'exec')
        subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', str(tree / NEW)],
                       check=True, timeout=60)
        if output is not None:
            tree.rename(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--npm-readback', type=Path, required=True)
    parser.add_argument('--mcp-readback', type=Path, required=True)
    parser.add_argument('--npm-commit', default=NPM_COMMIT, choices=[NPM_COMMIT])
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        result = prepare(args.npm_readback, args.mcp_readback, args.npm_commit, args.output)
    except public.Blocked as exc:
        print(json.dumps({'status': 'BLOCKED', 'reason': str(exc)}))
        return 2
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError, public.Mismatch) as exc:
        print(json.dumps({'status': 'FAIL', 'reason': str(exc) if type(exc) is ValueError else type(exc).__name__}))
        return 1
    print(json.dumps({'status': 'PASS', **result}, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
