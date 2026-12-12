"""A reviewed process invocation must not authorize a different finding."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from evaluate_semgrep import main


class ReviewBoundaryTests(unittest.TestCase):
    def setUp(self):
        # The scanner reports paths relative to the root of the multi-repo scan.
        temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).relative_to(Path.cwd())
        self.path, self.report, self.reviews = root / "worker.py", root / "scan.json", root / "review.json"
        self.path.write_bytes(b"reviewed\n")
        self.rule = "dangerous-subprocess-use-tainted-env-args"
        self.decision = dict(rule=self.rule, reason="fixture", line=214,
                             sha256=hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.review()

    def review(self):
        self.reviews.write_text(json.dumps({self.path.as_posix(): self.decision}))

    def scan(self, *, line=214, path=None, rule=None, errors=None, scanned=True):
        path = str(path or self.path)
        finding = dict(check_id="python." + (rule or self.rule), path=path, start=dict(line=line))
        self.report.write_text(json.dumps(dict(results=[finding], errors=errors or [],
                                               paths=dict(scanned=[path] if scanned else []))))
        with contextlib.redirect_stdout(io.StringIO()) as output:
            main(self.report, self.reviews)
        return output.getvalue()

    def test_exact_binding_and_mismatches(self):
        self.assertIn("Reviewed:", self.scan())
        other = self.path.with_name("other.py")
        other.write_bytes(self.path.read_bytes())
        for change in (dict(path=other), dict(line=215), dict(rule="subprocess-shell-true")):
            with self.subTest(change=change), self.assertRaises(SystemExit):
                self.scan(**change)
        self.path.write_bytes(b"reviewed!\n")
        with self.assertRaises(SystemExit):
            self.scan()

    def test_existing_whole_file_review_still_requires_the_same_rule(self):
        self.decision.pop("line")
        self.review()
        self.assertIn("Reviewed:", self.scan(line=1))
        with self.assertRaises(SystemExit):
            self.scan(rule="subprocess-shell-true")

    def test_incomplete_scan_cannot_pass_on_reviewed_finding(self):
        for change in (dict(scanned=False), dict(errors=[dict(level="error", type="scanner")])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.scan(**change)
