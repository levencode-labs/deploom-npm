'use strict';
// Read the selected installed runtime. Never call setup, recover, a lock, or refresh.
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { pythonBin, sitePackages, versionPattern, runtimeEnvironment } = require('./launch.cjs');
const clients = ['opencode', 'codex', 'claude'];

function readJson(file, limit = 16384) {
  const fd = fs.openSync(file, 'r');
  try {
    const buffer = Buffer.alloc(limit + 1);
    const size = fs.readSync(fd, buffer, 0, buffer.length, 0);
    if (size > limit) throw Error('Local metadata exceeds bound');
    return JSON.parse(buffer.subarray(0, size).toString('utf8'));
  } finally { fs.closeSync(fd); }
}

function expectedRelease(pkg, cliVersion) {
  const file = path.join(pkg, 'runtime-manifest.json');
  if (fs.existsSync(file)) {
    const value = readJson(file, 4000000);
    if (value.schema !== 1 || value.cliVersion !== cliVersion ||
        typeof value.mcpVersion !== 'string' || !versionPattern.test(value.mcpVersion) ||
        typeof value.coreRevision !== 'string' || !/^[a-f0-9]{40}$/.test(value.coreRevision) ||
        ('mcpWheelSha256' in value && (typeof value.mcpWheelSha256 !== 'string' || !/^[a-f0-9]{64}$/.test(value.mcpWheelSha256)))) {
      throw Error('Invalid packaged release metadata');
    }
    return { source: 'PACKAGED_RUNTIME_MANIFEST', mcpVersion: value.mcpVersion, coreRevision: value.coreRevision,
      wheelSha256: typeof value.mcpWheelSha256 === 'string' && /^[a-f0-9]{64}$/.test(value.mcpWheelSha256) ? value.mcpWheelSha256 : null };
  }
  let raw;
  try { raw = fs.readFileSync(path.join(pkg, 'bin/posix-requirements.txt'), 'utf8'); }
  catch (error) {
    if (error.code !== 'ENOENT') throw error;
    return { source: 'NOT_AVAILABLE', mcpVersion: null, coreRevision: null };
  }
  const entries = raw.split(/\r?\n/).filter(line => /^\s*deploom-mcp\b/.test(line));
  const match = entries.length === 1 && /^deploom-mcp @ https:\/\/github\.com\/levencode-labs\/deploom-mcp\/releases\/download\/v([0-9]+\.[0-9]+\.[0-9]+)\/deploom_mcp-\1-py3-none-any\.whl --hash=sha256:([a-f0-9]{64})$/.exec(entries[0]);
  if (!match) throw Error('Invalid packaged MCP lock');
  return { source: 'PACKAGED_MCP_LOCK', mcpVersion: match[1], coreRevision: null, wheelSha256: match[2] };
}

function diagnosticFailure(code, cli, selection, profiles) {
  return { ok: false, schemaVersion: 1, kind: 'installed-state', authority: 'DIAGNOSTIC_ONLY',
    readOnly: true, status: 'UNKNOWN', cli, selection, activeProfiles: profiles,
    runtime: { status: code }, sources: {}, selectedKnowledgeSnapshot: null,
    knowledgeStates: { prepared: { status: 'NOT_OBSERVED' }, published: { status: 'NOT_CHECKED' },
      local: { status: 'NOT_INSPECTED' } },
    nextActions: [{ code, action: code === 'RUNTIME_SELECTION_REQUIRED'
      ? 'Select one active profile with deploom diagnose --client codex|claude|opencode.'
      : code === 'RUNTIME_DIAGNOSTIC_UNSUPPORTED'
        ? 'Use a runtime supporting get_installed_state; this command does not install or upgrade it.'
        : 'Inspect the selected installation and repeat diagnostics after an explicitly authorized setup or repair.' }],
    requiresProjectVerification: true };
}

function installedState({ pkg, base, args, env = process.env }) {
  let json = false;
  let client = null;
  const query = {};
  for (let i = 0; i < args.length; i++) {
    if (args[i] === '--json' && !json) json = true;
    else if (args[i] === '--client' && client === null && clients.includes(args[i + 1])) client = args[++i];
    else if (['--package', '--from-version', '--to-version', '--manager'].includes(args[i]) &&
             query[args[i]] === undefined && args[i + 1] && !args[i + 1].startsWith('--')) query[args[i]] = args[++i];
    else throw Error('Usage: deploom diagnose [--json] [--client codex|claude|opencode] [--package name --from-version exact --to-version exact --manager npm|pnpm|yarn]');
  }
  if (Object.keys(query).length && (!query['--package'] || !query['--from-version'] || !query['--to-version'] ||
      (query['--manager'] && !['npm', 'pnpm', 'yarn'].includes(query['--manager'])))) {
    throw Error('Supply --package, --from-version and --to-version together; manager is npm, pnpm or yarn.');
  }
  const version = require(path.join(pkg, 'package.json')).version;
  const cli = { version, source: 'RUNNING_NPM_CLI' };
  const profiles = {};
  for (const name of clients) {
    try {
      const profile = path.join(base, 'clients', name);
      const active = readJson(path.join(profile, 'active.json'));
      profiles[name] = { version: typeof active.version === 'string' && versionPattern.test(active.version)
        ? active.version : null, pendingTransaction: fs.existsSync(path.join(profile, 'transaction.json')) };
    } catch (error) {
      if (error.code !== 'ENOENT') profiles[name] = { version: null, status: 'INVALID_PROFILE' };
    }
  }
  let selectedVersion = version;
  let source = 'CLI_VERSION_RUNTIME';
  if (client !== null) {
    selectedVersion = profiles[client]?.version || null;
    source = 'SELECTED_ACTIVE_PROFILE';
  } else if (Object.keys(profiles).length) {
    const versions = new Set(Object.values(profiles).map(row => row.version));
    selectedVersion = versions.size === 1 && !versions.has(null) ? [...versions][0] : null;
    source = 'COMMON_ACTIVE_PROFILE';
  }
  const selection = { source, client, version: selectedVersion };
  const fail = code => ({ report: diagnosticFailure(code, cli, selection, profiles), json, exitCode: 1 });
  if (selectedVersion === null) return fail(client === null ? 'RUNTIME_SELECTION_REQUIRED' : 'ACTIVE_PROFILE_UNAVAILABLE');
  const runtime = path.join(base, 'versions', selectedVersion);
  const python = pythonBin(runtime);
  if (!fs.existsSync(python)) return fail('RUNTIME_UNAVAILABLE');
  const diagnostic = path.join(sitePackages(runtime), 'deploom_mcp/installed_diagnostics.py');
  if (!fs.existsSync(diagnostic)) return fail('RUNTIME_DIAGNOSTIC_UNSUPPORTED');
  const runtimeEnv = runtimeEnvironment(base, selectedVersion, env);
  const argv = ['-I', '-B', '-m', 'deploom_mcp.installed_diagnostics', '--json', '--cli-version', version,
    '--osv-directory', runtimeEnv.DEPLOOM_MCP_OSV_DIR,
    '--records-directory', runtimeEnv.DEPLOOM_MCP_RECORDS_DIR];
  let expected;
  try { expected = selectedVersion === version ? expectedRelease(pkg, version) : { source: 'NOT_AVAILABLE_FOR_SELECTED_PROFILE', mcpVersion: null, coreRevision: null }; }
  catch { return fail('PACKAGED_RELEASE_METADATA_INVALID'); }
  if (expected.mcpVersion) argv.push('--expected-mcp-version', expected.mcpVersion);
  if (expected.coreRevision) argv.push('--expected-core-revision', expected.coreRevision);
  for (const [flag, value] of Object.entries(query)) argv.push(flag, value);
  let raw, exitCode = 0;
  try {
    raw = execFileSync(python, argv, { encoding: 'utf8', maxBuffer: 65536, timeout: 30000,
      windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'], env: runtimeEnv });
  } catch (error) {
    if (![1, 2].includes(error.status) || !error.stdout) return fail('RUNTIME_DIAGNOSTIC_FAILED');
    raw = String(error.stdout);
    exitCode = error.status;
  }
  try {
    const report = JSON.parse(raw);
    if (report?.kind !== 'installed-state' || report.schemaVersion !== 1 || report.readOnly !== true ||
        typeof report.runtime !== 'object' || typeof report.sources !== 'object' || !Array.isArray(report.nextActions)) {
      return fail('RUNTIME_DIAGNOSTIC_INVALID');
    }
    // Older pinned runtimes can verify local signatures without reporting the rollout comparison.
    if (report.knowledgeStates && !report.knowledgeStates.comparison) {
      const row = report.selectedKnowledgeSnapshot;
      const supported = report.runtime.supportedKnowledgeSchemas;
      const enabled = report.knowledgePolicy?.cachedKnowledgeEnabled !== false;
      const comparable = enabled && row?.status === 'READY' && row.signatureVerified === true &&
        [2, 3, 4].includes(row.schema) && Number.isSafeInteger(row.revision) && row.revision >= 0;
      const referenceRevision = 108;
      const status = !comparable ? 'NOT_COMPARABLE' : row.revision < referenceRevision
        ? 'BEHIND' : row.revision === referenceRevision ? 'AT_BASELINE' : 'NEWER_THAN_BASELINE';
      const typedReader = !Array.isArray(supported) ? 'UNKNOWN' :
        !supported.includes(4) ? 'READER_UPGRADE_REQUIRED' : !enabled ? 'DISABLED_BY_POLICY' :
        row?.schema === 4 ? 'ACTIVE' : report.sources.knowledgeV4?.reason === 'TYPED_READER_NOT_ACTIVATED'
          ? 'NOT_ACTIVATED' : 'UNAVAILABLE';
      report.knowledgeStates.comparison = { reference: 'ROLLOUT_BASELINE', referenceRevision, status,
        revisionGap: comparable ? Math.max(0, referenceRevision - row.revision) : null,
        typedReader, publisher: 'NOT_CHECKED' };
      if (enabled && typedReader === 'READER_UPGRADE_REQUIRED') report.nextActions.push({
        code: 'CHECK_KNOWLEDGE_READER', action: 'Check the active profile and restart the client after upgrading the reader.' });
      if (typedReader === 'NOT_ACTIVATED') report.nextActions.push({ code: 'TYPED_READER_NOT_ACTIVATED',
        action: 'For typed evidence, explicitly opt in to v4 during an authorized cache refresh.' });
      if (status === 'BEHIND') report.nextActions.push({ code: 'KNOWLEDGE_BEHIND_BASELINE',
        action: 'Check the last refresh and host policy. The local revision predates the rollout baseline.' });
    }
    report.cli = cli;
    report.selection = selection;
    report.activeProfiles = profiles;
    report.expectedRelease = expected;
    if (expected.wheelSha256) {
      report.runtime.expectedPins ||= {};
      const observed = report.runtime.installOrigin?.archiveSha256;
      report.runtime.expectedPins.wheel = !observed ? 'NOT_OBSERVED' :
        observed === expected.wheelSha256 ? 'MATCH' : 'MISMATCH';
      if (observed && observed !== expected.wheelSha256) {
        report.ok = false;
        report.status = 'INCOMPATIBLE';
        report.runtime.status = 'INCOMPATIBLE';
        report.runtime.reasons = [...(report.runtime.reasons || []), 'CLI_MCP_WHEEL_DIGEST_MISMATCH'];
        report.nextActions.push({ code: 'CLI_MCP_WHEEL_DIGEST_MISMATCH',
          action: 'Compare the installed archive digest with the selected package release before acceptance.' });
        exitCode = 2;
      }
    }
    return { report, json, exitCode: report.ok ? exitCode : Math.max(1, exitCode) };
  } catch { return fail('RUNTIME_DIAGNOSTIC_INVALID'); }
}

function humanReadable(report) {
  const timestamp = value => {
    if (typeof value !== 'number') return String(value);
    const date = new Date(value * 1000);
    return Number.isFinite(date.getTime()) ? `${date.toISOString()} (${value} Unix seconds)` : 'NOT_OBSERVED';
  };
  const r = report.runtime;
  const lines = [`DepLoom installed state: ${report.status}`,
    `CLI ${report.cli.version}; selected runtime ${report.selection.version || 'unknown'} (${report.selection.source})`,
    `MCP ${r.mcpVersion || 'unknown'}; Core ${r.coreVersion || 'unknown'}; ${r.loadingSource || r.status}`];
  lines.push(`Interpreter slot ${r.installedSlot || 'NOT_OBSERVED'} on ${r.platformProfile || 'NOT_OBSERVED'}`);
  lines.push(`Install origin: ${r.installOrigin?.kind || 'UNKNOWN'} (installer metadata; publication not checked)`);
  if (r.coreRevision) lines.push(`Core pin: ${r.coreRevision} (${r.coreIntegrity})`);
  if (r.skill) lines.push(`Skill: ${r.skill.contractVersion || 'unknown'} / ${r.skill.status}; client activation NOT_OBSERVED`);
  for (const key of ['revision', 'manifestSha256', 'archiveSha256']) {
    if (r.sourceIdentity?.[key]) lines.push(`Runtime ${key}: ${r.sourceIdentity[key]}`);
  }
  for (const [name, row] of Object.entries(report.sources)) {
    const id = row.revision === undefined ? (row.edition || '') : `revision ${row.revision}`;
    lines.push(`${name}: ${row.status} ${id}; ${row.freshness || row.reason || 'unknown'}; last refresh ${row.lastRefresh?.status || 'NOT_RECORDED'}`);
    if (row.dimensions) {
      const d = row.dimensions;
      lines.push(`  Signature ${d.signature}; freshness ${d.freshness}; completeness ${d.completeness}; scope ${d.scope}`);
      lines.push(`  Signature scope ${d.signatureScope || 'NOT_OBSERVED'}; publication signature ${d.publicationSignature || 'NOT_OBSERVED'}`);
      lines.push(`  ${row.diagnosis.explanation}`);
    }
    for (const key of ['issuedAt', 'publishedAt', 'expiresAt', 'checkedAt']) {
      if (row[key] !== undefined) lines.push(`  ${key}: ${timestamp(row[key])}`);
    }
    if (row.coverage) {
      const c = row.coverage;
      lines.push(`  Coverage: ${c.packages ?? 'unknown'} packages; declared managers ${(c.declaredManagers || []).join(', ') || 'NOT_DECLARED'}`);
      lines.push(`  Evidence levels: ${JSON.stringify(c.evidenceLevels || {})}`);
      lines.push(`  Native platform coverage ${c.nativePlatformCoverage || 'NOT_INFERRED'}; browser coverage ${c.browserCoverage || 'NOT_INFERRED'}; recipient verification ${c.recipientVerification || 'REQUIRED'}`);
    }
    for (const key of ['attemptedAt', 'lastSuccessAt']) {
      if (Number.isSafeInteger(row.lastRefresh?.[key])) lines.push(`  ${key}: ${timestamp(row.lastRefresh[key])}`);
    }
    const reason = row.lastRefresh?.reason;
    if (typeof reason === 'string' && /^[A-Z][A-Z_]{0,63}$/.test(reason)) lines.push(`  Last refresh reason: ${reason}`);
    const {lastFailureAt, lastFailureReason, lastFailureHttpStatus} = row.lastRefresh || {};
    if ((!reason || reason === 'REFRESH_DISABLED_BY_POLICY') && Number.isSafeInteger(lastFailureAt) &&
        typeof lastFailureReason === 'string' && /^[A-Z][A-Z_]{0,63}$/.test(lastFailureReason)) {
      const http = Number.isInteger(lastFailureHttpStatus) ? ` / HTTP ${lastFailureHttpStatus}` : '';
      lines.push(`  Last failure: ${lastFailureReason}${http} at ${timestamp(lastFailureAt)}`);
    }
    const failure = row.lastRefresh?.observations?.failure;
    if (failure) lines.push(`  Last attempt: ${failure.category} / ${failure.mechanism}${failure.httpStatus === undefined ? '' : ` / HTTP ${failure.httpStatus}`}`);
  }
  if (report.knowledgeQuery) {
    lines.push(`Knowledge query: ${report.knowledgeQuery.diagnosis.code}; ${report.knowledgeQuery.diagnosis.explanation}`);
    if (report.knowledgeQuery.diagnosis.nextAction) lines.push(`Next: ${report.knowledgeQuery.diagnosis.nextAction}`);
  }
  for (const [name, row] of Object.entries(report.activeProfiles)) {
    lines.push(`${name}: ${row.version || 'unknown'}${row.pendingTransaction ? ' (pending recovery; unchanged)' : ''}`);
  }
  const comparison = report.knowledgeStates?.comparison;
  if (comparison) {
    lines.push(`Knowledge baseline r${comparison.referenceRevision}: ${comparison.status}. Typed reader: ${comparison.typedReader}.`);
  }
  lines.push('Publisher current edition: not checked. Prepared corpus: not observed.');
  lines.push(...report.nextActions.map(item => `Next: ${item.action}`));
  lines.push('Project verification is still required: check conditions, build, tests and affected user flows.');
  return lines.join('\n');
}

module.exports = { installedState, humanReadable };
