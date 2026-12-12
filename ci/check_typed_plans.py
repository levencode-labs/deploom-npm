"""Exercise installed MCP tool handlers on a preverified, local v4 snapshot."""
import asyncio
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

RECIPE = 'typescript6-baseurl-alias'
QUERY = dict(package='typescript', from_version='5.9.2', to_version='6.0.3', package_manager='npm')
SRI = 'sha512-CWBzXQrc/qOkhidw1OzBTQuYRbfyxDXJMVJ1XNwUHGROVmuaeiEm3OslpZ1RV96d7SKKjZKrSJu3+t/xlw3R9A=='


def require(ok, code):
    if not ok:
        raise ValueError(code)


def snapshot(project):
    return {p.name: p.read_bytes() for p in project.iterdir()}


async def check(project, compiler, status, reason, edition):
    from deploom_mcp import server
    project.mkdir()
    manifest = dict(name='ts-recipient', version='1.0.0', devDependencies={'typescript': '5.9.2'})
    dep = dict(version='5.9.2', dev=True, integrity=SRI,
               resolved='https://registry.npmjs.org/typescript/-/typescript-5.9.2.tgz')
    lock = dict(name=manifest['name'], version='1.0.0', lockfileVersion=3,
                packages={'': manifest, 'node_modules/typescript': dep})
    for file, data in [('package.json', manifest), ('package-lock.json', lock)]:
        (project / file).write_text(json.dumps(data, indent=2) + '\n')
    (project / 'src.ts').write_text('export const answer: number = 42;\n')
    if compiler is not None:
        (project / 'tsconfig.json').write_text(json.dumps(dict(compilerOptions=compiler)) + '\n')
    before = snapshot(project)

    async def call(tool, **kwargs):
        result = await tool(project_path=str(project), **kwargs)
        require(not result.is_error and result.structured_content['ok'], tool.__name__)
        require(snapshot(project) == before, 'Project changed')
        return result.structured_content

    def pinned(row):
        require(row['snapshotSchema'] == 4 and row['snapshotSource'] == 'verified-pages'
                and row['snapshotSha256'] == edition['indexSha256']
                and row['snapshotRevision'] == edition['revision'], 'Wrong v4 edition')

    batch = await call(server.get_shared_migration_knowledge_batch_tool, transitions=[QUERY])
    pinned(batch)
    # The first ranked summary can describe a different TypeScript recommendation.
    page = await call(server.get_shared_migration_evidence_tool, record_id=RECIPE,
                      **batch['results'][0]['evidenceRequest'])
    pinned(page)
    record, = page['knowledge']
    require(page['freshness'] == 'FRESH' and page['authority'] == 'ADVISORY_ONLY'
            and record['recordId'] == RECIPE and record['matchStrength'] == 'verified-exact-transition',
            'Wrong recommendation')
    observed = record['applicability']
    rule, = observed['predicateResults']
    selector = dict(owner='.', section='devDependencies', name='typescript')
    request = dict(schemaVersion=3, goalKind='TARGETED_UPGRADE', registry='https://registry.npmjs.org',
                   responseMode='EDITS', editsStrategy='NATIVE_INTENT', migrationCard=True,
                   migrationEvidenceMode='CACHE_ONLY', compactEdits=True,
                   scope=[dict(selector=selector, approvedLines=[6], exactTarget='6.0.3')])
    plan = await call(server.get_upgrade_plan_tool, workspace_request=request)
    impact = plan['migrationCard']['projectImpact']
    require(plan['authority'] == 'MANIFEST_INTENT_ONLY' and not plan['executionReady']
            and impact['evidenceMetrics']['httpTransactions'] == 0, 'Unexpected execution or network')
    proposal = Path(plan['patch']['path']).resolve(strict=True)
    require(proposal.parent == project.parent / 'state'
            and sha256(proposal.read_bytes()).hexdigest() == plan['patch']['sha256'], 'Unbound proposal')
    signed = impact['transitions'][0]['evidence']['signedKnowledge']
    pinned(signed)
    target, = [r for r in signed['records'] if r.get('id', r.get('recordId')) == RECIPE]
    require(rule['predicateId'] == 'ts-baseurl' and rule['reason'] == reason
            and status == rule['status'] == observed['status'] == target['recipientApplicability']
            and target['applicability']['predicateResults'] == [rule] and observed['requiresProjectVerification']
            and observed['nextProjectCheck'] == target['applicability']['nextProjectCheck']
            and observed['nextProjectCheck'], f"{status}: {rule['reason']} / {impact['coverage']['reason']}")
    return dict(compilerOptions=compiler, status=status, reason=reason, nextProjectCheck=observed['nextProjectCheck'])


def check_plans(records, edition):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        (root / 'state').mkdir()
        with patch.dict(os.environ, DEPLOOM_MCP_STATE_DIR=str(root / 'state'),
                        DEPLOOM_MCP_RECORDS_DIR=str(records.resolve()), DEPLOOM_MCP_LOCAL_CACHE_ONLY='1',
                        DEPLOOM_MCP_MIGRATION_OFFLINE='1', npm_config_offline='true'):
            cases = [({'baseUrl': '.'}, 'APPLICABLE', 'BOUNDED_SYNTAX_MATCH'),
                     ({'strict': True}, 'NOT_APPLICABLE', 'ABSENT_IN_COMPLETE_INSPECTED_SCOPE'),
                     (None, 'UNKNOWN', 'CONFIG_FILE_UNOBSERVED')]
            return dict(recordId=RECIPE, query=QUERY, projectChanged=False, httpTransactions=0,
                        cases=[asyncio.run(check(root / row[1], *row, edition)) for row in cases])


if __name__ == '__main__':
    # This entry point runs only against the parity job's throwaway key.
    sys.path.insert(0, str(Path('ci').resolve()))
    from installed_release_guard import check_installed
    require(len(sys.argv) == 5 and sys.flags.isolated and sys.dont_write_bytecode
            and not os.environ.get('DEPLOOM_RECORDS_SIGNING_KEY'), 'Expected isolated parity job')
    identity = check_installed('ci/mcp-release.json')
    from deploom_mcp import shared_records_v2 as v2
    records, pin, revision, digest = sys.argv[1:]
    with patch.object(v2, 'public_key_file', Path(pin)):
        results = check_plans(Path(records), dict(revision=int(revision), indexSha256=digest))
    print(json.dumps(dict(scope='INSTALLED_WHEEL_EPHEMERAL_TEST_KEY', runtime=identity, plans=results)))
