"""Line coverage for the Python code using only the standard library.

    python scripts/coverage.py          # prints percent and missing lines per file

Handler threads are traced too, so the real HTTP server tests count.
"""

import sys
import threading
import trace
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def run_tests() -> None:
    suite = unittest.defaultTestLoader.discover(str(ROOT), pattern="test_*.py", top_level_dir=str(ROOT))
    with open("/dev/null", "w") as sink:
        unittest.TextTestRunner(stream=sink).run(suite)


def main() -> int:
    # Do not pass ignoredirs: trace caches ignores by module name, and "server" would collide with http.server.
    tracer = trace.Trace(count=1, trace=0)
    threading.settrace(tracer.globaltrace)
    tracer.runfunc(run_tests)
    counts = tracer.results().counts
    files = sorted((ROOT / "airwise").glob("*.py")) + [ROOT / "server.py"]
    for path in files:
        wanted = [n for n in trace._find_executable_linenos(str(path)) if n]  # type: ignore[attr-defined]
        hit = {line for (name, line) in counts if name == str(path)}
        missing = sorted(set(wanted) - hit)
        percent = 100 * (len(wanted) - len(missing)) / max(len(wanted), 1)
        print(f"{path.relative_to(ROOT)}: {percent:.0f}% missing {missing}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
