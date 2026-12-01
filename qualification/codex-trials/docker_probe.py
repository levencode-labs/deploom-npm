"""Exercise Docker with a synthetic CLI in network-disabled containers.

Build FROM scratch using the exact native Node/npm binaries already qualified by
the existing workflow. No container registry, Codex installation or credential
is needed. Host preparation may download the exact public npm archives in the
fixture locks. No model is called. The resulting local image ID is immutable
and labelled synthetic.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import docker_runner as runner
import image_builder
import trials
import usage


def build_image(destination):
    context, root = image_builder.stage_base(destination)
    codex = root / 'usr/local/bin/codex'
    shutil.copy2(runner.HERE / 'synthetic_codex.cjs', codex)
    codex.chmod(0o755)
    return image_builder.finish(context, destination, 'synthetic')


def fake_runtime(destination):
    root = destination / 'runtime'
    root.mkdir()
    (root / 'skill').mkdir()
    (root / 'skill/SKILL.md').write_text('---\nname: synthetic-probe\ndescription: No-model boundary control.\n---\n**Contract version: 1.0.0.**\nSynthetic fixture only.\n')
    (root / 'mcp').write_text('#!/bin/sh\nexit 0\n')
    (root / 'mcp').chmod(0o755)
    for alias in ('python', 'deploom-workspace'):
        shutil.copy2(root / 'mcp', root / alias)
    artifacts = {}
    binding = {'mcpCommit': '1' * 40, 'coreCommit': '2' * 40}
    for key in sorted(runner.ARTIFACTS):
        path = root / (key + '.fixture')
        path.write_text('synthetic public artifact: ' + key + '\n')
        artifacts[key] = path.name
        binding[key] = runner.digest(path)
    skill_files = {'SKILL.md': runner.digest(root / 'skill/SKILL.md')}
    binding['skillBundleSha256'] = usage.digest(json.dumps(skill_files, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode())
    runner.write_new(root / 'skill/contract.json', {'schemaVersion': 1, 'name': 'synthetic-probe', 'contractVersion': '1.0.0',
                                                   'files': skill_files, 'bundleSha256': binding['skillBundleSha256']})
    (root / 'records').mkdir()
    (root / 'records/synthetic.sqlite').write_text('synthetic, never used as production readiness')
    (root / 'osv').mkdir()
    metadata = destination / 'runtime-metadata.json'
    runner.write_new(metadata, {'schema': 1, 'runtimeBinding': binding, 'artifacts': artifacts,
                                'mcpCommand': ['/deploom/mcp'], 'pythonExecutable': '/deploom/mcp',
                                'helperExecutable': '/deploom/deploom-workspace', 'skillDirectory': 'skill',
                                'recordsDirectory': 'records', 'osvDirectory': 'osv'})
    seal = runner.seal_runtime(root, metadata)
    return root, binding, seal['runtimeManifestSha256']


def ledger_configuration(binding, seconds=30):
    return {'model': 'synthetic-no-model', 'acknowledgeSoftLimits': True,
            'pricing': {'model': 'synthetic-no-model', 'currency': 'USD',
                        'source': 'https://example.invalid/synthetic-no-model-rates',
                        'checkedAt': '2026-12-01T00:00:00Z', 'inputPerMillion': '1',
                        'cachedInputPerMillion': '0.1', 'outputPerMillion': '3'},
            'limits': {'inputTokensSoft': 100, 'outputTokensSoft': 100, 'toolCalls': 20, 'wallSeconds': seconds},
            'reserveUsdPerRun': '0.1', 'maxEstimatedUsd': '1', 'runtimeBinding': binding}


def probe(output):
    output = output.absolute()
    output.mkdir(parents=True, exist_ok=False)
    report = {'schema': 1, 'status': 'RUNNING', 'modelCalls': 0, 'modelApiRequests': 0, 'checks': {}}
    try:
        image = build_image(output)
        runtime, binding, sealed = fake_runtime(output)
        config = {'schema': 1, 'image': image, 'runtimeRoot': str(runtime), 'runtimeManifestSha256': sealed, 'reasoningEffort': 'medium'}
        config_path = output / 'executor.json'
        runner.write_new(config_path, config)
        docker = runner.Docker(config)
        report['image'] = docker.inspect_image(True)
        report['toolchain'] = docker.toolchain()
        report['checks']['exactSyntheticImageAndToolchain'] = 'PASS'
        prepared = output / 'prepared'
        trials.prepare(prepared, selected=['chalk'])
        configuration = output / 'usage.json'
        runner.write_new(configuration, ledger_configuration(binding))
        ledger = output / 'ledger'
        usage.init(prepared / 'plan.json', configuration, ledger)
        runner.registration(ledger, config_path, synthetic=True)
        for arm in ('without-deploom', 'with-deploom'):
            result = runner.attempt(prepared, ledger, 'chalk-r1-' + arm, output / ('attempt-' + arm), synthetic=True)
            if result['status'] != 'PASS':
                raise ValueError('Synthetic complete execution and independent grade failed: ' + arm)
        report['checks']['bothArmsWithIndependentContainerGrading'] = 'PASS'
        report['usage'] = usage.summary(ledger)
        # Inspect actual boundary behavior, not an adapter's self-attestation.
        canary = output / 'host-only-canary'
        canary.write_text('host-only-' + os.urandom(16).hex())
        workspace, cache = output / 'boundary-workspace', output / 'boundary-cache'
        workspace.mkdir(); cache.mkdir()
        program = ("const fs=require('node:fs');let readonly=false;try{fs.writeFileSync('/deploom/mcp','changed')}catch{readonly=true;}"
                   + "const checks={runtimePresent:fs.existsSync('/deploom/mcp'),runtimeReadonly:readonly,"
                   + "hostCanaryHidden:!fs.existsSync(" + json.dumps(str(canary)) + "),"
                   + "dockerSocketHidden:!fs.existsSync('/var/run/docker.sock'),"
                   + "evaluatorHidden:!fs.existsSync('/evaluator'),ledgerHidden:!fs.existsSync('/ledger'),"
                   + "credentialAbsent:!process.env.OPENAI_API_KEY&&!fs.existsSync('/codex/auth.json')};"
                   + "console.log(JSON.stringify(checks));if(Object.values(checks).some(v=>!v))process.exit(1)")
        row, stdout, _ = docker.execute([runner.BINARIES['node'], '-e', program],
                                        mounts=[(workspace, '/workspace', False), (cache, '/cache', False), (runtime, '/deploom', True)])
        if row['exitCode'] or row.get('refusal'):
            raise ValueError('Actual filesystem boundary probe failed')
        report['checks']['readonlyAndHiddenHostInputs'] = json.loads(stdout)
        row, _, _ = docker.execute([runner.BINARIES['node'], '-e', "if(require('node:fs').existsSync('/deploom'))process.exit(1)"],
                                    mounts=[(workspace, '/workspace', False), (cache, '/cache', False)])
        if row['exitCode'] or row.get('refusal'):
            raise ValueError('The baseline unexpectedly sees the runtime')
        report['checks']['baselineHasNoRuntimeMount'] = 'PASS'
        # An independently owned, unrelated container must survive trial cleanup.
        unrelated = 'deploom-unrelated-' + os.urandom(8).hex()
        docker.control(['run', '--detach', '--network', 'none', '--name', unrelated, '--entrypoint', runner.BINARIES['node'],
                        image, '-e', 'setInterval(()=>{},1000)'])
        try:
            short_config = output / 'timeout-usage.json'
            runner.write_new(short_config, ledger_configuration(binding, seconds=3))
            timeout_ledger = output / 'timeout-ledger'
            usage.init(prepared / 'plan.json', short_config, timeout_ledger)
            runner.registration(timeout_ledger, config_path, synthetic=True)
            result = runner.attempt(prepared, timeout_ledger, 'chalk-r1-without-deploom', output / 'timeout-attempt', synthetic=True, synthetic_action='hang')
            execution = runner.read_json(output / 'timeout-attempt/execution.json')
            state = json.loads(docker.control(['container', 'inspect', unrelated]).stdout)[0]
            if (result['status'] != 'FAIL' or result['estimatedCostUsd'] is not None
                    or not usage.summary(timeout_ledger)['admissionBlocked']
                    or execution.get('refusal') != 'CONTAINER_DEADLINE'
                    or execution['cleanup']['status'] != 'PASS' or not state['State']['Running']):
                raise ValueError('Deadline cleanup or retained unknown-cost accounting failed')
            report['checks']['deadlineKillsOwnedTreeAndPreservesUnrelated'] = 'PASS'
            report['checks']['unknownCostBlocksAnotherAttempt'] = 'PASS'
        finally:
            if docker.remove(unrelated)['status'] != 'PASS':
                raise ValueError('Probe could not clean up its unrelated control container')
        row, _, _ = docker.execute([runner.BINARIES['node'], '-e', "process.stdout.write('x'.repeat(3*1024*1024))"], output_limit=1024*1024)
        if row.get('refusal') != 'CONTAINER_OUTPUT_LIMIT' or row['cleanup']['status'] != 'PASS':
            raise ValueError('Output bound or cleanup failed')
        report['checks']['boundedOutputWithCleanup'] = 'PASS'
        report['status'] = 'PASS_NO_MODEL_DOCKER'
    except BaseException as error:
        report['status'] = 'FAIL'
        report['reason'] = str(error)
        raise
    finally:
        runner.write_new(output / 'docker-probe.json', report)
        print(json.dumps({key: report[key] for key in ('status', 'modelCalls', 'modelApiRequests')}))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    probe(parser.parse_args().out)
