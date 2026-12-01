"""Account for externally launched Codex trials; never launch a model or read auth.

Reservations limit admission of additional runs. Native Codex token telemetry is
observational and cannot impose a hard API spending cap on an in-flight turn.
Unknown, interrupted and over-budget attempts keep their reservation and block
further admission until explicitly reconciled outside this pre-model workflow.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re

PRESENTATIONAL = {'agent_message', 'reasoning', 'plan', 'todo_list', 'user_message'}
TOOLS = {'command_execution', 'mcp_tool_call', 'file_change', 'web_search', 'collab_tool_call', 'dynamic_tool_call'}
KNOWN_EVENTS = {'thread.started', 'turn.started', 'turn.completed', 'turn.failed', 'error', 'item.started', 'item.completed', 'item.updated'}


def canonical(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def money(value):
    if isinstance(value, bool):
        raise ValueError('Boolean is not a budget')
    try:
        result = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError('Invalid budget') from error
    if not result.is_finite() or result < 0:
        raise ValueError('Budget must be finite and nonnegative')
    return result


def pricing(value, model):
    if not isinstance(value, dict) or value.get('model') != model or value.get('currency') != 'USD':
        raise ValueError('Pricing must bind the exact selected model and currency')
    if not isinstance(value.get('source'), str) or not value['source'].startswith('https://'):
        raise ValueError('Retain the checked pricing source')
    if not isinstance(value.get('checkedAt'), str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', value['checkedAt']):
        raise ValueError('Retain the pricing snapshot time')
    rates = {key: money(value.get(key)) for key in ('inputPerMillion', 'cachedInputPerMillion', 'outputPerMillion')}
    if rates['cachedInputPerMillion'] > rates['inputPerMillion'] or rates['inputPerMillion'] == 0 or rates['outputPerMillion'] == 0:
        raise ValueError('Invalid model rates')
    return rates


def estimate(usage, rates):
    if usage is None or any(usage.get(key) is None for key in ('inputTokens', 'cachedInputTokens', 'outputTokens')):
        return None
    total = ((usage['inputTokens'] - usage['cachedInputTokens']) * rates['inputPerMillion']
             + usage['cachedInputTokens'] * rates['cachedInputPerMillion']
             + usage['outputTokens'] * rates['outputPerMillion']) / Decimal(1_000_000)
    return str(total)


def telemetry(path):
    """Strict Codex exec --json metadata accounting, with no raw prompts retained."""
    threads, started, completed, tool_ids, tools, errors = set(), 0, 0, set(), {}, []
    item_types = {}
    thread_events, phase, complete_hash = 0, 'initial', True
    usage = None
    raw_hash = hashlib.sha256()
    total = 0
    with path.open('rb') as stream:
        while line := stream.readline(2_000_001):
            total += len(line)
            raw_hash.update(line)
            if len(line) > 2_000_000 or total > 64 * 1024 * 1024:
                errors.append('TELEMETRY_LIMIT_EXCEEDED')
                complete_hash = False
                break
            try:
                event = json.loads(line)
            except (ValueError, UnicodeError):
                errors.append('MALFORMED_NATIVE_EVENT')
                continue
            if not isinstance(event, dict) or event.get('type') not in KNOWN_EVENTS:
                errors.append('UNSUPPORTED_NATIVE_EVENT')
                continue
            kind = event['type']
            if kind == 'thread.started':
                thread_events += 1
                if phase != 'initial':
                    errors.append('INVALID_NATIVE_EVENT_ORDER')
                phase = 'thread'
                identifier = event.get('thread_id')
                if not isinstance(identifier, str) or not re.fullmatch(r'[A-Za-z0-9-]{10,100}', identifier):
                    errors.append('INVALID_NATIVE_THREAD_ID')
                else:
                    threads.add(identifier)
            elif kind == 'turn.started':
                if phase != 'thread':
                    errors.append('INVALID_NATIVE_EVENT_ORDER')
                phase = 'turn'
                started += 1
            elif kind == 'turn.completed':
                if phase != 'turn':
                    errors.append('INVALID_NATIVE_EVENT_ORDER')
                phase = 'done'
                completed += 1
                native = event.get('usage', {})
                fields = {'inputTokens': 'input_tokens', 'cachedInputTokens': 'cached_input_tokens', 'outputTokens': 'output_tokens'}
                candidate = {key: native.get(name) for key, name in fields.items()} if isinstance(native, dict) else {}
                if any(type(candidate.get(key)) is not int or candidate[key] < 0 for key in fields):
                    errors.append('NATIVE_USAGE_NOT_REPORTED')
                elif candidate['cachedInputTokens'] > candidate['inputTokens']:
                    errors.append('INVALID_NATIVE_USAGE_BREAKDOWN')
                else:
                    usage = candidate
            elif kind in ('turn.failed', 'error'):
                errors.append('NATIVE_TURN_FAILED')
                phase = 'failed'
            elif kind in ('item.started', 'item.completed', 'item.updated'):
                if phase != 'turn':
                    errors.append('INVALID_NATIVE_EVENT_ORDER')
                item = event.get('item')
                if (not isinstance(item, dict) or not isinstance(item.get('id'), str) or not item['id']
                        or not isinstance(item.get('type'), str) or not item['type']):
                    errors.append('INVALID_NATIVE_ITEM')
                    continue
                if item['id'] in item_types and item_types[item['id']] != item['type']:
                    errors.append('CONTRADICTORY_NATIVE_ITEM_TYPE')
                item_types[item['id']] = item['type']
                if item['type'] not in PRESENTATIONAL and item['id'] not in tool_ids:
                    tool_ids.add(item['id'])
                    category = item['type'] if item['type'] in TOOLS else 'unknown_tool_type'
                    tools[category] = tools.get(category, 0) + 1
    if len(threads) != 1 or thread_events != 1 or started != 1 or completed != 1 or phase != 'done':
        errors.append('EXPECTED_ONE_NATIVE_THREAD_AND_TURN')
    if usage is None:
        errors.append('NATIVE_USAGE_NOT_REPORTED')
    if errors:
        # A partial turn is never assigned zero cost or extrapolated as complete.
        usage = None
    return {'nativeThreadIds': sorted(threads), 'eventSha256': raw_hash.hexdigest(), 'eventBytes': total,
            'eventHashScope': 'COMPLETE_FILE' if complete_hash else 'OBSERVED_PREFIX',
            'nativeUsage': usage, 'toolCalls': tools, 'toolCallTotal': len(tool_ids),
            'errors': sorted(set(errors)), 'status': 'COMPLETE' if not errors else 'UNKNOWN',
            'nativeBillingUsd': None, 'hardTokenCapSupported': False}


def init(plan_path, config_path, destination):
    plan_raw, config_raw = plan_path.read_bytes(), config_path.read_bytes()
    plan, config = json.loads(plan_raw), json.loads(config_raw)
    if plan.get('status') != 'PREPARED_NO_MODEL_RUNS' or plan.get('modelCalls') != 0:
        raise ValueError('Use the fresh, no-model prepared plan')
    model = config.get('model')
    if not isinstance(model, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', model):
        raise ValueError('Select the exact model before registering a budget')
    rates = pricing(config.get('pricing'), model)
    limits = config.get('limits', {})
    for key in ('inputTokensSoft', 'outputTokensSoft', 'toolCalls', 'wallSeconds'):
        if type(limits.get(key)) is not int or limits[key] <= 0:
            raise ValueError('Explicit positive per-run limits are required')
    reservation = money(config.get('reserveUsdPerRun'))
    maximum = money(config.get('maxEstimatedUsd'))
    worst = Decimal(estimate({'inputTokens': limits['inputTokensSoft'], 'cachedInputTokens': 0,
                             'outputTokens': limits['outputTokensSoft']}, rates))
    if reservation < worst or maximum < reservation:
        raise ValueError('Reservation cannot cover the registered token limits')
    if config.get('acknowledgeSoftLimits') is not True:
        raise ValueError('Native token limits are soft; an in-flight request can overshoot')
    binding = config.get('runtimeBinding', {})
    required = {'npmArchiveSha256': 64, 'mcpWheelSha256': 64, 'mcpCommit': 40, 'coreCommit': 40,
                'knowledgeIndexSha256': 64, 'skillBundleSha256': 64}
    if any(not isinstance(binding.get(key), str) or not re.fullmatch('[a-f0-9]{' + str(length) + '}', binding[key]) for key, length in required.items()):
        raise ValueError('Bind exact qualified runtime, Skill and knowledge inputs before model trials')
    task_ids = [row.get('id') for row in plan.get('tasks', [])]
    if (not task_ids or len(task_ids) != len(set(task_ids))
            or any(not isinstance(value, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,60}', value) for value in task_ids)
            or plan.get('arms') != ['without-deploom', 'with-deploom']
            or type(plan.get('repeats')) is not int or not 1 <= plan['repeats'] <= 10):
        raise ValueError('Invalid registered task/arm/repetition matrix')
    combinations = {(task, arm, repeat): f'{task}-r{repeat}-{arm}' for task in task_ids
                    for arm in plan['arms'] for repeat in range(1, plan['repeats'] + 1)}
    rows = plan.get('assignments', [])
    if len(rows) != len(combinations):
        raise ValueError('Plan assignments are incomplete')
    seen = set()
    for row in rows:
        if type(row.get('repeat')) is not int:
            raise ValueError('Assignment repetition must be an integer')
        key = (row.get('task'), row.get('arm'), row.get('repeat'))
        if key not in combinations or row.get('id') != combinations[key] or key in seen:
            raise ValueError('Assignment identity or matrix combination is invalid')
        seen.add(key)
    if seen != set(combinations) or any(row.get('status') != 'NOT_RUN' for row in rows):
        raise ValueError('A plan must contain unique unstarted assignments')
    destination.mkdir(parents=True, exist_ok=False)
    ledger = {'schema': 1, 'planSha256': digest(plan_raw), 'configurationSha256': digest(config_raw),
              'model': model, 'configuration': config, 'assignments': {row['id']: row for row in rows},
              'attempts': {}, 'apiRequestsByThisHarness': 0, 'admissionBlocked': False,
              'limitsScope': 'Admission reservations and observed telemetry; not a hard in-flight API spending cap'}
    (destination / 'ledger.json').write_bytes(canonical(ledger))
    return ledger


@contextmanager
def locked(directory):
    gate = directory / '.ledger-lock'
    gate.mkdir()
    try:
        ledger = json.loads((directory / 'ledger.json').read_bytes())
        yield ledger
        temporary = directory / 'ledger-next.json'
        with temporary.open('xb') as stream:
            stream.write(canonical(ledger))
        temporary.replace(directory / 'ledger.json')
    finally:
        gate.rmdir()


def reserve(directory, identifier):
    with locked(directory) as ledger:
        if identifier not in ledger['assignments'] or identifier in ledger['attempts']:
            raise ValueError('Unknown assignment or retained attempt; automatic retries are forbidden')
        if ledger['admissionBlocked'] or any(row['status'] == 'RESERVED' for row in ledger['attempts'].values()):
            raise ValueError('Resolve the prior attempt before admitting another run')
        config = ledger['configuration']
        held = sum((money(row['chargedEstimateOrReservationUsd']) for row in ledger['attempts'].values()), Decimal(0))
        amount = money(config['reserveUsdPerRun'])
        if held + amount > money(config['maxEstimatedUsd']):
            raise ValueError('Registered budget exhausted')
        ledger['attempts'][identifier] = {'status': 'RESERVED', 'chargedEstimateOrReservationUsd': str(amount),
                                          'nativeUsage': None, 'independentGrade': 'NOT_RUN'}


def record(directory, identifier, events, grade_path, wall_seconds):
    """Retain external execution evidence, preserving every assigned failure.

    The grade must be produced by trials.py after the external agent stops. It is
    a local operator receipt, not a signed attestation or a trusted agent report.
    """
    if not isinstance(wall_seconds, (int, float)) or isinstance(wall_seconds, bool) or wall_seconds < 0 or not money(wall_seconds).is_finite():
        raise ValueError('Invalid elapsed wall time')
    observation = telemetry(events)
    grade_raw = grade_path.read_bytes()
    grade = json.loads(grade_raw)
    with locked(directory) as ledger:
        row = ledger['attempts'].get(identifier)
        if not row or row['status'] != 'RESERVED':
            raise ValueError('Reserve this unrecorded attempt first')
        assigned = ledger['assignments'][identifier]
        if grade.get('task') != assigned['task'] or grade.get('modelCalls') != 0 or grade.get('status') not in ('PASS', 'FAIL'):
            raise ValueError('Independent grade has the wrong task or status')
        config = ledger['configuration']
        limits = config['limits']
        previous = [attempt for key, attempt in ledger['attempts'].items() if key != identifier]
        if any(attempt.get('eventSha256') == observation['eventSha256']
               or set(attempt.get('nativeThreadIds', [])) & set(observation['nativeThreadIds'])
               for attempt in previous):
            observation.update(status='UNKNOWN', nativeUsage=None,
                               errors=sorted(set(observation['errors']) | {'REPLAYED_NATIVE_RUN'}))
        used = observation['nativeUsage']
        cost = estimate(used, pricing(config['pricing'], ledger['model']))
        violations = []
        if used and (used['inputTokens'] > limits['inputTokensSoft'] or used['outputTokens'] > limits['outputTokensSoft']):
            violations.append('TOKEN_SOFT_LIMIT_EXCEEDED')
        if observation['toolCallTotal'] > limits['toolCalls']:
            violations.append('TOOL_LIMIT_EXCEEDED')
        if wall_seconds > limits['wallSeconds']:
            violations.append('WALL_LIMIT_EXCEEDED')
        if cost is not None and money(cost) > money(config['reserveUsdPerRun']):
            violations.append('RESERVATION_EXCEEDED')
        policy_violations = ['EXTERNAL_AGENT_TOOL_USED'] if observation['toolCalls'].get('collab_tool_call') else []
        row.update(observation, independentGrade=grade['status'], independentGradeSha256=digest(grade_raw),
                   estimatedCostUsd=cost, wallSeconds=wall_seconds, budgetViolations=violations,
                   observedPolicyViolations=policy_violations)
        row['status'] = 'PASS' if observation['status'] == 'COMPLETE' and grade['status'] == 'PASS' and not violations and not policy_violations else 'FAIL'
        if cost is not None:
            row['chargedEstimateOrReservationUsd'] = cost
        if observation['status'] != 'COMPLETE' or violations or policy_violations:
            ledger['admissionBlocked'] = True
        # Preserve the compact receipt only; raw native text stays in the operator's private output.
        with (directory / (identifier + '.json')).open('xb') as stream:
            stream.write(canonical(row))
    return row


def summary(directory):
    ledger = json.loads((directory / 'ledger.json').read_bytes())
    result = {'schema': 1, 'assignedRuns': len(ledger['assignments']), 'recordedAttempts': len(ledger['attempts']),
              'notRun': len(ledger['assignments']) - len(ledger['attempts']), 'admissionBlocked': ledger['admissionBlocked'],
              'nativeBillingUsd': None, 'apiRequestsByThisHarness': 0, 'arms': {}}
    for arm in sorted({row['arm'] for row in ledger['assignments'].values()}):
        ids = [key for key, row in ledger['assignments'].items() if row['arm'] == arm]
        attempts = [ledger['attempts'][key] for key in ids if key in ledger['attempts']]
        successes = sum(row['status'] == 'PASS' for row in attempts)
        unknown = sum(row.get('estimatedCostUsd') is None for row in attempts)
        known_cost = sum((money(row['estimatedCostUsd']) for row in attempts if row.get('estimatedCostUsd') is not None), Decimal(0))
        result['arms'][arm] = {'assigned': len(ids), 'attempts': len(attempts), 'successes': successes,
                               'notRun': len(ids) - len(attempts), 'unknownCostAttempts': unknown,
                               'knownEstimatedCostUsd': str(known_cost),
                               'estimatedUsdPerSuccess': str(known_cost / successes) if successes and not unknown else None}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('init')
    create.add_argument('--plan', type=Path, required=True)
    create.add_argument('--config', type=Path, required=True)
    create.add_argument('--out', type=Path, required=True)
    hold = commands.add_parser('reserve')
    hold.add_argument('--ledger', type=Path, required=True)
    hold.add_argument('--id', required=True)
    save = commands.add_parser('record')
    save.add_argument('--ledger', type=Path, required=True)
    save.add_argument('--id', required=True)
    save.add_argument('--events', type=Path, required=True)
    save.add_argument('--grade', type=Path, required=True)
    save.add_argument('--wall-seconds', type=float, required=True)
    show = commands.add_parser('summary')
    show.add_argument('--ledger', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'init':
        init(args.plan, args.config, args.out)
        print(json.dumps({'status': 'REGISTERED_NO_MODEL_RUNS', 'apiRequestsByThisHarness': 0}))
    elif args.command == 'reserve':
        reserve(args.ledger, args.id)
        print(json.dumps({'status': 'RESERVED_EXTERNAL_RUN', 'id': args.id, 'apiRequestsByThisHarness': 0}))
    elif args.command == 'record':
        print(json.dumps(record(args.ledger, args.id, args.events, args.grade, args.wall_seconds)))
    else:
        print(json.dumps(summary(args.ledger), indent=2))


if __name__ == '__main__':
    main()
