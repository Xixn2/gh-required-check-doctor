import json
from copy import deepcopy
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from gh_required_check_doctor.analysis import diagnose, workflow_hints
from gh_required_check_doctor.cli import main
from gh_required_check_doctor.github import ApiError, collect

BASE = json.loads(Path("examples/path-filter.json").read_text())
WORKFLOW = """on:
  pull_request:
    paths:
      - 'src/**'
      - '!src/docs/**'
jobs:
  test:
    name: backend-tests
    runs-on: ubuntu-latest
"""


def item(state="success", app=15368, kind="check", name="backend-tests"):
    return {"name": name, "app_id": app, "kind": kind, "state": state}


class Diagnosis(TestCase):
    def report(self, rows=None, **extra):
        data = deepcopy(BASE)
        data.update(head=rows or [])
        data.update(extra)
        return diagnose(data)

    def test_pending_and_missing(self):
        self.assertEqual(self.report()["checks"][0]["state"], "missing")
        self.assertEqual(self.report([item("queued")])["checks"][0]["state"], "running")

    def test_app_source_and_unknown_status_source(self):
        self.assertEqual(self.report([item(app=1)])["checks"][0]["state"], "missing")
        self.assertEqual(self.report([item(app=None, kind="status")])["exit_code"], 3)

    def test_check_and_commit_status_same_name(self):
        out = self.report(
            [item(), item("failure", None, "status")], requirements=[{"name": "backend-tests"}]
        )
        self.assertEqual(out["checks"][0]["state"], "failed")

    def test_merge_evidence_and_incomplete_rules(self):
        self.assertEqual(self.report([item()], merge=[item("failure")])["exit_code"], 1)
        self.assertEqual(self.report([item()], rules_complete=False)["exit_code"], 3)
        self.assertEqual(self.report([item("skipped")])["exit_code"], 0)
        self.assertEqual(self.report([item("new_conclusion")])["exit_code"], 3)

    def test_ordered_patterns(self):
        def hints(files, complete=True, text=WORKFLOW):
            return workflow_hints("ci.yml", text, files, complete, "main", "pull_request")

        self.assertIn("backend-tests", hints(["README.md", "src/docs/guide"]))
        self.assertFalse(hints(["src/test.py"]))
        self.assertFalse(hints(["README.md"], False))
        self.assertFalse(hints(["README.md"], text=WORKFLOW.replace("src/**", "[ab]/**")))
        self.assertIn(
            "backend-tests", hints(["README.md"], text=WORKFLOW.replace("pull_request:", "push:"))
        )

    def test_bad_snapshot_and_cli_codes(self):
        self.assertEqual(main(["--snapshot", "examples/path-filter.json"]), 1)
        self.assertEqual(main(["--snapshot", "missing"]), 2)
        for bad in (
            {},
            {**BASE, "head": [None]},
            {**BASE, "rules_complete": "false"},
            {**BASE, "requirements": [{}]},
        ):
            with self.assertRaises((TypeError, ValueError)):
                diagnose(bad)

    @patch("gh_required_check_doctor.github.api")
    def test_paginated_checks_and_latest_legacy_status(self, api):
        pr = {
            "state": "open",
            "head": {"sha": "abc"},
            "base": {"ref": "main", "sha": "def"},
            "merge_commit_sha": None,
        }

        def fake(path, pages=False):
            if "/pulls/" in path:
                return pr
            if "/rules/branches/" in path:
                return [
                    [
                        {
                            "type": "required_status_checks",
                            "parameters": {"required_status_checks": [{"context": "ci"}]},
                        }
                    ]
                ]
            if "/protection/" in path:
                raise ApiError("Branch not protected (HTTP 404)")
            if "check-runs?" in path:
                return [
                    {"check_runs": []},
                    {
                        "check_runs": [
                            {
                                "name": "ci",
                                "app": {"id": 123},
                                "status": "completed",
                                "conclusion": "success",
                            }
                        ]
                    },
                ]
            if "/statuses?" in path:
                return [
                    [
                        {"id": 1, "context": "ci", "state": "failure"},
                        {"id": 2, "context": "ci", "state": "success"},
                    ]
                ]
            raise AssertionError(path)

        api.side_effect = fake
        data = collect("octo/test", 2)
        self.assertEqual(len(data["head"]), 2)
        self.assertEqual(diagnose(data)["exit_code"], 0)

    def test_other_merge_checks_do_not_allow_head_only_success(self):
        report = self.report([item()], merge=[item(name="unrelated")])
        self.assertEqual(report["checks"][0]["state"], "missing")
        self.assertEqual(report["checks"][0]["ref"], "merge")

    @patch("gh_required_check_doctor.github.api")
    def test_inaccessible_classic_rules_retain_visible_requirements(self, api):
        pr = {
            "state": "open",
            "head": {"sha": "abc"},
            "base": {"ref": "main", "sha": "def"},
            "merge_commit_sha": None,
        }

        def fake(path, pages=False):
            if "/pulls/" in path:
                return pr
            if "/rules/branches/" in path:
                return [[]]
            if "/protection/" in path:
                raise ApiError("Not Found (HTTP 404)")
            if "/branches/main" in path:
                return {
                    "protected": True,
                    "protection": {"required_status_checks": {"contexts": ["ci"]}},
                }
            if "check-runs?" in path:
                return [
                    {"check_runs": [{"name": "ci", "status": "completed", "conclusion": "success"}]}
                ]
            if "/statuses?" in path:
                return [[]]
            raise AssertionError(path)

        api.side_effect = fake
        report = diagnose(collect("octo/test", 2))
        self.assertEqual(report["exit_code"], 3)
        self.assertEqual(report["checks"][0]["name"], "ci")

    def test_status_kind_and_app_id_cannot_falsely_satisfy_requirements(self):
        self.assertEqual(
            self.report(
                [item("skipped", None, "status")], requirements=[{"name": "backend-tests"}]
            )["exit_code"],
            3,
        )
        with self.assertRaises(ValueError):
            self.report([item(app=True)], requirements=[{"name": "backend-tests", "app_id": 1}])

    def test_windows_bom_snapshot(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as folder:
            evidence = Path(folder) / "검사.json"
            evidence.write_text(json.dumps(BASE, ensure_ascii=False), encoding="utf-8-sig")
            self.assertEqual(main(["--snapshot", str(evidence)]), 1)
