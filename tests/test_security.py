import unittest

from airwise import security


class SameOriginTests(unittest.TestCase):
    def check(self, origin=None, site=None, host="app.test:8000", allowed=()):
        return security.is_same_origin(origin, site, host, allowed)

    def test_requests_without_browser_headers_pass(self):
        self.assertTrue(self.check())

    def test_matching_origin_passes_for_http_and_https(self):
        self.assertTrue(self.check("http://app.test:8000"))
        self.assertTrue(self.check("https://app.test:8000/"))

    def test_other_origins_fail(self):
        for origin in ("https://evil.example", "http://app.test:9999", "ftp://app.test:8000", "null", ""):
            self.assertFalse(self.check(origin), origin)

    def test_missing_host_fails_a_present_origin(self):
        self.assertFalse(self.check("http://app.test:8000", host=""))

    def test_allow_list(self):
        self.assertTrue(self.check("https://front.example", host="internal", allowed={"https://front.example"}))

    def test_fetch_metadata(self):
        for site in ("same-origin", "none"):
            self.assertTrue(self.check(site=site), site)
        for site in ("cross-site", "same-site", "weird"):
            self.assertFalse(self.check(site=site), site)
        # cross-site wins even when the Origin header looks fine
        self.assertFalse(self.check("http://app.test:8000", "cross-site"))


class AcceptGzipTests(unittest.TestCase):
    def test_header_parsing(self):
        for header in ("gzip", "gzip, deflate, br", "deflate;q=1, gzip;q=0.5", "GZIP", "x-gzip", "gzip ; q=1"):
            self.assertTrue(security.accepts_gzip(header), header)
        for header in ("gzip;q=0", "gzip;q=0.0", "gzip;q=banana", "br, deflate", "", "identity"):
            self.assertFalse(security.accepts_gzip(header), header)


class ClientKeyTests(unittest.TestCase):
    def test_peer_is_used_unless_proxy_is_trusted(self):
        self.assertEqual(security.client_key("10.0.0.1", "6.6.6.6", False), "10.0.0.1")

    def test_last_forwarded_entry_when_trusted(self):
        self.assertEqual(security.client_key("10.0.0.1", "6.6.6.6, 198.51.100.7", True), "198.51.100.7")

    def test_falls_back_to_peer_when_header_is_empty(self):
        self.assertEqual(security.client_key("10.0.0.1", "", True), "10.0.0.1")
        self.assertEqual(security.client_key("10.0.0.1", " , ", True), "10.0.0.1")

    def test_key_length_is_bounded(self):
        self.assertEqual(len(security.client_key("p", "x" * 500, True)), security.MAX_CLIENT_KEY)


class PolicyTests(unittest.TestCase):
    def test_csp_is_strict(self):
        self.assertIn("default-src 'none'", security.CSP)
        self.assertIn("script-src 'self'", security.CSP)
        for bad in ("unsafe-inline", "unsafe-eval", "*"):
            self.assertNotIn(bad, security.CSP.replace("'self'", ""))

    def test_expected_headers_present(self):
        for name in ("X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy", "Permissions-Policy"):
            self.assertIn(name, security.SECURITY_HEADERS)


if __name__ == "__main__":
    unittest.main()
