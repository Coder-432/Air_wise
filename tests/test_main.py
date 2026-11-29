"""The command line entry point: configuration errors, startup message and clean shutdown."""

import contextlib
import io
import unittest
from unittest import mock

import server


class FakeServer:
    server_address = ("127.0.0.1", 4321)

    def __init__(self, interrupt: bool = True) -> None:
        self.interrupt = interrupt
        self.closed = False

    def serve_forever(self) -> None:
        if self.interrupt:
            raise KeyboardInterrupt

    def server_close(self) -> None:
        self.closed = True


class MainTests(unittest.TestCase):
    def run_main(self, env: dict[str, str], fake: FakeServer) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict("os.environ", env, clear=True), mock.patch.object(server, "create_server", return_value=fake):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = server.main()
        return code, out.getvalue(), err.getvalue()

    def test_bad_configuration_exits_with_code_two_and_no_traceback(self):
        fake = FakeServer()
        code, out, err = self.run_main({"PORT": "abc"}, fake)
        self.assertEqual(code, 2)
        self.assertIn("Configuration error", err)
        self.assertNotIn("Traceback", err)
        self.assertFalse(fake.closed)

    def test_demo_mode_banner_and_clean_shutdown_on_ctrl_c(self):
        fake = FakeServer()
        code, out, _ = self.run_main({}, fake)
        self.assertEqual(code, 0)
        self.assertIn("demo mode", out)
        self.assertIn("4321", out)
        self.assertTrue(fake.closed)

    def test_live_banner_names_the_model_but_never_the_key(self):
        code, out, _ = self.run_main({"ANTHROPIC_API_KEY": "sk-secret-value", "AIRWISE_MODEL": "m-7"}, FakeServer())
        self.assertEqual(code, 0)
        self.assertIn("model m-7", out)
        self.assertNotIn("sk-secret-value", out)

    def test_server_is_closed_even_if_serving_fails(self):
        fake = FakeServer(interrupt=False)
        fake.serve_forever = mock.Mock(side_effect=RuntimeError("boom"))  # type: ignore[method-assign]
        with self.assertRaises(RuntimeError):
            self.run_main({}, fake)
        self.assertTrue(fake.closed)


if __name__ == "__main__":
    unittest.main()
