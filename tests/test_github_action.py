"""The GitHub Action's text side (certo.github_action) and its action.yml."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

import certo
from certo import github_action as ga

ROOT = Path(__file__).resolve().parents[1]


def _result(verdict="verified", created=("slug.py",), **extra):
    result = {
        "verdict": verdict,
        "checks": [
            {
                "name": "pytest",
                "status": "passed" if verdict == "verified" else "failed",
                "summary": "pytest passed" if verdict == "verified" else "1 failed",
                "output_tail": "E   assert 0 == 4\n```\nnot a fence end",
            }
        ],
        "acceptance": [],
        "limitations": [],
        "files_changed": {"created": list(created), "modified": [], "deleted": []},
        "usage": {
            "duration_seconds": 84.4,
            "cost": 0.0123,
            "cost_known": True,
            "models": [{"model": "anthropic/claude-haiku-5-5"}],
        },
        "error": None,
    }
    result.update(extra)
    return result


def test_the_task_is_the_issue_title_then_its_text():
    event = {"issue": {"number": 7, "title": "Add a slug function", "body": "Lower-case it."}}
    assert ga.issue_task(event) == "Add a slug function\n\nLower-case it.\n\n(GitHub issue #7.)\n"


def test_an_issue_with_no_text_is_refused():
    with pytest.raises(ValueError):
        ga.issue_task({"issue": {"number": 1, "title": " ", "body": None}})


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (_result(), "pr"),
        (_result("retry_exhausted"), "draft"),
        (_result("inconclusive"), "draft"),
        (_result("verified", created=()), "comment"),
        (_result("unchanged", created=()), "comment"),
        (None, "comment"),
    ],
)
def test_outcome(result, expected):
    assert ga.outcome(result) == expected


def test_a_verified_pull_request_closes_the_issue_and_shows_the_checks():
    body = ga.pr_body(_result(), 7)
    assert body.startswith("Closes #7.")
    assert "**Verdict: `verified`**" in body
    assert "`anthropic/claude-haiku-5-5`" in body
    assert "$0.0123" in body and "1m 24s" in body
    assert "| `pytest` | passed | pytest passed |" in body
    assert "Created: `slug.py`" in body
    # Passing checks don't print their output.
    assert "<details>" not in body


def test_a_draft_does_not_close_the_issue_and_quotes_the_failing_output_safely():
    body = ga.pr_body(_result("retry_exhausted"), 7)
    assert "Closes" not in body
    assert "**Not verified**" in body
    assert "<details><summary>Output of <code>pytest</code></summary>" in body
    # The output contains ``` so the block must use a longer fence.
    assert "````text\n" in body


def test_the_body_stays_under_githubs_limit():
    many = [f"file_{i}.py" for i in range(5000)]
    body = ga.pr_body(_result(created=many), 1)
    assert len(body) <= ga.MAX_BODY + 100
    assert "and 4960 more" in body


def test_the_comment_says_what_happened():
    assert "opened https://x/pr/1: the checks pass" in ga.issue_comment(
        _result(), "pr", 7, "https://x/pr/1"
    )
    assert "draft" in ga.issue_comment(_result("retry_exhausted"), "draft", 7, "u")
    nothing = ga.issue_comment(_result("unchanged", created=()), "comment", 7)
    assert "changed no file" in nothing and "### Checks" in nothing
    failed = ga.issue_comment(None, "comment", 7, log="Configuration error: no model\n")
    assert "couldn't run" in failed and "Configuration error: no model" in failed


def test_the_commands_read_and_write_files(tmp_path, capsys):
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"issue": {"number": 3, "title": "T", "body": "B"}}))
    result = tmp_path / "result.json"
    result.write_text(json.dumps(_result(created=("a.py", "b.py"))))

    assert ga.main(["task", str(event), str(tmp_path / "task.md")]) == 0
    assert (tmp_path / "task.md").read_text().startswith("T\n\nB")

    assert ga.main(["outcome", str(result)]) == 0
    assert ga.main(["verdict", str(result)]) == 0
    assert ga.main(["paths", str(result)]) == 0
    assert capsys.readouterr().out == "pr\nverified\na.py\0b.py\0"

    assert ga.main(["pr-body", str(result), "3", str(tmp_path / "pr.md")]) == 0
    assert (tmp_path / "pr.md").read_text().startswith("Closes #3.")

    log = tmp_path / "log.txt"
    log.write_text("boom")
    missing = tmp_path / "none.json"
    args = ["comment", str(missing), "comment", "3", str(tmp_path / "c.md"), "", str(log)]
    assert ga.main(args) == 0
    assert "boom" in (tmp_path / "c.md").read_text()

    assert ga.main(["outcome", str(missing)]) == 0
    assert capsys.readouterr().out == "comment\n"
    assert ga.main(["pr-body", str(missing), "3", str(tmp_path / "x.md")]) == 1
    assert ga.main(["nonsense"]) == 2


def _action():
    return yaml.safe_load((ROOT / "action.yml").read_text())


def test_the_action_installs_this_certo_version():
    assert _action()["inputs"]["certo-version"]["default"] == certo.__version__


def test_the_action_never_puts_the_key_or_a_token_in_certos_environment():
    steps = _action()["runs"]["steps"]
    run = next(step for step in steps if step["name"] == "Run Certo")
    env = " ".join(str(v) for v in run.get("env", {}).values())
    assert "api-key" not in env and "token" not in env.lower()
    assert "--api-key-file" in run["run"] and "--api-key " not in run["run"]
    # Inputs reach scripts only through env, never pasted into the script.
    for step in steps:
        assert "${{" not in step.get("run", ""), step["name"]


def test_the_example_workflow_uses_this_version_and_no_stored_token():
    workflow = yaml.safe_load((ROOT / "examples" / "certo-workflow.yml.example").read_text())
    steps = workflow["jobs"]["certo"]["steps"]
    checkout = next(step for step in steps if step["uses"].startswith("actions/checkout"))
    assert checkout["with"]["persist-credentials"] is False
    action = next(step for step in steps if step["uses"].startswith("alessioricco/certo@"))
    assert action["uses"] == f"alessioricco/certo@v{certo.__version__}"
    # yaml reads the key `on` as True.
    assert workflow[True]["issues"]["types"] == ["labeled"]


def test_the_comment_says_when_the_pull_request_failed():
    text = ga.issue_comment(_result("verified"), "publish-failed", 7)
    assert "couldn't open or update the pull request" in text
    assert "`certo/issue-7`" in text


def test_an_existing_pull_request_is_updated_through_the_rest_api():
    action = (ROOT / "action.yml").read_text(encoding="utf-8")
    assert "gh pr edit" not in action
    assert 'gh api --method PATCH "repos/$REPO/pulls/$number"' in action
    comment = action.split("- name: Comment on the issue", 1)[1]
    assert "steps.publish.outcome != 'failure'" not in comment
    assert "publish-failed" in comment
