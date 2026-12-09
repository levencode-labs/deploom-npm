"""Collecting offline unit tests must not start a live publication probe."""
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch


class ConsumerImportTests(unittest.TestCase):
    def test_import_has_no_git_network_or_signing_side_effects(self):
        script = Path(__file__).with_name("test_knowledge_v2_consumer.py")
        with patch("subprocess.check_output", side_effect=AssertionError("Import invoked Git")), \
             patch("subprocess.run", side_effect=AssertionError("Import invoked a child process")), \
             patch("socket.getaddrinfo", side_effect=AssertionError("Import attempted network")), \
             patch("tempfile.TemporaryDirectory", side_effect=AssertionError("Import created staging data")):
            namespace = runpy.run_path(str(script), run_name="consumer_import_regression")
        self.assertTrue(callable(namespace["main"]))


if __name__ == "__main__":
    unittest.main()
