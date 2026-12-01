"""Synthetic native-event controls; none of these tests invoke a model."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

import usage


class AccountingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.plan = {'status': 'PREPARED_NO_MODEL_RUNS', 'modelCalls': 0, 'tasks': [{'id': 'fixture'}],
                     'arms': ['without-deploom', 'with-deploom'], 'repeats': 2,
                     'assignments': [{'id': f'fixture-r{repeat}-{arm}', 'task': 'fixture', 'repeat': repeat,
                                      'arm': arm, 'status': 'NOT_RUN'}
                                     for repeat in (1, 2) for arm in ('without-deploom', 'with-deploom')]}
        self.config = {'model': 'synthetic-test-model', 'acknowledgeSoftLimits': True,
                       'pricing': {'model': 'synthetic-test-model', 'currency': 'USD',
                                   'source': 'https://example.invalid/synthetic-rates', 'checkedAt': '2026-12-01T00:00:00Z',
                                   'inputPerMillion': '1', 'cachedInputPerMillion': '0.1', 'outputPerMillion': '3'},
                       'limits': {'inputTokensSoft': 100, 'outputTokensSoft': 20, 'toolCalls': 3, 'wallSeconds': 10},
                       'reserveUsdPerRun': '0.1', 'maxEstimatedUsd': '0.3',
                       'runtimeBinding': {key: 'a' * length for key, length in {
                           'npmArchiveSha256': 64, 'mcpWheelSha256': 64, 'mcpCommit': 40, 'coreCommit': 40,
                           'knowledgeIndexSha256': 64, 'skillBundleSha256': 64}.items()}}
        self.events = [
            {'type': 'thread.started', 'thread_id': 'synthetic-thread-0001'}, {'type': 'turn.started'},
            {'type': 'item.started', 'item': {'id': 'call1', 'type': 'command_execution'}},
            {'type': 'item.completed', 'item': {'id': 'call1', 'type': 'command_execution'}},
            {'type': 'item.completed', 'item': {'id': 'call2', 'type': 'mcp_tool_call'}},
            {'type': 'item.completed', 'item': {'id': 'text', 'type': 'agent_message', 'text': 'not evidence'}},
            {'type': 'turn.completed', 'usage': {'input_tokens': 100, 'cached_input_tokens': 20, 'output_tokens': 10}},
        ]

    def file(self, name, value):
        path = self.root / name
        path.write_bytes(usage.canonical(value))
        return path

    def native(self, rows=None):
        path = self.root / 'native.jsonl'
        path.write_text(''.join(json.dumps(row) + '\n' for row in (self.events if rows is None else rows)))
        return path

    def ledger(self):
        path = self.root / 'ledger'
        usage.init(self.file('plan.json', self.plan), self.file('config.json', self.config), path)
        return path

    def grade(self, status='PASS'):
        return self.file('grade.json', {'task': 'fixture', 'modelCalls': 0, 'status': status})

    def test_native_calls_deduplicate_and_usage_is_not_billing(self):
        result = usage.telemetry(self.native())
        self.assertEqual(result['toolCallTotal'], 2)
        self.assertEqual(result['status'], 'COMPLETE')
        self.assertIsNone(result['nativeBillingUsd'])
        self.assertFalse(result['hardTokenCapSupported'])
        rates = usage.pricing(self.config['pricing'], self.config['model'])
        self.assertEqual(usage.estimate(result['nativeUsage'], rates), '0.000112')

    def test_missing_failed_duplicate_or_unknown_events_cannot_get_zero_cost(self):
        mutations = [[], self.events[:-1], [*self.events, self.events[-1]],
                     [*self.events, {'type': 'turn.failed'}], [*self.events, {'type': 'new.protocol'}]]
        for rows in mutations:
            with self.subTest(rows=len(rows)):
                result = usage.telemetry(self.native(rows))
                self.assertEqual(result['status'], 'UNKNOWN')
                self.assertIsNone(result['nativeUsage'])

    def test_boolean_missing_or_impossible_usage_is_unknown(self):
        for value in ({'input_tokens': True, 'cached_input_tokens': 0, 'output_tokens': 1},
                      {'input_tokens': 2, 'cached_input_tokens': 3, 'output_tokens': 1},
                      {'input_tokens': 2, 'output_tokens': 1}):
            rows = copy.deepcopy(self.events)
            rows[-1]['usage'] = value
            self.assertEqual(usage.telemetry(self.native(rows))['status'], 'UNKNOWN')

    def test_unreported_tool_types_count_conservatively(self):
        rows = copy.deepcopy(self.events)
        rows.insert(-1, {'type': 'item.started', 'item': {'id': 'future-tool', 'type': 'future_tool'}})
        result = usage.telemetry(self.native(rows))
        self.assertEqual(result['toolCallTotal'], 3)
        self.assertEqual(result['toolCalls']['unknown_tool_type'], 1)

    def test_out_of_order_or_duplicate_thread_lifecycle_is_unknown(self):
        for rows in ([self.events[-1], *self.events[:-1]],
                     [self.events[0], self.events[0], *self.events[1:]],
                     [*self.events, self.events[2]]):
            self.assertEqual(usage.telemetry(self.native(rows))['status'], 'UNKNOWN')

    def test_malformed_updates_and_changed_item_types_are_unknown(self):
        for event, expected in (
                ({'type': 'item.updated', 'item': None}, 'INVALID_NATIVE_ITEM'),
                ({'type': 'item.updated', 'item': {'id': 'new', 'type': ''}}, 'INVALID_NATIVE_ITEM'),
                ({'type': 'item.completed', 'item': {'id': 'call1', 'type': 'collab_tool_call'}},
                 'CONTRADICTORY_NATIVE_ITEM_TYPE')):
            rows = copy.deepcopy(self.events)
            rows.insert(-1, event)
            result = usage.telemetry(self.native(rows))
            self.assertEqual(result['status'], 'UNKNOWN')
            self.assertIn(expected, result['errors'])
            self.assertIsNone(result['nativeUsage'])

    def test_large_or_malformed_native_lines_are_bounded_and_unproven(self):
        path = self.root / 'large.jsonl'
        path.write_bytes(b'x' * 3_000_000)
        result = usage.telemetry(path)
        self.assertEqual(result['status'], 'UNKNOWN')
        self.assertEqual(result['eventBytes'], 2_000_001)
        self.assertEqual(result['eventHashScope'], 'OBSERVED_PREFIX')
        path.write_bytes(b'not JSON\n')
        self.assertIn('MALFORMED_NATIVE_EVENT', usage.telemetry(path)['errors'])

    def test_native_thread_or_event_file_cannot_be_replayed_as_the_other_arm(self):
        ledger = self.ledger()
        first, second = [row['id'] for row in self.plan['assignments'][:2]]
        usage.reserve(ledger, first)
        usage.record(ledger, first, self.native(), self.grade(), 2)
        usage.reserve(ledger, second)
        row = usage.record(ledger, second, self.native(), self.grade(), 2)
        self.assertEqual(row['status'], 'FAIL')
        self.assertIn('REPLAYED_NATIVE_RUN', row['errors'])
        self.assertIsNone(row['estimatedCostUsd'])
        self.assertEqual(row['chargedEstimateOrReservationUsd'], '0.1')
        self.assertTrue(usage.summary(ledger)['admissionBlocked'])

    def test_assignment_paths_and_cross_task_combinations_are_rejected(self):
        for field, value in [('id', '../outside'), ('task', 'unregistered'), ('arm', 'extra-arm'), ('repeat', 3), ('repeat', True)]:
            plan = copy.deepcopy(self.plan)
            plan['assignments'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                usage.init(self.file('bad-plan.json', plan), self.file('config.json', self.config), self.root / ('invalid-' + field))

    def test_reservation_prevents_retry_and_concurrent_admission(self):
        ledger = self.ledger()
        first, second = [row['id'] for row in self.plan['assignments'][:2]]
        usage.reserve(ledger, first)
        with self.assertRaises(ValueError):
            usage.reserve(ledger, first)
        with self.assertRaises(ValueError):
            usage.reserve(ledger, second)
        usage.record(ledger, first, self.native(), self.grade(), 2)
        usage.reserve(ledger, second)
        with self.assertRaises(ValueError):
            usage.reserve(ledger, first)

    def test_unknown_attempt_is_retained_and_blocks_next_attempt(self):
        ledger = self.ledger()
        first, second = [row['id'] for row in self.plan['assignments'][:2]]
        usage.reserve(ledger, first)
        row = usage.record(ledger, first, self.native([]), self.grade(), 2)
        self.assertEqual(row['status'], 'FAIL')
        self.assertIsNone(row['estimatedCostUsd'])
        self.assertEqual(row['chargedEstimateOrReservationUsd'], '0.1')
        with self.assertRaises(ValueError):
            usage.reserve(ledger, second)
        summary = usage.summary(ledger)
        self.assertEqual(summary['notRun'], 3)
        self.assertEqual(summary['arms']['without-deploom']['unknownCostAttempts'], 1)

    def test_overshoot_and_external_agent_use_never_count_as_success(self):
        for kind in ('tokens', 'wall', 'collaboration'):
            with self.subTest(kind=kind):
                path = self.root / kind
                usage.init(self.file('plan.json', self.plan), self.file('config.json', self.config), path)
                identifier = self.plan['assignments'][0]['id']
                usage.reserve(path, identifier)
                rows = copy.deepcopy(self.events)
                if kind == 'tokens':
                    rows[-1]['usage']['input_tokens'] = 101
                if kind == 'collaboration':
                    rows.insert(-1, {'type': 'item.completed', 'item': {'id': 'extra-agent', 'type': 'collab_tool_call'}})
                result = usage.record(path, identifier, self.native(rows), self.grade(), 11 if kind == 'wall' else 2)
                self.assertEqual(result['status'], 'FAIL')
                self.assertTrue(usage.summary(path)['admissionBlocked'])

    def test_failure_is_counted_even_with_complete_usage(self):
        ledger = self.ledger()
        identifier = self.plan['assignments'][0]['id']
        usage.reserve(ledger, identifier)
        result = usage.record(ledger, identifier, self.native(), self.grade('FAIL'), 2)
        self.assertEqual(result['status'], 'FAIL')
        self.assertEqual(result['estimatedCostUsd'], '0.000112')
        report = usage.summary(ledger)
        self.assertEqual(report['assignedRuns'], 4)
        self.assertEqual(report['arms']['without-deploom']['successes'], 0)
        self.assertIsNone(report['arms']['without-deploom']['estimatedUsdPerSuccess'])

    def test_missing_runtime_wrong_price_or_insufficient_budget_refuses_registration(self):
        for field in ('runtimeBinding', 'pricing', 'reserveUsdPerRun', 'acknowledgeSoftLimits'):
            bad = copy.deepcopy(self.config)
            bad[field] = {} if field in ('runtimeBinding', 'pricing') else 0
            with self.subTest(field=field), self.assertRaises(ValueError):
                usage.init(self.file('plan.json', self.plan), self.file('bad.json', bad), self.root / ('bad-' + field))
        for invalid in ('NaN', 'Infinity', -1, True):
            with self.assertRaises(ValueError):
                usage.money(invalid)

    def test_existing_receipts_and_ledgers_are_not_overwritten(self):
        ledger = self.ledger()
        with self.assertRaises(FileExistsError):
            usage.init(self.root / 'plan.json', self.root / 'config.json', ledger)
        identifier = self.plan['assignments'][0]['id']
        usage.reserve(ledger, identifier)
        usage.record(ledger, identifier, self.native(), self.grade(), 2)
        with self.assertRaises(ValueError):
            usage.record(ledger, identifier, self.native(), self.grade(), 2)


if __name__ == '__main__':
    unittest.main()
