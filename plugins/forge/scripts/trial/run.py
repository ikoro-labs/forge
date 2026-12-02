"""Command-line entry point for one explicit, fail-closed trial."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hooks"))

from utf8_stdio import use_utf8  # noqa: E402

from trial.cli import main  # noqa: E402

if __name__ == "__main__":
    use_utf8()
    raise SystemExit(main())
