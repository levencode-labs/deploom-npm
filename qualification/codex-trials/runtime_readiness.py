"""No-model installed-MCP check, executed only in a network-none container."""
import hashlib
import json
import os
import shutil
from pathlib import Path
import sys


def main():
    request = json.load(sys.stdin)
    binding = request['binding']
    if os.environ.get('DEPLOOM_MCP_LOCAL_CACHE_ONLY') != '1' or os.environ.get('DEPLOOM_MCP_MIGRATION_OFFLINE') != '1':
        raise ValueError('Runtime readiness requires explicit cache-only policy')
    if (shutil.which('python') != str(Path(request['pythonExecutable']).parent / 'python')
            or shutil.which('deploom-workspace') != request['helperExecutable']):
        raise ValueError('Installed Skill Python or workspace helper is absent from the with-arm PATH')
    import deploom_mcp
    from deploom_mcp.installed_diagnostics import get_installed_state
    from deploom_mcp.shared_records import directory
    from deploom_mcp.shared_knowledge_batch import lookup_batch
    if not Path(deploom_mcp.__file__).resolve().is_relative_to('/deploom'):
        raise ValueError('MCP was not loaded from the sealed installed runtime')
    records = directory()
    if not records.is_absolute() or not records.is_relative_to('/deploom'):
        raise ValueError('MCP did not use the explicitly bound readonly records directory')
    if not all(os.statvfs(path).f_flag & os.ST_RDONLY for path in ('/deploom', records)):
        raise ValueError('The installed runtime and records mounts must be readonly')
    # The actual batch reader uses SQLite mode=ro&immutable=1, verifies the
    # production signature, freshness and requested shards, and hashes raw index
    # bytes into snapshotSha256. sourceSha256 is the separate corpus identity.
    state = get_installed_state(expected_core_revision=binding['coreCommit'])['runtime']
    if (state['loadingSource'] != 'INSTALLED_WHEEL' or state['status'] != 'READY'
            or state['coreRevision'] != binding['coreCommit'] or state['coreIntegrity'] != 'MATCHES_RELEASE_INVENTORY'):
        raise ValueError('Installed wheel or embedded Core identity is unqualified')
    response = lookup_batch(records, request['transitions'])
    if (not response.get('ok') or response.get('status') != 'ready' or response.get('snapshotSource') != 'verified-pages'
            or response.get('freshness') != 'FRESH' or response.get('snapshotSha256') != binding['knowledgeIndexSha256']
            or len(response.get('results', [])) != len(request['transitions'])
            or any(row.get('status') != 'found' or not row.get('knowledge') for row in response['results'])):
        raise ValueError('Signed offline edition, freshness or registered migration lookup is not ready')
    print(json.dumps({'status': 'PASS_INSTALLED_OFFLINE_MCP', 'modelCalls': 0, 'modelApiRequests': 0,
                      'indexSha256': response['snapshotSha256'], 'sourceSha256': response['sourceSha256'],
                      'snapshotSchema': response['snapshotSchema'], 'snapshotRevision': response['snapshotRevision'],
                      'freshness': response['freshness'], 'queriesFound': len(response['results']),
                      'runtimeReadonly': True,
                      'coreRevision': state['coreRevision'], 'mcpVersion': state['mcpVersion'],
                      'lookupSha256': hashlib.sha256(json.dumps(response, sort_keys=True, separators=(',', ':')).encode()).hexdigest()}))


if __name__ == '__main__':
    main()
