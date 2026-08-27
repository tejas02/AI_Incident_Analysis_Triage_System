"""Entrypoint.

    python main.py            -> start the REST API (default)
    python main.py demo       -> run all capabilities against the seed data
    python main.py <command>  -> run a CLI command (analyze-logs | triage | root-cause)

One engine instance is built from the seed data and shared by both interfaces.
"""

from __future__ import annotations

import os
import sys

from app.engine import DeterministicEngine
from app.observability import configure_logging
from app.stores import DataStore

BANNER = """\
AI-Powered Incident Analysis & Triage System
REST API on http://127.0.0.1:{port}  (interactive docs at /docs)
  POST /logs/analyze     analyze a batch of log entries
  POST /incidents/triage prioritize an incident + find similar past incidents
  POST /root-cause       rank probable root causes with evidence
  GET  /topology         service dependency map
  GET  /                 web UI (forms)      GET /docs  interactive API docs
CLI: python main.py demo | analyze-logs <file> | triage <file> | root-cause <file>
"""


def main() -> None:
    configure_logging()
    engine = DeterministicEngine(DataStore.from_seed())

    argv = sys.argv[1:]
    if argv:
        # Any arguments -> CLI mode.
        from app.cli import main as cli_main

        cli_main(argv, engine)
        return

    # No arguments -> serve the REST API.
    import uvicorn

    from app.api import create_app

    port = int(os.getenv("PORT", "8000"))
    print(BANNER.format(port=port))
    uvicorn.run(create_app(engine), host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
