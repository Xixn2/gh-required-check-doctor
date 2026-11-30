"""Collect evidence with GET requests authenticated by the user's GitHub CLI."""

from __future__ import annotations

import base64
import json
import re
import subprocess
from urllib.parse import quote

import yaml

from .analysis import workflow_hints


class ApiError(Exception):
    pass


def api(path: str, pages: bool = False):
    args = ["gh", "api", "--hostname", "github.com", "--method", "GET"]
    if pages:
        args.extend(["--paginate", "--slurp"])
    result = subprocess.run(
        [*args, path], check=False, encoding="utf-8", capture_output=True, timeout=90
    )
    if result.returncode:
        raise ApiError(result.stderr.strip() or "gh api failed")
    return json.loads(result.stdout)


def flatten(path: str, field: str | None = None) -> list:
    pages = api(path, pages=True)
    return [row for page in pages for row in (page[field] if field else page)]


def observations(root: str, sha: str) -> list[dict]:
    checks = flatten(f"{root}/commits/{sha}/check-runs?per_page=100&filter=latest", "check_runs")
    rows = [
        {
            "name": r["name"],
            "app_id": (r.get("app") or {}).get("id"),
            "kind": "check",
            "state": r.get("conclusion") or r["status"],
        }
        for r in checks
    ]
    statuses = flatten(f"{root}/commits/{sha}/statuses?per_page=100")
    seen: set[str] = set()
    for row in sorted(statuses, key=lambda s: s["id"], reverse=True):
        if row["context"] not in seen:
            rows.append(
                {"name": row["context"], "app_id": None, "kind": "status", "state": row["state"]}
            )
            seen.add(row["context"])
    return rows


def classic_requirements(settings: dict) -> set[tuple[str, int | None]]:
    checks = settings.get("checks", [])
    named = {row["context"]: row.get("app_id") for row in checks}
    for context in settings.get("contexts", []):
        named.setdefault(context, None)
    return set(named.items())


def collect(repo: str, number: int) -> dict:
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo, re.ASCII) or number < 1:
        raise ValueError("expected OWNER/REPO and a positive PR number")
    root = "repos/" + repo
    pr = api(f"{root}/pulls/{number}")
    if pr["state"] != "open":
        raise ValueError("live diagnosis requires an open pull request")
    branch = quote(pr["base"]["ref"], safe="")
    warnings: list[str] = []
    complete = True
    reqs: set[tuple[str, int | None]] = set()
    try:
        rules = flatten(f"{root}/rules/branches/{branch}?per_page=100")
        for rule in rules:
            if rule["type"] == "required_status_checks":
                for entry in rule["parameters"]["required_status_checks"]:
                    reqs.add((entry["context"], entry.get("integration_id")))
            if rule["type"] == "workflows":
                warnings.append(
                    "organization-required workflows are outside named status-check analysis"
                )
    except ApiError as e:
        complete = False
        warnings.append(f"rulesets unavailable: {e}")
    try:
        classic = api(f"{root}/branches/{branch}/protection/required_status_checks")
        reqs.update(classic_requirements(classic))
    except ApiError as e:
        confirmed_empty = (
            "branch not protected" in str(e).lower()
            or "required status checks not enabled" in str(e).lower()
        )
        if not confirmed_empty:
            try:
                summary = api(f"{root}/branches/{branch}")
                confirmed_empty = summary.get("protected") is False
                visible = summary.get("protection", {}).get("required_status_checks", {})
                reqs.update(classic_requirements(visible))
            except ApiError:
                confirmed_empty = False
        if not confirmed_empty:
            complete = False
            warnings.append(f"classic protection unavailable: {e}")
    head_sha, merge_sha = pr["head"]["sha"], pr.get("merge_commit_sha")
    head = observations(root, head_sha)
    merge: list[dict] = []
    if merge_sha and merge_sha != head_sha:
        try:
            merge = observations(root, merge_sha)
        except ApiError as e:
            complete = False
            warnings.append(f"test-merge evidence unavailable: {e}")
    hints: dict[str, list[str]] = {}
    if any(not any(row["name"] == name for row in head + merge) for name, _ in reqs):
        try:
            touched = flatten(f"{root}/pulls/{number}/files?per_page=100")
            # Both sides of a rename are relevant; avoid claiming exclusion for oversized diffs.
            paths = [p for f in touched for p in (f["filename"], f.get("previous_filename")) if p]
            all_paths = len(touched) == pr["changed_files"] and len(touched) <= 300
            listing = api(f"{root}/contents/.github/workflows?ref={head_sha}")
            for file in listing:
                if not file["name"].endswith((".yaml", ".yml")):
                    continue
                blob = api(f"{root}/git/blobs/{file['sha']}")
                source = base64.b64decode(blob["content"]).decode()
                found = workflow_hints(
                    file["path"], source, paths, all_paths, pr["base"]["ref"], "pull_request"
                )
                for name, reason in found.items():
                    hints.setdefault(name, []).append(reason)
        except (ApiError, ValueError, yaml.YAMLError) as e:
            warnings.append(f"workflow hints unavailable: {e}")
    latest = api(f"{root}/pulls/{number}")
    if (
        latest["head"]["sha"] != head_sha
        or latest["base"]["sha"] != pr["base"]["sha"]
        or latest["base"]["ref"] != pr["base"]["ref"]
        or latest.get("merge_commit_sha") != merge_sha
        or latest["state"] != "open"
    ):
        raise ValueError("pull request changed during collection; retry")
    return {
        "version": 1,
        "repository": repo,
        "pr": number,
        "head_sha": head_sha,
        "merge_sha": merge_sha,
        "requirements": [
            {"name": name, "app_id": app}
            for name, app in sorted(reqs, key=lambda r: (r[0], r[1] or 0))
        ],
        "rules_complete": complete,
        "warnings": warnings,
        "head": head,
        "merge": merge,
        "hints": hints,
    }
