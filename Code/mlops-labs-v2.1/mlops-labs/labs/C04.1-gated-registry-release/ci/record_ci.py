#!/usr/bin/env python3
"""Record the two CI runs that prove the gate works in both directions.

    python ci/record_ci.py --failed-run <url> --passed-run <url> [--docs-only-run-skipped]
"""
import argparse

from mlopslab.evidence import record


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--failed-run", required=True, help="URL of the run where the gate failed")
    ap.add_argument("--passed-run", required=True, help="URL of the run that registered @challenger")
    ap.add_argument("--failed-reason", default="raised --min-f1 above the candidate's F1")
    ap.add_argument("--docs-only-run-skipped", action="store_true")
    a = ap.parse_args()
    record("C04.1", "ci_runs", {"failed_run": {"url": a.failed_run, "reason": a.failed_reason},
                                "passed_run": {"url": a.passed_run},
                                "paths_filter_verified": a.docs_only_run_skipped})


if __name__ == "__main__":
    main()
