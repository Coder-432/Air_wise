"""Airwise web server. Standard library only.

    python server.py            # http://127.0.0.1:8000

Settings come from environment variables; see README.md or .env.example.
"""

from __future__ import annotations

import logging
import sys

from airwise.app import create_server
from airwise.config import ConfigError, Settings


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    try:
        settings = Settings.from_env()
    except ConfigError as err:
        print(f"Configuration error: {err}", file=sys.stderr)
        return 2
    server = create_server(settings)
    mode = f"model {settings.model}" if settings.api_key else "demo mode (no ANTHROPIC_API_KEY)"
    port = server.server_address[1]
    print(f"Airwise on http://{settings.host}:{port}  [{mode}]", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
