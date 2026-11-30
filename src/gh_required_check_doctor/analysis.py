"""Compare named requirements with GitHub check-run and commit-status evidence."""

from __future__ import annotations

import re
from typing import Any

import yaml


def matches(path: str, pattern: str) -> bool | None:
    if any(mark in pattern for mark in "[]{}+?\\") or pattern.startswith("/"):
        return None
    tokens = re.split(r"(\*\*/|\*\*|\*)", pattern)
    syntax = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*"}
    return (
        re.fullmatch("".join(syntax.get(token, re.escape(token)) for token in tokens), path)
        is not None
    )


def selected(path: str, patterns: list[str]) -> bool | None:
    result: bool | None = False
    for pattern in patterns:
        exclude = pattern.startswith("!")
        match = matches(path, pattern[1:] if exclude else pattern)
        if match is True:
            result = not exclude
        elif match is None:
            result = None
    return result


def workflow_hints(
    filename: str, source: str, files: list[str], complete: bool, branch: str, event: str
) -> dict[str, str]:
    workflow = yaml.load(source, Loader=yaml.BaseLoader)
    if not isinstance(workflow, dict) or not isinstance(workflow.get("jobs"), dict):
        return {}
    trigger = workflow.get("on", {})
    if isinstance(trigger, str):
        trigger = {trigger: {}}
    elif isinstance(trigger, list):
        trigger = {name: {} for name in trigger if isinstance(name, str)}
    if not isinstance(trigger, dict):
        return {}
    reason = ""
    if event not in trigger:
        reason = f"workflow has no {event} trigger"
    elif isinstance(trigger[event], dict) and event == "pull_request":
        config = trigger[event]
        for key, values, included in [
            ("branches", [branch], True),
            ("branches-ignore", [branch], False),
            ("paths", files, True),
            ("paths-ignore", files, False),
        ]:
            patterns = config.get(key)
            if isinstance(patterns, str):
                patterns = [patterns]
            if not isinstance(patterns, list) or not all(isinstance(p, str) for p in patterns):
                continue
            if key.startswith("paths") and not complete:
                continue
            outcome = [selected(value, patterns) for value in values]
            if values and all(value is (not included) for value in outcome):
                reason = f"{key} filter excludes " + (
                    "the changed paths" if key.startswith("paths") else "the target branch"
                )
                break
    if not reason:
        return {}
    return {
        str(job.get("name", key)): f"{filename}: {reason}"
        for key, job in workflow["jobs"].items()
        if isinstance(job, dict)
        and "strategy" not in job
        and "uses" not in job
        and "${{" not in str(job.get("name", key))
    }


SUCCESS = {"success", "skipped", "neutral"}
PENDING = {"pending", "queued", "in_progress", "waiting", "requested"}


def state_of(item: dict) -> str:
    state = item["state"]
    if item["kind"] == "status":
        return {
            "success": "passed",
            "pending": "running",
            "failure": "failed",
            "error": "failed",
        }.get(state, "unknown")
    if state in SUCCESS:
        return "passed"
    if state in PENDING:
        return "running"
    if state in {
        "failure",
        "error",
        "cancelled",
        "timed_out",
        "action_required",
        "stale",
        "startup_failure",
    }:
        return "failed"
    return "unknown"


def assess(requirement: dict, observations: list[dict]) -> tuple[str, str]:
    rows = [r for r in observations if r["name"] == requirement["name"]]
    if not rows:
        return "missing", "no check run or commit status reported this name"
    app = requirement.get("app_id")
    selected_rows = [r for r in rows if app in (None, -1) or r.get("app_id") == app]
    if app not in (None, -1) and any(
        r["kind"] == "status" and r.get("app_id") is None for r in rows
    ):
        return "unknown", "commit status found; its publishing App cannot be verified"
    if not selected_rows:
        return "missing", f"matching name reported by a different App (required App {app})"
    states = {state_of(r) for r in selected_rows}
    status = next(s for s in ("failed", "unknown", "running", "passed") if s in states)
    return status, ", ".join(sorted({f"{r['kind']}={r['state']}" for r in selected_rows}))


def validate(data: Any) -> None:
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("expected version 1 evidence")
    for key in ("requirements", "head", "warnings"):
        if not isinstance(data.get(key), list):
            raise TypeError(f"expected {key} array")
    if not all(isinstance(s, str) for s in data["warnings"]):
        raise ValueError("warnings must contain strings")
    if type(data.get("rules_complete")) is not bool:
        raise ValueError("rules_complete must be boolean")
    for req in data["requirements"]:
        if (
            not isinstance(req, dict)
            or not isinstance(req.get("name"), str)
            or not req["name"]
            or (req.get("app_id") is not None and type(req["app_id"]) is not int)
        ):
            raise ValueError("invalid required context")
    merge = data.get("merge", [])
    if not isinstance(merge, list):
        raise TypeError("merge must be an array")
    for row in data["head"] + merge:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("name"), str)
            or not isinstance(row.get("state"), str)
            or row.get("kind") not in ("check", "status")
            or (row.get("app_id") is not None and type(row["app_id"]) is not int)
        ):
            raise ValueError("invalid observation")
    hints = data.get("hints", {})
    if not isinstance(hints, dict) or not all(
        isinstance(v, list) and all(isinstance(s, str) for s in v) for v in hints.values()
    ):
        raise ValueError("hints must map check names to lists of evidence")


def diagnose(data: dict) -> dict:
    validate(data)
    rows = []
    for req in data["requirements"]:
        name = req["name"]
        # Once the synthetic merge has check evidence, evaluate that ref consistently.
        use_merge = bool(data.get("merge"))
        status, detail = assess(req, data["merge"] if use_merge else data["head"])
        rows.append(
            {
                "name": name,
                "app_id": req.get("app_id"),
                "state": status,
                "ref": "merge" if use_merge else "head",
                "evidence": detail,
                "hints": data.get("hints", {}).get(name, []) if status == "missing" else [],
            }
        )
    complete = data["rules_complete"]
    code = 1 if any(r["state"] in {"failed", "running", "missing"} for r in rows) else 0
    if not complete or any(r["state"] == "unknown" for r in rows):
        code = 3
    return {
        "checks": rows,
        "requirements_complete": complete,
        "warnings": data["warnings"],
        "exit_code": code,
    }
