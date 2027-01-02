#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Record the two CI runs that prove the gate works in both directions.

    python ci/record_ci.py --failed-run <url> --passed-run <url> [--docs-only-run-skipped] [--offline]
"""
import argparse
import re
import sys

from mlopslab.evidence import record

RUN_URL = re.compile(r"^https://[^/\s]+/[^/\s]+/[^/\s]+/actions/runs/\d+(/.*)?$")
PLACEHOLDERS = ("team-org/team-repo", "<", "example", "your-org")


def check_url(label: str, url: str) -> None:
    if not RUN_URL.match(url) or any(p in url for p in PLACEHOLDERS):
        sys.exit(f"{label}: {url!r} is not a real GitHub Actions run URL "
                 "(https://github.com/<owner>/<repo>/actions/runs/<id>). Use the URL of your own run, "
                 "or --offline with a note for runs made with act.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--failed-run", required=True, help="URL of the run where the gate failed")
    ap.add_argument("--passed-run", required=True, help="URL of the run that registered @challenger")
    ap.add_argument("--failed-reason", default="raised --min-f1 above the candidate's F1")
    ap.add_argument("--docs-only-run-skipped", action="store_true")
    ap.add_argument("--offline", action="store_true",
                    help="runs were made with act: the values are free-text notes (e.g. a saved log path), "
                         "not GitHub URLs; the record says so")
    a = ap.parse_args()
    if a.offline:
        for label, v in (("--failed-run", a.failed_run), ("--passed-run", a.passed_run)):
            if not v.strip() or any(p in v for p in PLACEHOLDERS):
                sys.exit(f"{label}: give a real note, such as the path of the saved act log")
    else:
        check_url("--failed-run", a.failed_run)
        check_url("--passed-run", a.passed_run)
    record("C04.1", "ci_runs", {"failed_run": {"url": a.failed_run, "reason": a.failed_reason},
                                "passed_run": {"url": a.passed_run},
                                "paths_filter_verified": a.docs_only_run_skipped,
                                "route": "act-offline" if a.offline else "github-actions"},
           route="act-offline" if a.offline else None)


if __name__ == "__main__":
    main()
