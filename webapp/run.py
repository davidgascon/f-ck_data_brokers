#!/usr/bin/env python3
"""Start the web front end from a download of the repository:

    python3 webapp/run.py serve
    python3 webapp/run.py refresh-all

Settings come from environment variables; see webapp/README.md and webapp/deploy/fdb-web.env.example."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fdb_web.__main__ import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())
