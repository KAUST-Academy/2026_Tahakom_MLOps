# Tahakom MLOps course v6.6
"""Regression tests for dry-run fixes in C04.1, C06.2 (evidence integrity)."""
import pytest

from conftest import ROOT, load_module

C041 = ROOT / "labs/C04.1-gated-registry-release"


def test_record_ci_rejects_placeholder_urls():
    rc = load_module(C041 / "ci/record_ci.py", "record_ci")
    rc.check_url("x", "https://github.com/acme/model/actions/runs/123456")
    for bad in ("https://github.com/team-org/team-repo/actions/runs/1", "x", "https://github.com/a/b/pull/3",
                "https://github.com/<you>/<repo>/actions/runs/<id>"):
        with pytest.raises(SystemExit):
            rc.check_url("x", bad)
