import threading
import unittest

from airwise.config import DEFAULT_API_URL, DEFAULT_MODEL, ConfigError, Settings
from airwise.ratelimit import RateLimiter, TTLCache


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class RateLimiterTests(unittest.TestCase):
    def test_environment_defaults_equal_the_dataclass_defaults(self):
        self.assertEqual(Settings.from_env({}), Settings())

    def test_api_url_must_be_https_or_local(self):
        for ok in ("https://api.example.com/v1/messages", "http://localhost:9911/x", "http://127.0.0.1:1/x"):
            self.assertEqual(Settings.from_env({"AIRWISE_API_URL": ok}).api_url, ok)
        for bad in ("http://evil.example/x", "ftp://x/y", "file:///etc/passwd", "https:///nohost", "javascript:alert(1)"):
            with self.assertRaises(ConfigError, msg=bad):
                Settings.from_env({"AIRWISE_API_URL": bad})

    def test_window_slides(self):
        clock = Clock()
        rl = RateLimiter(2, clock)
        self.assertTrue(rl.allow("a"))
        self.assertTrue(rl.allow("a"))
        self.assertFalse(rl.allow("a"))
        self.assertTrue(rl.allow("b"))  # separate bucket
        clock.now = 61
        self.assertTrue(rl.allow("a"))

    def test_memory_is_bounded(self):
        clock = Clock()
        rl = RateLimiter(1, clock)
        for i in range(6000):
            rl.allow(str(i))
        clock.now = 100
        rl.allow("fresh")
        self.assertEqual(len(rl._hits), 1)


class ConcurrencyTests(unittest.TestCase):
    def test_rate_limiter_is_exact_under_threads(self):
        limiter = RateLimiter(10)
        allowed: list[bool] = []
        threads = [threading.Thread(target=lambda: allowed.append(limiter.allow("same"))) for _ in range(60)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sum(allowed), 10)

    def test_cache_survives_parallel_use(self):
        cache: TTLCache[int] = TTLCache(60, 8)
        errors: list[Exception] = []

        def work(n: int) -> None:
            try:
                for i in range(200):
                    cache.put(str((n + i) % 20), i)
                    cache.get(str(i % 20))
            except Exception as err:  # pragma: no cover - failure path
                errors.append(err)

        threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])


class TTLCacheTests(unittest.TestCase):
    def test_expiry_and_lru(self):
        clock = Clock()
        cache: TTLCache[int] = TTLCache(10, 2, clock)
        cache.put("a", 1)
        cache.put("b", 2)
        self.assertEqual(cache.get("a"), 1)  # a becomes most recent
        cache.put("c", 3)  # evicts b
        self.assertIsNone(cache.get("b"))
        self.assertEqual(cache.get("c"), 3)
        clock.now = 11
        self.assertIsNone(cache.get("a"))

    def test_zero_ttl_disables(self):
        cache: TTLCache[int] = TTLCache(0, 5)
        cache.put("a", 1)
        self.assertIsNone(cache.get("a"))


class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        s = Settings.from_env({})
        self.assertEqual((s.host, s.port, s.rate_per_minute, s.trust_proxy), ("127.0.0.1", 8000, 10, False))

    def test_values(self):
        s = Settings.from_env({"HOST": "0.0.0.0", "PORT": "9000", "AIRWISE_TRUST_PROXY": "true",
                               "AIRWISE_ALLOWED_ORIGINS": "https://a.example/, https://b.example"})
        self.assertEqual((s.host, s.port, s.trust_proxy), ("0.0.0.0", 9000, True))
        self.assertEqual(s.allowed_origins, frozenset({"https://a.example", "https://b.example"}))

    def test_model_settings_and_secret_handling(self):
        s = Settings.from_env({"ANTHROPIC_API_KEY": " key-123 ", "AIRWISE_MODEL": "m-9", "AIRWISE_API_URL": "https://x.example/y"})
        self.assertEqual((s.api_key, s.model, s.api_url), ("key-123", "m-9", "https://x.example/y"))
        self.assertNotIn("key-123", repr(s))
        blank = Settings.from_env({"AIRWISE_MODEL": "  ", "AIRWISE_API_URL": ""})
        self.assertEqual((blank.api_key, blank.model, blank.api_url), ("", DEFAULT_MODEL, DEFAULT_API_URL))

    def test_flag_spellings(self):
        for value, expected in (("1", True), ("TRUE", True), ("yes", True), ("0", False), ("no", False), ("", False)):
            self.assertEqual(Settings.from_env({"AIRWISE_TRUST_PROXY": value}).trust_proxy, expected, value)

    def test_bad_values_fail_loudly(self):
        for env in ({"PORT": "abc"}, {"PORT": "70000"}, {"AIRWISE_RATE_PER_MIN": "0"}, {"AIRWISE_MAX_CONCURRENT": "-1"}):
            with self.assertRaises(ConfigError):
                Settings.from_env(env)


if __name__ == "__main__":
    unittest.main()
