"""Bind original GitHub ZIPs to job observations, exact source, inputs, lock and checks."""
from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
import tempfile
import zipfile

from collect import ADDENDUM, HERE, PASS, require, sha, validate

PROJECT = 'levencode-labs/deploom-npm'
NATIVE_RUN = 48507410752
NATIVE_HEAD = '6e20e1c49ca9ec59851d7235f0e5fde7ee14814c'


def read_observation(folder, run_id, head):
    observation = json.loads((folder / 'github-observation.json').read_text())
    run = observation['run']
    require(run['id'] == run_id and run['head_sha'] == head and run['status'] == 'completed'
            and run['conclusion'] == 'success' and run['repository']['full_name'] == PROJECT
            and run['path'] == '.github/workflows/receiving-project-wave.yml', 'WORKFLOW_NOT_ACCEPTED')
    jobs = observation['jobs']['jobs']
    artifacts = observation['artifacts']['artifacts']
    require(len(jobs) == observation['jobs']['total_count'] == len({job['id'] for job in jobs})
            and len(artifacts) == observation['artifacts']['total_count'] == len({a['id'] for a in artifacts}),
            'INCOMPLETE_API_OBSERVATION')
    require(all(job['run_id'] == run_id and job['head_sha'] == head and job['run_attempt'] == run['run_attempt']
                and job['conclusion'] == 'success' and job['status'] == 'completed' for job in jobs), 'JOB_NOT_ACCEPTED')
    return run, jobs, artifacts


def materialize(folder, destination, artifacts, run):
    originals = json.loads((folder / 'artifact-identity.json').read_text())
    require(len(originals) == len(artifacts) == len({a['name'] for a in originals}), 'ARTIFACT_SET_MISMATCH')
    for artifact in artifacts:
        item = next(x for x in originals if x['name'] == artifact['name'])
        require(item['id'] == artifact['id'] and item['archive'] == 'archives/' + item['name'] + '.zip'
                and '/' not in item['name'] and '\\' not in item['name'] and item['name'].startswith('receiving-')
                and artifact['workflow_run']['id'] == run['id'] and artifact['workflow_run']['head_sha'] == run['head_sha'],
                'ARTIFACT_WORKFLOW_MISMATCH')
        file = folder / item['archive']
        require(file.stat().st_size == item['bytes'] == artifact['size_in_bytes'] < 10_000_000
                and sha(file) == item['sha256'] and artifact['digest'] == 'sha256:' + item['sha256'], 'ARCHIVE_DIGEST_MISMATCH')
        root = destination / item['name']
        root.mkdir()
        with zipfile.ZipFile(file) as archive:
            entries = archive.infolist()
            require(0 < len(entries) <= 256 and sum(e.file_size for e in entries) < 20_000_000,
                    'ARCHIVE_EXPANSION_LIMIT')
            for entry in entries:
                name = PurePosixPath(entry.filename)
                path = root / entry.filename
                require(not name.is_absolute() and name.as_posix() == entry.filename and '..' not in name.parts
                        and '\\' not in entry.filename and path.resolve().is_relative_to(root.resolve())
                        and not path.exists() and 0 <= entry.file_size < 2_000_000, 'ARCHIVE_MEMBER_INVALID')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(archive.read(entry))


def verify_native():
    folder = HERE / 'history' / str(NATIVE_RUN)
    run, jobs, artifacts = read_observation(folder, NATIVE_RUN, NATIVE_HEAD)
    matrix = json.loads((HERE / 'matrix-v1.json').read_text())
    cohort = json.loads((HERE / 'cohort-v1.json').read_text())
    accepted = []
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        materialize(folder, root, artifacts, run)
        for cell in matrix['rows']:
            case = next(c for c in cohort['cases'] if c['id'] == cell['case'])
            project = cohort['projects'][case['project']]
            name = 'receiving-' + cell['id'] + '-attempt-' + str(run['run_attempt'])
            path = root / name / 'receipt.json'
            report = json.loads(path.read_text())
            matching_jobs = [j for j in jobs if j['name'].startswith('recipient (' + cell['id'] + ',')]
            image = ADDENDUM['retryRunner'].get(cell['id'], cell['os'])
            require(len(matching_jobs) == 1 and matching_jobs[0]['labels'] == [image]
                    and matching_jobs[0]['runner_name'] and report['provenance']['GITHUB_RUN_ID'] == str(NATIVE_RUN)
                    and report['provenance']['GITHUB_RUN_ATTEMPT'] == str(run['run_attempt']), 'UNBOUND_NATIVE_JOB')
            status = validate(report, path.parent, case, project, cell)
            require(status in PASS, 'RECEIVING_CASE_NOT_ACCEPTED')
            accepted.append({'cell': cell['id'], 'case': case['id'], 'jobId': matching_jobs[0]['id'],
                             'artifactId': next(a['id'] for a in artifacts if a['name'] == name),
                             'sourceCommit': project['commit'], 'receiptSha256': sha(path), 'status': status,
                             'evidenceLevel': report['evidenceLevel'], 'platform': cell['platform'], 'arch': cell['arch'],
                             'manager': cell['manager'], 'version': cell['managerVersion'], 'node': cell['node'],
                             'browsers': cell['browsers'], 'runner': image,
                             'baselineLockSha256': report['phases'][0]['lockSha256'],
                             'finalLockSha256': report['phases'][-1]['lockSha256'],
                             'negativeControls': report['negativeControls']})
    require(len(accepted) == 14 and len({r['case'] for r in accepted}) == 10, 'INCOMPLETE_FROZEN_WAVE')
    return accepted


if __name__ == '__main__':
    print(json.dumps(verify_native(), sort_keys=True))
