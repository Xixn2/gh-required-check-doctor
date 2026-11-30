from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .analysis import diagnose
from .github import ApiError, collect


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Explain named required status checks on GitHub.com"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--snapshot", metavar="FILE", help="diagnose saved evidence without GitHub access"
    )
    group.add_argument("--pr", type=int, help="open pull request number")
    parser.add_argument("--repo", help="OWNER/REPO for live collection")
    parser.add_argument(
        "--save", metavar="FILE", help="save new live evidence; the file must not exist"
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.pr is not None:
            if not args.repo:
                raise ValueError("--pr requires --repo OWNER/REPO")
            data = collect(args.repo, args.pr)
        else:
            if args.save or args.repo:
                raise ValueError("--save and --repo apply only to live collection")
            data = json.loads(Path(args.snapshot).read_text(encoding="utf-8"))
        report = diagnose(data)
        if args.save:
            with Path(args.save).open("x", encoding="utf-8") as out:
                out.write(json.dumps(data, indent=2) + "\n")
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            if not report["checks"]:
                print(
                    "No named required checks found."
                    if report["requirements_complete"]
                    else "Required checks could not be determined."
                )
            for row in report["checks"]:
                print(f"{row['state'].upper()} {row['name']} ({row['ref']}) — {row['evidence']}")
                for hint in row["hints"]:
                    print("  Possible cause: " + hint)
            for message in report["warnings"]:
                print("Note: " + message)
        return report["exit_code"]
    except (ApiError, TypeError, ValueError, OSError, subprocess.TimeoutExpired) as e:
        print(f"gh-required-check-doctor: {e}", file=sys.stderr)
        return 2
