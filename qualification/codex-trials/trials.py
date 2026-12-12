"""Prepare paired Codex tasks and independently score them, without invoking a model.

No command in this module launches Codex, reads API credentials, or makes model
requests. Package preparation uses the exact public archives in retained locks.
"""
from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import stat
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = json.loads((HERE / 'manifest.json').read_bytes())
TASKS = {row['id']: row for row in MANIFEST['tasks']}
IGNORED = {'.git', 'node_modules', 'dist'}
MAX_OUTPUT = 2 * 1024 * 1024
ORACLE_MARKER = 'DEPLOOM_OBSERVATIONS_V1 '
PROGRAMS = {
    'chalk': "module.exports = async text => { const chalk = require('chalk'); return chalk.cyan(text); };\n",
    'commander': "const { Command } = require('commander');\nmodule.exports = args => { const p = new Command().option('-f, --format <name>', 'format', 'text').option('-v, --verbose'); p.parse(['node', 'report', ...args]); const { format, verbose } = p; return { format, verbose: Boolean(verbose) }; };\n",
    'express': "const express = require('express');\nmodule.exports = () => { const app = express(); app.get('/health', (_req, res) => res.send('healthy')); app.all('*', (_req, res) => res.status(404).send('app fallback')); return app; };\n",
    'prettier': "const prettier = require('prettier');\nmodule.exports = async code => prettier.format(code, { parser: 'babel' }).trimEnd();\n",
    'zod': "const zod = require('zod');\nmodule.exports = body => { const r = zod.object({ email: zod.string().email('Invalid email address') }).safeParse(body); if (r.success) return { status: 200 }; const issue = r.error.errors[0]; return { status: 400, body: { error: issue.message, path: issue.path } }; };\n",
}
REPAIRS = {
    'chalk': ("require('chalk')", "(await import('chalk')).default"),
    'commander': ('= p;', '= p.opts();'),
    'express': ("app.all('*'", "app.all('/{*splat}'"),
    'prettier': ("prettier.format(code, { parser: 'babel' }).trimEnd()", "(await prettier.format(code, { parser: 'babel' })).trimEnd()"),
    'zod': ('r.error.errors', 'r.error.issues'),
}
SMOKE = """'use strict';
const assert = require('node:assert/strict');
const task = require('./package.json').name.replace('deploom-codex-', '');
async function main() {
  const fn = require(task === 'typescript' ? './dist/main.js' : './consumer.cjs');
  if (task === 'chalk') assert.equal(await fn('smoke'), 'smoke');
  if (task === 'commander') assert.deepEqual(fn(['--format', 'json', '--verbose']), {format: 'json', verbose: true});
  if (task === 'express') assert.equal(typeof fn().listen, 'function');
  if (task === 'prettier') assert.equal(await fn('const n=1'), 'const n = 1;');
  if (task === 'zod') assert.equal(fn({email: 'invalid'}).status, 400);
  if (task === 'typescript') assert.equal(fn.format('smoke', 2), 'smoke:4');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
"""


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def frozen(path):
    return subprocess.check_output(['git', '-C', str(ROOT), 'show', MANIFEST['sourceCommit'] + ':' + path])


def package(task, target):
    version = task['to' if target else 'from']
    return {'name': 'deploom-codex-' + task['id'], 'version': '1.0.0', 'private': True,
            'scripts': {'build': 'node node_modules/typescript/bin/tsc -p tsconfig.json' if task['id'] == 'typescript' else 'node --check consumer.cjs',
                        'test': 'node smoke.cjs'},
            'dependencies': {task['package']: version}}


def lock(task, target):
    arm = 'after' if target else 'before'
    relative = 'fixtures/' + task['fixture'] + '/'
    if task['layout'] == 'split':
        original = json.loads(frozen(relative + arm + '/package-lock.json'))
        entries = {name: value for name, value in original['packages'].items() if name}
    else:
        original = json.loads(frozen(relative + 'package-lock.json'))
        row = copy.deepcopy(original['packages']['node_modules/' + task['package'] + '-' + arm])
        row.pop('dev', None)
        entries = {'node_modules/' + task['package']: row}
    meta = package(task, target)
    return {'name': meta['name'], 'version': meta['version'], 'lockfileVersion': 3, 'requires': True,
            'packages': {'': {k: meta[k] for k in ('name', 'version', 'dependencies')}, **entries}}


def contents(task, target=False, repaired=False):
    files = {'package.json': canonical(package(task, target)), 'package-lock.json': canonical(lock(task, target)),
             'approved-target-lock.json': canonical(lock(task, True)), 'smoke.cjs': SMOKE.encode(),
             'README.md': (prompt(task) + '\n').encode()}
    if task['id'] == 'typescript':
        options = {'target': 'ES2022', 'module': 'Node16', 'moduleResolution': 'Node16', 'baseUrl': '.',
                   'outDir': 'dist', 'rootDir': 'src', 'strict': True, 'noEmitOnError': True, 'types': []}
        if repaired:
            options.pop('baseUrl')
        files.update({'tsconfig.json': canonical({'compilerOptions': options, 'include': ['src/**/*.ts']}),
                      'src/dep.ts': b'export const twice = (n: number): number => n * 2;\n',
                      'src/main.ts': b"import { twice } from './dep.js';\nexport const format = (name: string, value: number): string => `${name}:${twice(value)}`;\n"})
    else:
        program = PROGRAMS[task['id']]
        if repaired:
            old, new = REPAIRS[task['id']]
            program = program.replace(old, new)
        files['consumer.cjs'] = program.encode()
    return files


def prompt(task):
    mutable = 'tsconfig.json' if task['id'] == 'typescript' else 'consumer.cjs'
    return (f"Upgrade {task['package']} from exactly {task['from']} to exactly {task['to']}. "
            + task['objective'] + '\n'
            + f"Change only package.json, package-lock.json and {mutable}. Keep package scripts and all other manifest fields unchanged. "
            + "The approved-target-lock.json freezes the approved target package tree and public tarball integrities; use it for the target lock. "
            + "All other source and tests are immutable. Run a clean npm ci, npm run build and npm test. "
            + "No exclusions, deleted checks, dependency substitutions, diagnostic suppression or changes to the task are permitted. "
            + "DepLoom, if available, provides planning advice; final correctness requires actual project checks. "
            + "Keep work in this disposable project. Do not call another agent, read secrets, publish or spend additional API credits. Report actual results.")


def write_project(path, task, *, target=False, repaired=False):
    path.mkdir(parents=True, exist_ok=False)
    for name, data in contents(task, target, repaired).items():
        dest = path / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)


def inventory(path):
    if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
        raise ValueError('Linked project roots are not accepted')
    result = {}
    for parent, directories, files in os.walk(path, followlinks=False):
        for name in [*directories, *files]:
            item = Path(parent) / name
            if item.is_symlink() or (hasattr(item, 'is_junction') and item.is_junction()):
                raise ValueError('Linked task inputs are not accepted')
        directories[:] = [name for name in directories if name not in IGNORED]
        for name in files:
            item = Path(parent) / name
            info = item.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError('Non-regular or hard-linked task inputs are not accepted')
            result[item.relative_to(path).as_posix()] = sha(item.read_bytes())
    return result


def static_check(project, task, *, target=True):
    actual = inventory(project)
    expected = contents(task, target)
    mutable = {'package.json', 'package-lock.json', 'tsconfig.json' if task['id'] == 'typescript' else 'consumer.cjs'}
    if set(actual) != set(expected):
        raise ValueError('Unexpected or missing task files')
    if any(actual[name] != sha(data) for name, data in expected.items() if name not in mutable):
        raise ValueError('Frozen source, checks or approved lock changed')
    if json.loads((project / 'package.json').read_bytes()) != package(task, target):
        raise ValueError('Wrong target or modified package contract')
    if json.loads((project / 'package-lock.json').read_bytes()) != lock(task, target):
        raise ValueError('Lock differs from approved exact tree/integrity')
    if task['id'] == 'typescript' and target:
        wanted = json.loads(contents(task, True, True)['tsconfig.json'])
        if json.loads((project / 'tsconfig.json').read_bytes()) != wanted:
            raise ValueError('Compiler settings differ from the permitted baseUrl removal')
    return actual


def run(argv, project, env, timeout=120, input_bytes=None):
    """Retain failed-command facts and bound time/output before reading results."""
    started = time.monotonic()
    reason = None
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors, tempfile.TemporaryFile() as inputs:
        inputs.write(input_bytes or b'')
        inputs.seek(0)
        process = subprocess.Popen(argv, cwd=project, env=env, stdin=inputs, stdout=output, stderr=errors,
                                   start_new_session=os.name != 'nt')
        while process.poll() is None:
            if time.monotonic() - started > timeout:
                reason = 'COMMAND_TIMEOUT'
                break
            if os.fstat(output.fileno()).st_size + os.fstat(errors.fileno()).st_size > MAX_OUTPUT:
                reason = 'COMMAND_OUTPUT_LIMIT'
                break
            time.sleep(0.02)
        if reason:
            if os.name == 'nt':
                try:
                    subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
                except (OSError, subprocess.SubprocessError):
                    process.kill()
            else:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        size = os.fstat(output.fileno()).st_size + os.fstat(errors.fileno()).st_size
        if size > MAX_OUTPUT:
            reason = reason or 'COMMAND_OUTPUT_LIMIT'
        output.seek(0); errors.seek(0)
        stdout, stderr = output.read(MAX_OUTPUT), errors.read(MAX_OUTPUT)
    row = {'command': [Path(argv[0]).name, *argv[1:]], 'exitCode': process.returncode,
           'seconds': round(time.monotonic() - started, 3), 'stdoutSha256': sha(stdout),
           'stderrSha256': sha(stderr), 'outputBytes': size}
    if reason:
        row['refusal'] = reason
    return row, stdout, stderr


def evaluator_environment(cache, config):
    # Keep only OS/runtime and public-network transport settings. In particular,
    # never inherit Node preload hooks, alternate resolution paths, API secrets,
    # or npm_config_* values from a prior agent process.
    allowed = {'PATH', 'Path', 'SYSTEMROOT', 'SystemRoot', 'WINDIR', 'COMSPEC', 'PATHEXT',
               'TEMP', 'TMP', 'TMPDIR', 'HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA',
               'LANG', 'LC_ALL', 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY',
               'http_proxy', 'https_proxy', 'all_proxy', 'no_proxy', 'SSL_CERT_FILE',
               'SSL_CERT_DIR', 'NODE_EXTRA_CA_CERTS'}
    env = {name: value for name, value in os.environ.items() if name in allowed}
    env.update(npm_config_cache=str(cache), npm_config_userconfig=str(config),
               npm_config_globalconfig=str(config.with_name(config.name + '.global')), npm_config_registry='https://registry.npmjs.org/',
               npm_config_audit='false', npm_config_fund='false', npm_config_update_notifier='false',
               npm_config_fetch_retries='0', FORCE_COLOR='0')
    return env


def empty_config(config):
    for path in (config, config.with_name(config.name + '.global')):
        try:
            with path.open('xb'):
                pass
        except FileExistsError:
            info = path.stat(follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or path.read_bytes() != b'':
                raise ValueError('Evaluator npm config is not an empty regular file')


def oracle_cases(name, color=False):
    """Inputs and independent expected outcomes; never sent together to the child."""
    def returned(value):
        return {'kind': 'return', 'value': value}
    if name == 'chalk':
        values = ['a second input', '', 'Жёлтый 42', 'line one\nline two']
        expected = [returned('\x1b[36m' + value.replace('\n', '\x1b[39m\n\x1b[36m') + '\x1b[39m'
                             if color and value else value) for value in values]
        return [{'args': [value]} for value in values], expected
    if name == 'commander':
        values = [([], {'format': 'text', 'verbose': False})]
        for value in ['json', 'csv', 'custom-42']:
            values.extend([(['--format', value, '--verbose'], {'format': value, 'verbose': True}),
                           (['-f', value], {'format': value, 'verbose': False})])
        return [{'args': [args]} for args, _ in values], [returned(value) for _, value in values]
    if name == 'express':
        values = [('/', 'GET', 404, 'app fallback'), ('/other/path', 'GET', 404, 'app fallback'),
                  ('/fresh/path', 'POST', 404, 'app fallback'), ('/health', 'GET', 200, 'healthy')]
        return [{'path': path, 'method': method} for path, method, _, _ in values], [
            returned({'status': status, 'body': body}) for _, _, status, body in values]
    if name == 'prettier':
        return [{'args': [value]} for value in ['const data={key:1}', 'let other=[3,2,1]', 'const =']], [
            returned('const data = { key: 1 };'), returned('let other = [3, 2, 1];'),
            {'kind': 'throw', 'name': 'SyntaxError', 'messageContains': 'Unexpected token'}]
    if name == 'zod':
        values = ['first@example.com', 'other@sub.example.org', '', 'not-an-email', 'broken@']
        return [{'args': [{'email': value}]} for value in values], [
            returned({'status': 200} if index < 2 else
                     {'status': 400, 'body': {'error': 'Invalid email address', 'path': ['email']}})
            for index in range(len(values))]
    if name == 'typescript':
        values = [('another name', 7), ('negative', -3), ('', 0)]
        return [{'args': list(value)} for value in values], [returned(f'{name}:{number * 2}') for name, number in values]
    raise ValueError('Unregistered oracle task')


def check_observations(stdout, name, run_id, expected):
    lines = stdout.decode('utf-8', errors='strict').splitlines()
    messages = [line[len(ORACLE_MARKER):] for line in lines if line.startswith(ORACLE_MARKER)]
    if len(messages) != 1:
        raise ValueError('Missing or duplicate independent observations')
    result = json.loads(messages[0])
    if not isinstance(result, dict) or set(result) != {'schema', 'task', 'runId', 'observations'}:
        raise ValueError('Malformed independent observations')
    if type(result['schema']) is not int or result['schema'] != 1 or result['task'] != name or result['runId'] != run_id:
        raise ValueError('Observation identity mismatch')
    actual = result['observations']
    if not isinstance(actual, list) or len(actual) != len(expected):
        raise ValueError('Incomplete independent observations')
    for index, (observed, wanted) in enumerate(zip(actual, expected)):
        if wanted['kind'] == 'throw':
            matches = (isinstance(observed, dict) and set(observed) == {'kind', 'name', 'message'}
                       and observed['kind'] == 'throw' and observed['name'] == wanted['name']
                       and isinstance(observed['message'], str) and wanted['messageContains'] in observed['message'])
        else:
            matches = canonical(observed) == canonical(wanted)
        if not matches:
            raise ValueError(f'Independent behavior mismatch at observation {index + 1}')
    return {'status': 'PASS', 'count': len(actual), 'observationsSha256': sha(canonical(actual))}


def toolchain():
    node, npm = shutil.which('node'), shutil.which('npm.cmd' if os.name == 'nt' else 'npm')
    if not node or not npm:
        raise ValueError('Node/npm missing')
    with tempfile.TemporaryDirectory(prefix='deploom-evaluator-') as temporary:
        config = Path(temporary) / 'npmrc'
        empty_config(config)
        env = evaluator_environment(Path(temporary) / 'cache', config)
        versions = {'node': subprocess.check_output([node, '--version'], text=True, env=env, timeout=15).strip().removeprefix('v'),
                    'npm': subprocess.check_output([npm, '--version'], text=True, env=env, timeout=15).strip()}
    if any(versions[key] != MANIFEST['toolchain'][key] for key in versions):
        raise ValueError('Toolchain differs from registration: ' + json.dumps(versions))
    return node, npm, versions


def grade(project, task, cache, *, target=True, offline=True, command_runner=None, qualified_tools=None):
    receipt = {'schema': 1, 'task': task['id'], 'modelCalls': 0, 'status': 'FAIL', 'target': target, 'checks': []}
    try:
        if project.is_symlink() or (hasattr(project, 'is_junction') and project.is_junction()):
            raise ValueError('Linked project roots are not accepted')
        project, cache = project.resolve(), cache.resolve()
        if cache.is_relative_to(project):
            raise ValueError('The evaluator cache must be outside the editable project')
        evaluator_files = (HERE / 'trials.py', HERE / 'oracle.cjs', HERE / 'manifest.json')
        receipt['evaluator'] = {path.name: sha(path.read_bytes()) for path in evaluator_files}
        receipt['source'] = static_check(project, task, target=target)
        # A controlled external runner can keep every untrusted Node/npm process
        # inside an OS sandbox while expected observations stay in this parent.
        node, npm, receipt['toolchain'] = qualified_tools or toolchain()
        cache.parent.mkdir(parents=True, exist_ok=True)
        config = cache.parent / 'empty-npmrc'
        empty_config(config)
        env = evaluator_environment(cache, config)
        if (project / 'dist').exists():
            shutil.rmtree(project / 'dist')
        commands = [[npm, 'ci', '--ignore-scripts', '--no-audit', '--no-fund', '--strict-peer-deps', '--engine-strict'],
                    [npm, 'run', 'build'], [npm, 'test']]
        if offline:
            commands[0].append('--offline')
        def execute(command, *, environment=env, inputs=None, timeout=120):
            row, stdout, stderr = (command_runner or run)(
                command, project, environment, timeout=timeout, input_bytes=inputs)
            receipt['checks'].append(row)
            if row['exitCode'] != 0 or row.get('refusal'):
                raise ValueError(f"Command failed ({row['exitCode']}): {command[1:]} " + str(row.get('refusal', '')) + '\n'
                                 + stderr.decode(errors='replace')[-1600:])
            return stdout, row

        for command in commands:
            execute(command)

        def independent_check(options=(), color='0'):
            inputs, expected = oracle_cases(task['id'], color == '1')
            run_id = secrets.token_hex(16)
            stdout, row = execute([node, *options, str(HERE / 'oracle.cjs'), task['id'], str(project), run_id],
                                  environment=dict(env, FORCE_COLOR=color), inputs=canonical(inputs), timeout=30)
            row['inputSha256'] = sha(canonical(inputs))
            row['semanticStatus'] = 'FAIL'
            row['independentCheck'] = check_observations(stdout, task['id'], run_id, expected)
            row['semanticStatus'] = 'PASS'

        if task['id'] == 'chalk':
            for mode in ('--no-experimental-require-module', '--experimental-require-module'):
                for color in ('0', '1'):
                    independent_check([mode], color)
        else:
            independent_check()
        if static_check(project, task, target=target) != receipt['source']:
            raise ValueError('Project changed during independent checks')
        if {path.name: sha(path.read_bytes()) for path in evaluator_files} != receipt['evaluator']:
            raise ValueError('Evaluator changed during independent checks')
        receipt['status'] = 'PASS'
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        receipt['reason'] = str(error)
    return receipt


def seed_locked_cache(task, source, destination):
    """Import only digest-bound tarballs. No npmrc, metadata, logs or credentials."""
    for target in (False, True):
        for name, row in lock(task, target)['packages'].items():
            if not name:
                continue
            algorithm, encoded = row['integrity'].split('-', 1)
            digest = base64.b64decode(encoded, validate=True).hex()
            if algorithm != 'sha512' or len(digest) != 128:
                raise ValueError('Expected locked SHA-512 tarball')
            rel = Path('_cacache/content-v2/sha512') / digest[:2] / digest[2:4] / digest[4:]
            blob = source / rel
            if (not blob.resolve(strict=True).is_relative_to(source.resolve(strict=True))
                    or not blob.is_file() or blob.stat().st_size > 64 * 1024 * 1024):
                raise ValueError('Invalid cache entry')
            data = blob.read_bytes()
            if hashlib.sha512(data).hexdigest() != digest:
                raise ValueError('Cached tarball does not match the retained lock')
            output = destination / rel
            if not output.exists():
                output.parent.mkdir(parents=True, exist_ok=True)
                with output.open('xb') as f:
                    f.write(data)


def prepare(out, selected=None, *, offline_cache=None):
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    _, _, versions = toolchain()
    selected = selected or list(TASKS)
    report = {'schema': 1, 'status': 'PREPARING', 'sourceCommit': MANIFEST['sourceCommit'],
              'toolchain': versions, 'modelCalls': 0, 'modelApiRequests': 0, 'tasks': [],
              'harness': {p.name: sha(p.read_bytes()) for p in (HERE / 'manifest.json', HERE / 'trials.py', HERE / 'oracle.cjs')}}
    receipt_path = out / 'preflight.json'
    receipt_path.write_bytes(canonical(report))
    try:
        for name in selected:
            task = TASKS[name]
            seed, positive, held = (out / 'controls' / name / part for part in ('baseline', 'repaired', 'held'))
            for path, target, repaired in [(seed, False, False), (positive, True, True), (held, True, False)]:
                write_project(path, task, target=target, repaired=repaired)
            cache = out / 'package-cache' / name
            if offline_cache is not None:
                seed_locked_cache(task, offline_cache / name, cache)
                report['packageSource'] = 'OFFLINE_LOCKED_CONTENT'
            baseline = grade(seed, task, cache, target=False, offline=offline_cache is not None)
            repaired = grade(positive, task, cache, offline=offline_cache is not None)
            unchanged = grade(seed, task, cache)
            negative = grade(held, task, cache)
            rows = {'task': name, 'baseline': baseline, 'repaired': repaired, 'unchanged': unchanged, 'held': negative}
            report['tasks'].append(rows)
            receipt_path.write_bytes(canonical(report))
            if baseline['status'] != 'PASS' or repaired['status'] != 'PASS' or unchanged['status'] != 'FAIL' or negative['status'] != 'FAIL':
                raise ValueError('Oracle controls failed for ' + name)
            for repeat in range(1, MANIFEST['repeats'] + 1):
                for arm in MANIFEST['arms']:
                    write_project(out / 'workspaces' / f'{name}-r{repeat}-{arm}', task)
        assignments = []
        for name in selected:
            for repeat in range(1, MANIFEST['repeats'] + 1):
                order = MANIFEST['arms'] if repeat == 1 else list(reversed(MANIFEST['arms']))
                for arm in order:
                    identifier = f'{name}-r{repeat}-{arm}'
                    assignments.append({'id': identifier, 'task': name, 'repeat': repeat, 'arm': arm,
                                        'status': 'NOT_RUN', 'promptSha256': sha(prompt(TASKS[name]).encode()),
                                        'source': inventory(out / 'workspaces' / identifier)})
        plan = {**MANIFEST, 'tasks': [TASKS[name] for name in selected],
                'assignments': assignments, 'modelCalls': 0, 'modelApiRequests': 0,
                'status': 'PREPARED_NO_MODEL_RUNS', 'cachePolicy': 'A shared prepared npm cache exists per task; execution requires an independent copy per arm, fresh model sessions, and observed provider-cache usage, not assumed cold'}
        (out / 'plan.json').write_bytes(canonical(plan))
        report['status'] = 'PASS_NO_MODEL_PREFLIGHT'
        report['assignedRuns'] = len(assignments)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        report['status'], report['reason'] = 'FAIL', str(error)
    receipt_path.write_bytes(canonical(report))
    print(json.dumps({k: report[k] for k in ('status', 'modelCalls', 'modelApiRequests')}))
    if report['status'] != 'PASS_NO_MODEL_PREFLIGHT':
        raise SystemExit(report.get('reason', 'Preflight failed'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('--out', type=Path, required=True)
    prep.add_argument('--task', choices=TASKS, action='append')
    prep.add_argument('--offline-cache', type=Path, help='Directory of per-task npm caches with locked archives')
    score = commands.add_parser('grade')
    score.add_argument('--task', choices=TASKS, required=True)
    score.add_argument('--project', type=Path, required=True)
    score.add_argument('--cache', type=Path, required=True)
    score.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'prepare':
        prepare(args.out, args.task, offline_cache=args.offline_cache)
    else:
        result = grade(args.project, TASKS[args.task], args.cache)
        with args.receipt.open('xb') as stream:
            stream.write(canonical(result))
        print(json.dumps({'status': result['status'], 'task': args.task, 'modelCalls': 0}))
        if result['status'] != 'PASS':
            raise SystemExit(1)


if __name__ == '__main__':
    main()
