"""Read a signed local v4 database through MCP 0.2.36 over stdio.

Run with the selected profile's bin/python3.13 -I -B and --work BOX from
verify_linux.py after its v4 phase. For an installed wheel use --records DIR.
Pass --index SHA256 from the accepted Pages typed-public.json edition.
No refresh, patch application, client configuration, model or registry calls.
Exit 2 retains a partial receipt if this Linux host cannot own the AST process.
"""
import argparse
import asyncio
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters, stdio_client

WHEEL = '762b090387d148fe5b3f547eeb940a642ed6a6a2a90348f727bab62695d31934'
CORE = 'd9f6e149994c9587fe4c375d9e801008bf93e69d'
CORPUS = '0c120090430d013f9a935e0eafb2fe480e9931a3dbcac4c1258f30a5a2bc1173'
TS = 'typescript6-baseurl-alias'
R02 = 'receiving-20261210-r02-react-testing-library'
STATUS = ('APPLICABLE', 'NOT_APPLICABLE', 'UNKNOWN')
UNAVAILABLE = 'PROCESS_TREE_OWNERSHIP_UNAVAILABLE'
CASES = {
    TS: ('typescript', '5.9.2', '6.0.3', 'ts-baseurl',
         'CWBzXQrc/qOkhidw1OzBTQuYRbfyxDXJMVJ1XNwUHGROVmuaeiEm3OslpZ1RV96d7SKKjZKrSJu3+t/xlw3R9A=='),
    R02: ('react-dom', '19.0.0', '19.3.1', 'tested-manager',
          '4GV5sHFG0e/0AD4X+ySy6UJd3jVl1iNsNHdpad0qhABJ11twS3TTBnseqsKurKcsNqCEFeGL3uLpVChpIO3QfQ==')}


def require(ok, code):
    if not ok:
        raise ValueError(code)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def tree(root):
    return {str(p.relative_to(root)): digest(p) if p.is_file() else 'dir' for p in root.rglob('*')}


def fixture(project, recipe, n):
    name, old, new, _, sri = CASES[recipe]
    project.mkdir()
    manifest = dict(name='offline-example', version='1.0.0', devDependencies={name: old})
    files = {'package.json': manifest}
    if recipe == TS and n < 2:
        files['tsconfig.json'] = {'compilerOptions': {'baseUrl': '.'} if n == 0 else {'strict': True}}
    if recipe == R02 and n < 2:
        manifest['packageManager'] = ('npm@11.21.3', 'npm@10.9.11')[n]
    dep = dict(version=old, dev=True, integrity='sha512-' + sri,
               resolved=f'https://registry.npmjs.org/{name}/-/{name}-{old}.tgz')
    files['package-lock.json'] = dict(name=manifest['name'], version='1.0.0', lockfileVersion=3,
                                      packages={'': manifest, 'node_modules/' + name: dep})
    for path, data in files.items():
        (project / path).write_text(json.dumps(data, indent=2) + '\n')
    (project / 'src.ts').write_text('export const answer: number = 42;\n')
    return dict(package=name, from_version=old, to_version=new, package_manager='npm')


async def check_case(session, root, recipe, n, pin):
    project = root / (recipe + str(n))
    query = fixture(project, recipe, n)
    before = tree(project)
    name, _, new, predicate, _ = CASES[recipe]

    async def call(tool, **kwargs):
        result = await session.call_tool(tool, dict(project_path=str(project), **kwargs))
        require(not result.is_error and result.structured_content.get('ok'), tool)
        require(tree(project) == before, 'PROJECT_CHANGED')
        return result.structured_content

    def check_pin(row):
        require(all(row[k] == v for k, v in pin.items()) and row['snapshotSource'] == 'verified-pages',
                'EDITION_MISMATCH')

    batch = await call('get_shared_migration_knowledge_batch', transitions=[query])
    check_pin(batch)
    row = batch['results'][0]
    require(row['status'] == 'found' and batch['freshness'] == 'FRESH', 'MISSING_BATCH')
    # Compact replies can omit lower-ranked cards. Retrieve one by its signed pin.
    detail = await call('get_shared_migration_evidence', record_id=recipe, **row['evidenceRequest'])
    check_pin(detail)
    card, = detail['knowledge']
    require(card['recordId'] == recipe and card['matchStrength'] == 'verified-exact-transition'
            and detail['authority'] == 'ADVISORY_ONLY' and detail['freshness'] == 'FRESH', 'WRONG_RECORD')
    evaluation = card['applicability']
    rule, = [r for r in evaluation['predicateResults'] if r['predicateId'] == predicate]
    require(evaluation['requiresProjectVerification'] and rule['nextCheck'], 'RECIPIENT_PROOF')
    if recipe == R02:
        # Select enough distinct verified transitions to force wire-level summarization.
        extra = [('typescript', '5.9.2', '6.0.3'), ('react-dom', '18.3.1', '19.3.0'),
                 ('react-dom', '18.2.0', '18.3.1'), ('@apollo/client', '3.9.5', '4.2.10'),
                 ('@testing-library/jest-dom', '5.11.6', '6.9.1'), ('@testing-library/jest-dom', '5.17.0', '6.1.5'),
                 ('@sveltejs/kit', '1.30.4', '2.70.0'), ('@eslint/js', '9.28.0', '9.33.0')]
        compact = await call('get_shared_migration_knowledge_batch', transitions=[query] + [
            dict(query, package=p, from_version=a, to_version=b) for p, a, b in extra])
        check_pin(compact)
        first = compact['results'][0]['knowledge'][0]
        short = first['applicability']
        require(compact['detailLevel'] == 'summary' and first['recordId'] == recipe
                and short['status'] == evaluation['status'], 'COMPACT_STATUS')
        unknown = compact['unknownConditions'][short['unknownSet']]
        require(unknown['nextProjectCheck'] == evaluation['nextProjectCheck']
                and 'PARTIAL_NARRATIVE_COVERAGE' in unknown['reasons'], 'COMPACT_UNKNOWN')
        if n == 1:
            require(rule in compact['contradictedConditions'][short['contradictionSet']], 'COMPACT_NEGATIVE')
        if n == 2:
            require(rule['reason'] in unknown['reasons'], 'COMPACT_MISSING_MANAGER')

    request = dict(schemaVersion=3, goalKind='TARGETED_UPGRADE', registry='https://registry.npmjs.org',
                   responseMode='EDITS', editsStrategy='NATIVE_INTENT', migrationCard=True,
                   migrationEvidenceMode='CACHE_ONLY', scope=[dict(exactTarget=new,
                   selector=dict(owner='.', section='devDependencies', name=name), approvedLines=[int(new.split('.')[0])])])
    checks = []
    for flag in (False, True):
        plan = await call('get_upgrade_plan', workspace_request=dict(request, compactEdits=flag))
        patch = Path(plan['patch']['path']).resolve(strict=True)
        require(patch.parent == root / 'state' and digest(patch) == plan['patch']['sha256']
                and plan['authority'] == 'MANIFEST_INTENT_ONLY' and not plan['executionReady'], 'UNSAFE_PLAN')
        impact = plan['migrationCard']['projectImpact']
        metrics = impact['evidenceMetrics']
        require(metrics['mode'] == 'CACHE_ONLY' and metrics['httpTransactions'] == 0, 'EXTERNAL_LOOKUP')
        evidence = impact['transitions'][0]['evidence']['signedKnowledge']
        check_pin(evidence)
        target, = [r for r in evidence['records'] if r.get('id', r.get('recordId')) == recipe]
        require(rule in target['applicability']['predicateResults']
                and target['recipientApplicability'] == evaluation['status'], 'PLAN_PREDICATE_MISMATCH')
        checks.append((impact['coverage']['reason'], digest(patch), target['recipientApplicability']))
    require(checks[0] == checks[1], 'COMPACT_EDITS_MISMATCH')
    blocked = recipe == TS and checks[0][0] == UNAVAILABLE
    expected = 'UNKNOWN' if blocked else STATUS[n]
    require(rule['status'] == expected, 'PREDICATE_STATE')
    if recipe == TS:
        require(evaluation['status'] == expected, 'RECIPE_STATE')
        require(rule['reason'] == ('CONFIG_SELECTOR_NOT_INSPECTED' if blocked else
                ('BOUNDED_SYNTAX_MATCH', 'ABSENT_IN_COMPLETE_INSPECTED_SCOPE', 'CONFIG_FILE_UNOBSERVED')[n]),
                'UNEXPECTED_CONFIG_REASON')
    return dict(recordId=recipe, fixture=(('baseUrl', 'strict only', 'missing tsconfig.json') if recipe == TS
                else ('npm@11.21.3', 'npm@10.9.11', 'missing packageManager'))[n],
                batchShown=[x['recordId'] for x in row['knowledge']], requestedPredicate=rule,
                recipeStatus=evaluation['status'], nextProjectCheck=evaluation['nextProjectCheck'],
                planStatus=checks[0][2], inspection=checks[0][0], patchSha256=checks[0][1],
                compactEditsAgreement=True, compactBatchVerified=recipe == R02, projectChanged=False)


async def probe(root, db, path, index):
    (root / 'state').mkdir()
    records = root / 'records'
    records.mkdir()
    local = records / db.name
    original = digest(db)
    shutil.copyfile(db, local)
    env = dict(PATH=path, HOME=str(root), TMPDIR=str(root), LANG='C.UTF-8', npm_config_offline='true',
               DEPLOOM_MCP_STATE_DIR=str(root / 'state'), DEPLOOM_MCP_RECORDS_DIR=str(records),
               DEPLOOM_MCP_LOCAL_CACHE_ONLY='1', DEPLOOM_MCP_MIGRATION_OFFLINE='1')
    node = subprocess.check_output(['node', '--version'], cwd=root, env=env, text=True, timeout=10).strip()
    params = StdioServerParameters(command=sys.executable, args=['-I', '-B', '-m', 'deploom_mcp'],
                                   cwd=str(root), env=env)
    async with asyncio.timeout(150), stdio_client(params) as (rx, tx), ClientSession(rx, tx) as session:
        init = await session.initialize()
        state = (await session.call_tool('get_installed_state', {})).structured_content
        runtime, source = state['runtime'], state['sources']['knowledgeV4']
        require(runtime['status'] == 'READY' and runtime['mcpVersion'] == '0.2.36'
                and runtime['sourceIdentity']['archiveSha256'] == WHEEL and runtime['coreRevision'] == CORE, 'RUNTIME')
        require(source['status'] == 'READY' and source['sha256'] == index and source['sourceSha256'] == CORPUS
                and source['records'] == 1551 and source['signatureVerified'] is True
                and source['publicationFreshness'] == 'VERIFIED_SIGNED_WINDOW' and source['freshness'] == 'FRESH'
                and source['completeness'] == 'COMPLETE', 'V4_NOT_ACCEPTED')
        pin = dict(snapshotSchema=4, snapshotRevision=source['revision'], snapshotSha256=index)
        cases = [await check_case(session, root, recipe, n, pin) for recipe in CASES for n in range(3)]
    require(digest(db) == digest(local) == original, 'CACHE_CHANGED')
    return dict(status='PARTIAL' if any(c['inspection'] == UNAVAILABLE for c in cases) else 'PASS',
                protocol=init.protocol_version, node=node, mcpVersion=runtime['mcpVersion'], wheelSha256=WHEEL,
                coreRevision=CORE, sourceSha256=CORPUS, **pin, issuedAt=source['issuedAt'], expiresAt=source['expiresAt'],
                probeSha256=digest(Path(__file__)), httpTransactionsInPlans=0, modelCalls=0, appliedPatches=0, cases=cases)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--work', type=Path)
    mode.add_argument('--records', type=Path)
    parser.add_argument('--index', required=True)
    args = parser.parse_args()
    require(sys.flags.isolated and sys.dont_write_bytecode and sys.platform == 'linux', 'LINUX_PYTHON_FLAGS')
    os.umask(0o077)
    path = os.environ['PATH']
    if args.work:
        box = args.work.resolve()
        installation = box / 'fresh home/data/DepLoom/public'
        require(Path(sys.executable).absolute() == installation / 'versions/0.2.33/bin/python3.13'
                and json.loads((installation / 'clients/codex/active.json').read_bytes())['version'] == '0.2.33',
                'ACTIVE_PROFILE')
        args.records = installation / 'cache/records'
        path = f'{box}/toolchain/bin:/usr/local/bin:/usr/bin:/bin'
    with tempfile.TemporaryDirectory() as folder:
        result = asyncio.run(probe(Path(folder).resolve(), args.records / 'signed-records-v4.sqlite', path, args.index))
    result['scope'] = 'INSTALLED_NPM_0.2.33_CODEX_RUNTIME' if args.work else 'INSTALLED_MCP_WHEEL'
    print(json.dumps(result, indent=2, sort_keys=True))
    sys.exit(0 if result['status'] == 'PASS' else 2)
