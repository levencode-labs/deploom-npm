"""Exercise the warning with known old, target-compatible and missing Node versions."""
import json
from pathlib import Path
import unittest

from semantic_version import NpmSpec, Version
from deploom_mcp.knowledge_predicates import evaluate, validate
from prepare import FIXTURE, SOURCE_ONLY_NODE, migration


class EngineWarningTests(unittest.TestCase):
    def test_conflict_ranges_cover_source_only_stable_versions(self):
        # Every endpoint in these release ranges has patch zero.
        for (old, new), conflict in SOURCE_ONLY_NODE.items():
            previous, target, warning = map(NpmSpec, (old, new, conflict))
            for major in range(30):
                for minor in range(26):
                    for patch in (0, 1):
                        node = Version(major=major, minor=minor, patch=patch)
                        self.assertEqual(warning.match(node), previous.match(node) and not target.match(node),
                                         (conflict, node))

    def test_warning_applies_only_to_observed_source_conflicts(self):
        rows = json.loads((Path(FIXTURE) / 'observations.json').read_bytes())['observations']
        for row in rows:
            record, applies = migration(row, 'fixture', 'digest', {})
            validate(applies, len(record['conditions']))
            _, runtime = applies['predicates']
            for version, status in [(row['oldOnlyNode'], 'APPLICABLE'),
                                    (row['acceptedTargetNode'], 'NOT_APPLICABLE'), (None, 'UNKNOWN')]:
                with self.subTest(package=row['package'], target=row['to'], node=version):
                    result = evaluate(runtime, {'status': 'OBSERVED', 'nodeVersion': version}, row['package'])
                    self.assertEqual(result['status'], status)


if __name__ == '__main__':
    unittest.main()
