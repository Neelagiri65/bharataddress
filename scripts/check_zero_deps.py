"""Assert that ``pip install .`` would install bharataddress and nothing else.

The core package promises zero runtime dependencies. This asks pip for its
install plan (a dry run, so nothing is installed) and fails if the plan holds
anything other than the package itself. Optional extras are not requested, so
they do not appear in the plan.

Usage (from the repository root)::

    python scripts/check_zero_deps.py

Needs pip 23.0 or newer for ``--dry-run --report``. Pip builds the package in
an isolated environment to read its metadata, so the first run needs network
access to fetch the build backend (setuptools, wheel). Those are build-time
tools and are not part of the install plan.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "bharataddress"


def install_plan() -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.json"
        subprocess.run(
            [
                sys.executable, "-m", "pip", "install", str(REPO_ROOT),
                "--dry-run", "--ignore-installed", "--no-input", "--quiet",
                "--disable-pip-version-check", "--report", str(report),
            ],
            check=True,
        )
        plan = json.loads(report.read_text(encoding="utf-8"))
    return sorted(item["metadata"]["name"].lower() for item in plan["install"])


def main() -> int:
    plan = install_plan()
    if plan != [PACKAGE]:
        extra = [name for name in plan if name != PACKAGE]
        print(f"FAIL: installing {PACKAGE} would also install: {extra}", file=sys.stderr)
        return 1
    print(f"OK: installing {PACKAGE} installs only {PACKAGE} (no runtime dependency)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
