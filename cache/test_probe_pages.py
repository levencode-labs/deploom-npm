import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from probe_pages import check_conditional, check_freshness


class FreshnessTests(unittest.TestCase):
    def test_expiry_boundaries(self):
        m = {"published": 1_000_000, "expires": 1_604_800}
        check_freshness(m, m["published"])
        check_freshness(m, m["expires"] - 2 * 86400 - 1)
        for now, message in [(m["expires"] - 2 * 86400, "within"), (m["expires"], "has expired"),
                             (m["published"] - 301, "Invalid")]:
            with self.subTest(now=now), self.assertRaisesRegex(ValueError, message):
                check_freshness(m, now)
        with self.assertRaisesRegex(ValueError, "Invalid"):
            check_freshness(dict(m, expires=m["expires"] + 1), m["published"])


class ConditionalTests(unittest.TestCase):
    def test_only_empty_304_passes_and_response_is_closed(self):
        for code, body, accepts in [(304, b"", True), (304, b"bad", False), (503, b"", False)]:
            stream = io.BytesIO(body)
            error = HTTPError("https://example.test/data", code, "response", {}, stream)
            with self.subTest(code=code, body=body), patch("probe_pages.urlopen", side_effect=error):
                if accepts:
                    check_conditional("https://example.test/data", "osv", b"old", '"a"')
                else:
                    with self.assertRaises(HTTPError):
                        check_conditional("https://example.test/data", "osv", b"old", '"a"')
            self.assertTrue(stream.closed)

    def test_200_remains_a_failure_with_bounded_redacted_comparison(self):
        for body, etag, same in [(b"old", '"a"', True), (b"private-test-content", '"b"', False)]:
            response = io.BytesIO(body)
            response.status = 200
            response.headers = {"ETag": etag}
            with self.subTest(same=same), patch("probe_pages.urlopen", return_value=response):
                with self.assertRaises(ValueError) as caught:
                    check_conditional("https://example.test/data", "osv", b"old", '"a"')
                message = str(caught.exception)
                self.assertIn('"sameBody": ' + str(same).lower(), message)
                self.assertIn('"sameETag": ' + str(same).lower(), message)
                self.assertNotIn("private-test-content", message)
                self.assertNotIn("https://", message)
            self.assertTrue(response.closed)

    def test_oversized_200_is_rejected(self):
        response = io.BytesIO(b"x" * 2_000_001)
        response.status = 200
        response.headers = {}
        with patch("probe_pages.urlopen", return_value=response), self.assertRaisesRegex(ValueError, "exceeds limit"):
            check_conditional("https://example.test/data", "osv", b"old", '"a"')
