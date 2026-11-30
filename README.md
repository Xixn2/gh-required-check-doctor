# GitHub Required Check Doctor

English · [한국어](README.ko.md)

Find which named status checks are keeping a GitHub.com pull request waiting. The CLI reads branch requirements, check runs and commit statuses, then shows the evidence behind each verdict. An offline snapshot can be shared and replayed.

For example, a pull request that only changes documentation may still require a backend check whose workflow runs only for backend files. The example below shows both the missing check name and the path filter that may explain its absence.

## Get the source or install a release

To run the examples below, clone the repository and work from its root.

```sh
git clone https://github.com/Xixn2/gh-required-check-doctor.git
cd gh-required-check-doctor
```

To install the packaged tool in another project, download `gh_required_check_doctor-0.2.0-py3-none-any.whl` from [Releases](https://github.com/Xixn2/gh-required-check-doctor/releases) and run this command in the download directory. Use Python 3.10 or later in a virtual environment.

```sh
python -m pip install gh_required_check_doctor-0.2.0-py3-none-any.whl
```

## Choose an input

Use a saved snapshot when reproducing a colleague’s report or diagnosing a CI failure offline. For a current pull request, use `--repo OWNER/REPO --pr NUMBER` with the repository and number of the open PR. Use `web` to open the bundled example without credentials. The [sample evidence](examples/path-filter.json) shows the versioned input format. In JSON output, inspect `checks`, `requirements_complete`, `warnings` and `exit_code` together.

## Install and try

From a source checkout with Python 3.10+:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
gh-required-check-doctor --snapshot examples/path-filter.json
```

On Windows PowerShell activate the environment with `.\.venv\Scripts\Activate.ps1`. You can also invoke `.\.venv\Scripts\python.exe -m pip` directly.

The example exits 1 and reports:

```text
MISSING backend-tests (head) — no check run or commit status reported this name
  Possible cause: .github/workflows/backend.yml: paths filter excludes the changed paths
```

For live diagnosis, install GitHub CLI with support for `gh api --paginate --slurp` and sign in to the repository. Use an actual open PR number:

```sh
gh-required-check-doctor --repo OWNER/REPO --pr 42 --save evidence.json
gh-required-check-doctor --snapshot evidence.json --json
```

The live collector uses GET requests through `gh`. It examines repository rulesets and classic branch protection, the PR head and test-merge commit, check-run App IDs and the latest legacy status for each context. It reads PR files and workflow definitions if a required name has no observation. Snapshots contain repository metadata, check names and workflow hints. `--save` creates a new file.

## Interpret the report

| Exit | Meaning |
| --- | --- |
| 0 | All discovered named requirements passed, or a complete rule lookup found none. |
| 1 | Evidence shows a missing, running or failed required check. |
| 2 | Invalid arguments, invalid snapshot or a collection error. |
| 3 | Required evidence is incomplete or a status source/state cannot be determined. |

Check runs with `success`, `neutral` or `skipped` satisfy a matching requirement. An App-pinned requirement needs evidence for the expected publisher. Legacy commit statuses with an unverified publisher produce an unknown verdict for a pinned requirement. If test-merge observations exist, the report evaluates that ref. Re-run after GitHub finishes computing or updating a test merge.

The tool reports on named required status checks. Reviews, conflicts, merge queues, organization-required workflows and third-party merge policies can affect whether GitHub permits a merge. Limited access to rule settings produces an incomplete report. Workflow explanations are possible causes. Static matching handles literal job names and ordered `*`, `**`, and negative path filters. Dynamic job names, reusable workflows, complex patterns and truncated change lists require manual inspection.

## Open the diagnostic in a browser

```sh
gh-required-check-doctor web
gh-required-check-doctor web --snapshot evidence.json
gh-required-check-doctor web --repo OWNER/REPO --pr 42
```

Open the printed address (default port 8765). The form supports pasting JSON with JavaScript disabled and selecting a JSON file with JavaScript enabled. Live mode reads the specified PR once at startup using the host's GitHub CLI. Reloading the form restores that snapshot.

For another device on the same trusted network, start `gh-required-check-doctor web --bind 0.0.0.0` and visit the host computer's LAN IP and port. The host receives the submitted JSON. People who can reach the service can read its preloaded sample or snapshot. The default listens only on loopback. For shared deployments, put TLS and access control at the proxy. Use Ctrl+C to stop the host.

## Development

```sh
python -m pip install -e '.[dev]'
ruff check .
ruff format --check .
mypy src
python -m unittest discover -s tests -v
python -m build
```

Add a minimal anonymized snapshot and expected verdict when reporting a misclassification. The test suite exercises pagination, App pinning, stale legacy statuses, synthetic merge commits, filter ordering and incomplete rule access.

[GitHub status-check troubleshooting](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) · [MIT license](LICENSE) · [한국어 라이선스 안내](LICENSE.ko.md)
