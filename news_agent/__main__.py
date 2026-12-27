"""Entry point for `python -m news_agent`."""

from __future__ import annotations

import sys

from news_agent.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
