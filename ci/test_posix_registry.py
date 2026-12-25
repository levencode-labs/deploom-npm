import base64
import hashlib
from pathlib import Path
import subprocess
import unittest
from unittest.mock import call, patch

from posix_registry import wait_for_registry


PACKAGE = "@levencode/deploom"
STABLE = "0.2.38"
RC = "0.2.39-rc.0"
VIEW_LATEST = ("view", f"{PACKAGE}@latest", "version", "--json")
PACK_RC = ("pack", f"{PACKAGE}@{RC}")
CONTENTS = b"published archive"
INTEGRITY = "sha512-" + base64.b64encode(hashlib.sha512(CONTENTS).digest()).decode()


def packed(command, *, cwd, contents=CONTENTS, names=(f"levencode-deploom-{RC}.tgz",), **kwargs):
    for name in names:
        (Path(cwd) / name).write_bytes(contents)
    return subprocess.CompletedProcess(command, 0, stdout="unused", stderr="")


@patch("posix_registry.time.sleep")
@patch("posix_registry.subprocess.run")
class RegistryPropagation(unittest.TestCase):
    def assert_npm_calls(self, run, *expected):
        self.assertEqual(len(run.call_args_list), len(expected))
        for (args, kwargs), (verb, *options) in zip(run.call_args_list, expected):
            command = args[0]
            self.assertEqual(command[:2], ["npm", verb])
            for option in options:
                self.assertIn(option, command[2:])
            self.assertTrue(kwargs["capture_output"])
            self.assertTrue(kwargs["text"])
            self.assertFalse(kwargs.get("check", False))

    def test_waits_for_stable_latest_and_packs_exact_release(self, run, sleep):
        responses = iter([
            subprocess.CompletedProcess([], 1, stderr="npm error code E404\n"),
            subprocess.CompletedProcess([], 0, stdout='"0.2.37"\n'),
            subprocess.CompletedProcess([], 0, stdout=f'"{STABLE}"\n'),
        ])

        def npm(command, **kwargs):
            if command[1] == "view":
                return next(responses)
            return packed(command, names=(f"levencode-deploom-{STABLE}.tgz",), **kwargs)

        run.side_effect = npm
        self.assertEqual(wait_for_registry(STABLE, INTEGRITY), PACKAGE)

        self.assert_npm_calls(run, *([VIEW_LATEST] * 3), ("pack", PACKAGE))
        self.assertEqual(sleep.call_args_list, [call(30), call(30)])

    def test_pack_still_resolves_old_latest_after_view_has_updated(self, run, sleep):
        versions = iter(["0.2.37", STABLE])

        def npm(command, **kwargs):
            if command[1] == "view":
                return subprocess.CompletedProcess(command, 0, stdout=f'"{STABLE}"')
            return packed(command, names=(f"levencode-deploom-{next(versions)}.tgz",), **kwargs)

        run.side_effect = npm
        self.assertEqual(wait_for_registry(STABLE, INTEGRITY), PACKAGE)
        self.assert_npm_calls(run, VIEW_LATEST, ("pack", PACKAGE), VIEW_LATEST, ("pack", PACKAGE))
        sleep.assert_called_once_with(30)

    def test_completed_release_rehearsal_does_not_depend_on_latest(self, run, sleep):
        run.side_effect = lambda *a, **kw: packed(*a, names=(f"levencode-deploom-{STABLE}.tgz",), **kw)
        spec = wait_for_registry(STABLE, INTEGRITY, exact=True)
        self.assertEqual(spec, f"{PACKAGE}@{STABLE}")
        self.assert_npm_calls(run, ("pack", spec))
        sleep.assert_not_called()

    def test_newer_stable_latest_is_immediate_failure(self, run, sleep):
        run.return_value = subprocess.CompletedProcess([], 0, stdout='"0.2.39"\n')

        with self.assertRaises((RuntimeError, ValueError)):
            wait_for_registry(STABLE, INTEGRITY)

        self.assert_npm_calls(run, VIEW_LATEST)
        sleep.assert_not_called()

    def test_retries_exact_prerelease_with_fresh_cwd_and_cache(self, run, sleep):
        def pack(command, **kwargs):
            if run.call_count == 1:
                return subprocess.CompletedProcess(command, 1, stderr="npm error code ETARGET\n")
            return packed(command, **kwargs)

        run.side_effect = pack
        wait_for_registry(RC, INTEGRITY)

        self.assert_npm_calls(run, PACK_RC, PACK_RC)
        sleep.assert_called_once_with(30)
        first, second = run.call_args_list
        self.assertNotEqual(first.kwargs["cwd"], second.kwargs["cwd"])
        caches = [command[command.index("--cache") + 1] for (command,), _ in run.call_args_list]
        self.assertNotEqual(*caches)

    def test_exhausts_retry_budget(self, run, sleep):
        run.return_value = subprocess.CompletedProcess([], 1, stderr="npm error code E404\n")

        with self.assertRaises(RuntimeError):
            wait_for_registry(RC, INTEGRITY)

        self.assert_npm_calls(run, *([PACK_RC] * 41))
        self.assertEqual(sleep.call_args_list, [call(30)] * 40)

    def test_slow_requests_consume_the_wait_budget(self, run, sleep):
        run.return_value = subprocess.CompletedProcess([], 1, stderr="npm error code ETARGET\n")
        with patch("posix_registry.time.monotonic", side_effect=[0, 1200]), self.assertRaises(RuntimeError):
            wait_for_registry(RC, INTEGRITY)
        self.assert_npm_calls(run, PACK_RC)
        sleep.assert_not_called()

    def test_missing_digest_or_invalid_version_blocks_all_requests(self, run, sleep):
        for version, digest in [(STABLE, None), (RC, "invalid"), ("latest", INTEGRITY)]:
            with self.assertRaises(ValueError):
                wait_for_registry(version, digest)
        run.assert_not_called()
        sleep.assert_not_called()

    def test_unrelated_npm_failure_is_immediate(self, run, sleep):
        run.return_value = subprocess.CompletedProcess(
            [], 1, stderr="npm error code EACCES\nnpm error detail: npm error code E404\n"
        )
        with self.assertRaises(RuntimeError):
            wait_for_registry(RC, INTEGRITY)

        self.assert_npm_calls(run, PACK_RC)
        sleep.assert_not_called()

    def test_invalid_tarballs_fail_immediately(self, run, sleep):
        for artifact in (
            {"contents": b"different archive"},
            {"names": ("unexpected.tgz",)},
            {"names": (f"levencode-deploom-{RC}.tgz", "extra.tgz")},
        ):
            with self.subTest(artifact=artifact):
                run.reset_mock()
                run.side_effect = lambda *args, **kwargs: packed(*args, **kwargs, **artifact)

                with self.assertRaises((RuntimeError, ValueError)):
                    wait_for_registry(RC, INTEGRITY)

                self.assert_npm_calls(run, PACK_RC)
                sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
