"""One bounded no-model comparison of host and unchanged Docker namespace gates.

This never changes sysctls, capabilities, seccomp, AppArmor or sandbox policy.
It is diagnosis only: its results cannot authorize paid execution.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess

import docker_runner as runner

PROBES = {'clone_user', 'clone_user_mount', 'clone_user_mount_pid_ipc_net',
          'unshare_user', 'unshare_user_mount_pid_ipc_net', 'clone3_user', 'netlink_route_socket'}


def parse(data):
    result = {'facts': {}, 'probes': {}}
    for line in data.decode('utf-8').splitlines():
        item = json.loads(line)
        if item.get('type') == 'fact':
            key, value, target = item['key'], item['value'], result['facts']
        elif item.get('type') == 'probe' and item.get('name') in PROBES and type(item.get('errno')) is int and item['errno'] >= 0:
            key, value, target = item['name'], item['errno'], result['probes']
        else:
            raise ValueError('Unexpected namespace observation')
        if key in target:
            raise ValueError('Repeated namespace observation')
        target[key] = value
    if set(result['probes']) != PROBES or result['facts'].get('NoNewPrivs') != '1':
        raise ValueError('Incomplete namespace observation')
    return result


def classify(host, container):
    if host['facts'].get('kernelRelease') != container['facts'].get('kernelRelease'):
        return 'HOST_KERNEL_DIFFERS_NO_DIRECT_COMPARISON'
    changed = [name for name in PROBES if host['probes'][name] == 0 and container['probes'][name] != 0]
    if changed:
        return 'CONTAINER_BOUNDARY_ADDS_DENIAL_MECHANISM_UNATTRIBUTED'
    if any(host['probes'][name] != 0 for name in ('clone_user', 'unshare_user')):
        return 'HOST_NAMESPACE_PRIMITIVE_ALREADY_DENIED_CONTAINER_CAUSE_NOT_EXCLUDED'
    return 'NO_ADDITIONAL_DENIAL_OBSERVED_FULL_NATIVE_SANDBOX_STILL_UNPROVEN'


def host_command(argv, output, label, timeout=30):
    # No inherited auth/env/config; a separate process group bounds child cleanup.
    with (output / (label + '.stdout')).open('wb') as stdout, (output / (label + '.stderr')).open('wb') as stderr:
        process = subprocess.Popen(argv, env={'PATH': '/usr/bin:/bin', 'LANG': 'C'},
                                   stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, start_new_session=True)
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL); process.wait(timeout=5)
            raise ValueError('Bounded host namespace diagnostic timed out')
    for suffix in ('stdout', 'stderr'):
        if (output / (label + '.' + suffix)).stat().st_size > 65536:
            raise ValueError('Namespace diagnostic exceeded its output bound')
    if code:
        raise ValueError('Namespace diagnostic command failed: ' + label)
    return (output / (label + '.stdout')).read_bytes()


def run(image_file, output):
    if os.name == 'nt' or platform.machine().lower() not in ('x86_64', 'amd64') or os.getuid() == 0 or os.geteuid() == 0:
        raise ValueError('This diagnostic requires the non-root Linux x64 build host')
    output = output.absolute(); output.mkdir(parents=True, exist_ok=False)
    report = {'schema': 1, 'status': 'DIAGNOSTIC_INCOMPLETE', 'modelCalls': 0, 'modelApiRequests': 0,
              'productionAcceptance': False, 'policyChanged': False,
              'priorFailureRun': 46657576624}
    try:
        source = runner.HERE / 'namespace_probe.c'
        compiler = shutil.which('cc')
        if compiler is None:
            raise ValueError('A local C compiler is required for the diagnostic only')
        executable = output / 'namespace-probe'
        report['sourceSha256'] = runner.digest(source)
        report['compilerSha256'] = runner.digest(Path(compiler).resolve())
        host_command([compiler, '-O2', '-Wall', '-Wextra', '-Werror', '-static', str(source), '-o', str(executable)], output, 'compile')
        report['probeSha256'] = runner.digest(executable)
        host = parse(host_command([str(executable)], output, 'host'))
        report['host'] = host
        docker = runner.Docker({'image': runner.regular(image_file).read_text().strip()})
        report['image'] = docker.inspect_image(False)
        info = json.loads(docker.control(['info', '--format', '{{json .}}']).stdout)
        report['daemon'] = {key: info.get(key) for key in ('ServerVersion', 'KernelVersion', 'OperatingSystem', 'OSType', 'Architecture', 'SecurityOptions', 'DefaultRuntime')}
        versions = json.loads(docker.control(['version', '--format', '{{json .}}']).stdout)
        report['clientServerVersion'] = {side: {key: values.get(key) for key in
            ('Version', 'ApiVersion', 'MinAPIVersion', 'GitCommit', 'GoVersion', 'Os', 'Arch', 'KernelVersion')}
            for side, values in versions.items() if side in ('Client', 'Server') and isinstance(values, dict)}
        row, stdout, stderr = docker.execute(['/namespace-probe'], mounts=[(executable, '/namespace-probe', True)],
                                             timeout=15, output_limit=65536)
        report['containerExecution'] = row
        (output / 'container.stdout').write_bytes(stdout); (output / 'container.stderr').write_bytes(stderr)
        if row['exitCode'] or row.get('refusal') or row['cleanup']['status'] != 'PASS':
            raise ValueError('Container primitive probe or cleanup was not confirmed')
        container = parse(stdout); report['container'] = container
        report['classification'] = classify(host, container)
        report['status'] = 'DIAGNOSTIC_COMPLETE_NOT_RUNTIME_ACCEPTANCE'
    except BaseException as error:
        report['error'] = type(error).__name__ + ': ' + str(error)
        raise
    finally:
        runner.write_new(output / 'namespace-diagnostics.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image-id', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.image_id, args.out)))
