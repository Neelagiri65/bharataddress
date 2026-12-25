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


def test_changelog_leads_with_this_version_and_has_no_unreleased_section():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = re.findall(r"(?m)^## (.+)$", changelog)
    assert headings[0].startswith(f"v{bharataddress.__version__} ")
    assert not any("unreleased" in h.lower() for h in headings)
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
