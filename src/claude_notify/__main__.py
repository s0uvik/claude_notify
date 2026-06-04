"""Allow ``python -m claude_notify`` to invoke the CLI.

This matters for the hook command: before the console script is on PATH,
hooks can still be registered as ``python -m claude_notify hook <event>``.
"""

from __future__ import annotations

from .cli import app

if __name__ == "__main__":
    app()
