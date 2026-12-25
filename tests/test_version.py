"""The version is declared in two places and named in the changelog; they agree."""
from __future__ import annotations

import re
from pathlib import Path

import bharataddress

ROOT = Path(__file__).resolve().parents[1]


def test_declared_versions_agree():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    (declared,) = re.findall(r'(?m)^version = "([^"]+)"$', pyproject)
    assert declared == bharataddress.__version__ == "0.6.0"


def test_changelog_newest_release_is_this_version():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = re.findall(r"(?m)^## (.+)$", changelog)
    # The newest released entry is this version. (A later "Unreleased"
    # heading above it, for work after the release, is allowed.)
    released = [h for h in headings if h.startswith("v")]
    assert released[0].startswith(f"v{bharataddress.__version__} ")
    # 0.4.1 and 0.5.0 were prepared and never published: no entry of their own.
    assert not any(h.startswith(("v0.4.1", "v0.5.0")) for h in headings)
    assert any(h.startswith("v0.4.0") for h in headings)


def test_cli_reports_the_version(capsys):
    from bharataddress import cli

    try:
        cli.main(["--version"])
    except SystemExit:
        pass
    assert capsys.readouterr().out.strip() == f"bharataddress {bharataddress.__version__}"
