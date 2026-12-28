"""The text side of Certo's GitHub Action (`action.yml` at the repository root).

The Action turns an issue labelled `certo` into a run, then into a pull
request or a comment. Its YAML only moves files around and calls `git` and
`gh`; what the run's task is, which outcome the result gets, and what the
pull request and the comment say are decided here, from the issue event and
Certo's JSON result (docs/reference/json-result.md), so they can be tested.

Run as `python -m certo.github_action COMMAND ...`:

- `task EVENT_JSON OUT`: write the task for the issue in the event to OUT.
- `outcome RESULT_JSON`: print `pr`, `draft` or `comment`.
- `verdict RESULT_JSON`: print the verdict (empty when there is none).
- `paths RESULT_JSON`: print the changed paths, NUL-separated, for
  `git add -A --`: only what the run changed, never an environment or a
  cache it created (the result leaves those out).
- `pr-body RESULT_JSON ISSUE OUT`: write the pull request description.
- `comment RESULT_JSON OUTCOME ISSUE OUT [PR_URL] [LOG]`: write the comment
  for the issue. OUTCOME is `pr`, `draft`, `comment`, or `publish-failed`
  when the pull request couldn't be opened or updated; LOG is Certo's
  standard error, quoted when there is no result.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from typing import Any

# GitHub refuses a pull request description or comment over 65,536
# characters; stay well below it.
MAX_BODY = 60_000
MAX_OUTPUT = 3_000
MAX_FILES = 40

FOOTER = (
    "Made by the [Certo GitHub Action](https://github.com/alessioricco/certo/blob/main/"
    "docs/guides/github-action.md). Certo ran the project's own checks; review the "
    "change before merging."
)


def issue_task(event: dict[str, Any]) -> str:
    """The task for the issue an `issues` event is about: its title, then its
    text."""
    issue = event.get("issue") or {}
    title = (issue.get("title") or "").strip()
    body = (issue.get("body") or "").strip()
    number = issue.get("number")
    if not title and not body:
        raise ValueError("The event has no issue with a title or text.")
    parts = [title] if title else []
    if body:
        parts.append(body)
    if number is not None:
        parts.append(f"(GitHub issue #{number}.)")
    return "\n\n".join(parts) + "\n"


def _changed(result: dict[str, Any] | None) -> dict[str, list[str]]:
    files = (result or {}).get("files_changed") or {}
    return {kind: list(files.get(kind) or []) for kind in ("created", "modified", "deleted")}


def changed_paths(result: dict[str, Any] | None) -> list[str]:
    """Every path the run created, modified or deleted."""
    return [path for paths in _changed(result).values() for path in paths]


def has_changes(result: dict[str, Any] | None) -> bool:
    return any(_changed(result).values())


def outcome(result: dict[str, Any] | None) -> str:
    """`pr` for verified work, `draft` for other work that changed files,
    `comment` when nothing changed or there is no result."""
    if not result or not has_changes(result):
        return "comment"
    return "pr" if result.get("verdict") == "verified" else "draft"


def _fence(text: str) -> str:
    """`text` in a code block that the text itself can't close."""
    text = text[-MAX_OUTPUT:]
    fence = "```"
    while fence in text:
        fence += "`"
    return f"{fence}text\n{text.rstrip()}\n{fence}"


def _models(result: dict[str, Any]) -> str:
    usage = result.get("usage") or {}
    names = [m.get("model") for m in usage.get("models") or [] if m.get("model")]
    return ", ".join(f"`{name}`" for name in names) or "unknown"


def _cost(result: dict[str, Any]) -> str:
    usage = result.get("usage") or {}
    if usage.get("cost") is None:
        return "unknown"
    text = f"${usage['cost']:.4f}"
    return text if usage.get("cost_known", True) else f"{text} (a model has no known price)"


def _duration(result: dict[str, Any]) -> str:
    seconds = (result.get("usage") or {}).get("duration_seconds")
    if seconds is None:
        return "unknown"
    minutes, rest = divmod(int(round(seconds)), 60)
    return f"{minutes}m {rest:02d}s" if minutes else f"{rest}s"


def _summary_lines(result: dict[str, Any]) -> list[str]:
    verdict = result.get("verdict") or "no verdict"
    lines = [
        f"**Verdict: `{verdict}`** ([what it means](https://github.com/alessioricco/certo/"
        "blob/main/docs/reference/verdicts.md))",
        "",
        f"Model: {_models(result)} · Time: {_duration(result)} · Cost: {_cost(result)}",
    ]
    if result.get("error"):
        lines += ["", f"The run stopped: {result['error']}"]
    return lines


def _checks_lines(result: dict[str, Any]) -> list[str]:
    checks = result.get("checks") or []
    if not checks:
        return ["No check ran."]
    lines = ["| Check | Status | Summary |", "|---|---|---|"]
    for check in checks:
        summary = (check.get("summary") or "").replace("|", "\\|").replace("\n", " ")
        lines.append(f"| `{check.get('name', '?')}` | {check.get('status', '?')} | {summary} |")
    for check in checks:
        if check.get("status") in ("failed", "timed_out") and check.get("output_tail"):
            lines += [
                "",
                f"<details><summary>Output of <code>{check.get('name', '?')}</code></summary>",
                "",
                _fence(check["output_tail"]),
                "",
                "</details>",
            ]
    for item in result.get("acceptance") or []:
        mark = "passed" if item.get("passed") else "failed"
        lines.append(f"- Acceptance check {mark}: {item.get('detail') or item.get('name', '')}")
    return lines


def _files_lines(result: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for kind, paths in _changed(result).items():
        if not paths:
            continue
        shown = ", ".join(f"`{p}`" for p in paths[:MAX_FILES])
        more = f" and {len(paths) - MAX_FILES} more" if len(paths) > MAX_FILES else ""
        lines.append(f"- {kind.capitalize()}: {shown}{more}")
    return lines or ["No file changed."]


def _limit(text: str) -> str:
    if len(text) <= MAX_BODY:
        return text
    return text[:MAX_BODY] + "\n\n(Cut: the full result is in the job's log.)\n"


def pr_body(result: dict[str, Any], issue: int) -> str:
    """The pull request description: what the run did and how it was
    checked. Only verified work closes the issue."""
    verified = result.get("verdict") == "verified"
    head = (
        f"Closes #{issue}."
        if verified
        else f"For #{issue}. **Not verified**: a draft for you to finish or close."
    )
    parts = [
        head,
        "",
        *_summary_lines(result),
        "",
        "### Checks",
        "",
        *_checks_lines(result),
    ]
    if result.get("limitations"):
        parts += ["", "### What Certo couldn't check", ""]
        parts += [f"- {item}" for item in result["limitations"]]
    parts += ["", "### Files", "", *_files_lines(result), "", "---", FOOTER]
    return _limit("\n".join(parts) + "\n")


def issue_comment(
    result: dict[str, Any] | None,
    kind: str,
    issue: int,
    pr_url: str = "",
    log: str = "",
) -> str:
    """The comment on the issue, for every outcome."""
    if result is None:
        parts = ["Certo couldn't run this issue."]
        if log.strip():
            parts += ["", "The end of its output:", "", _fence(log)]
        parts += ["", "Check the Action's settings and the job's log, then add the label again."]
        return _limit("\n".join(parts + ["", "---", FOOTER]) + "\n")
    if kind == "pr":
        head = f"Certo opened {pr_url or 'a pull request'}: the checks pass."
    elif kind == "draft":
        head = f"Certo opened a draft, {pr_url or 'a pull request'}: the work isn't verified."
    elif kind == "publish-failed":
        head = (
            "Certo finished, but couldn't open or update the pull request. "
            f"The job's log says why; the branch `certo/issue-{issue}` may already hold the work."
        )
    else:
        head = "Certo changed no file, so there is no pull request."
    parts = [head, "", *_summary_lines(result)]
    if kind == "comment":
        parts += ["", "### Checks", "", *_checks_lines(result)]
    return _limit("\n".join(parts + ["", "---", FOOTER]) + "\n")


def _read_json(path: str) -> dict[str, Any] | None:
    """The JSON result in `path`, or None when the run printed none."""
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return None
    if not text.strip():
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _write(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(__doc__, file=sys.stderr)
        return 2
    command, rest = args[0], args[1:]
    try:
        if command == "task" and len(rest) == 2:
            with open(rest[0], encoding="utf-8") as handle:
                event = json.load(handle)
            _write(rest[1], issue_task(event))
        elif command == "outcome" and len(rest) == 1:
            print(outcome(_read_json(rest[0])))
        elif command == "verdict" and len(rest) == 1:
            print((_read_json(rest[0]) or {}).get("verdict") or "")
        elif command == "paths" and len(rest) == 1:
            sys.stdout.write("".join(path + "\0" for path in changed_paths(_read_json(rest[0]))))
        elif command == "pr-body" and len(rest) == 3:
            result = _read_json(rest[0])
            if result is None:
                raise ValueError(f"{rest[0]} holds no result.")
            _write(rest[2], pr_body(result, int(rest[1])))
        elif command == "comment" and 4 <= len(rest) <= 6:
            log = ""
            if len(rest) == 6:
                try:
                    with open(rest[5], encoding="utf-8", errors="replace") as handle:
                        log = handle.read()
                except OSError:
                    log = ""
            pr_url = rest[4] if len(rest) >= 5 else ""
            text = issue_comment(_read_json(rest[0]), rest[1], int(rest[2]), pr_url, log)
            _write(rest[3], text)
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
