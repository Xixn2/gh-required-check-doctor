from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
from pathlib import Path

from .analysis import diagnose
from .github import ApiError, collect
from .web import add_options, serve


def main(argv: list[str] | None = None) -> int:
    if argv is None and sys.platform == "win32":
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            if isinstance(stream, io.TextIOWrapper) and not stream.isatty():
                stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Explain named required status checks on GitHub.com"
    )
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["web"]:
        web = argparse.ArgumentParser(
            prog=parser.prog + " web", description="Inspect saved evidence in a browser"
        )
        add_options(web)
        source = web.add_mutually_exclusive_group()
        source.add_argument("--snapshot", help="initial evidence file")
        source.add_argument("--pr", type=int, help="collect evidence for this open PR on startup")
        web.add_argument("--repo", help="OWNER/REPO for --pr")
        options = web.parse_args(argv[1:])
        try:
            if (options.pr is None) != (options.repo is None):
                raise ValueError("--pr and --repo must be supplied together")
            initial = None
            if options.pr is not None:
                initial = {
                    "evidence": json.dumps(
                        collect(options.repo, options.pr), indent=2, ensure_ascii=False
                    )
                }
            elif options.snapshot:
                initial = {"evidence": Path(options.snapshot).read_text(encoding="utf-8-sig")}
            serve(options.bind, options.port, initial)
        except (OSError, TypeError, ValueError, ApiError, subprocess.TimeoutExpired) as error:
            print(str(error), file=sys.stderr)
            return 2
        return 0
    parser.epilog = "Use 'gh-required-check-doctor web --help' for the browser interface."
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
            data = json.loads(Path(args.snapshot).read_text(encoding="utf-8-sig"))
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
