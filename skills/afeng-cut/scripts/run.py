"""Run the bundled checkout from any directory, or a separately installed Python package."""

import sys
from pathlib import Path

root = Path(__file__).resolve().parents[3]
if (root / "afeng_cut" / "cli.py").is_file() and (root / "pyproject.toml").is_file():
    sys.path.insert(0, str(root))

try:
    from afeng_cut.cli import main
except ModuleNotFoundError as e:
    raise SystemExit(
        f"Missing {e.name}. Run from the complete Afeng Cut checkout or install its local wheel "
        "and Pillow into this interpreter."
    ) from e

if __name__ == "__main__":
    raise SystemExit(main())
