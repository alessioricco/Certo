"""CLI entry point: `python -m certo "<task>"` (also installed as `certo`)."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shlex
import shutil
import sys
import textwrap
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from . import __version__, update_check
from .acceptance import AcceptanceCheck, AcceptanceCheckError, parse_acceptance_checks
from .api import (
    NothingToDo,
    RunOptions,
    UsageError,
    continue_budgets,
    continue_model_selection,
    load_run_ladder,
    plan_run,
    prepare_workspace,
    resolve_config,
    run_milestones,
)
from .banner import format_banner
from .config import (
    ConfigError,
    DEFAULT_PROJECTS_DIR,
    load_app_check,
    load_config,
    load_settings_files,
    take_key_file,
)
from .verification import _build_completion_contract, detect_project, run_full_verification
from .escalation import format_rung_lines
from .model_catalog import ModelCatalogEntry
from .milestones import (
    clear_state,
)
from .project_state import (
    status_path,
)
from .result import FAILING_STATES, run_result
from .run_history import append_run, note_models_in_readme, run_entry
from .cancel import RunCancelled
from .run_progress import RunProgress
from .run_report import report_relpath, write_report
from .style import paint, use_color, verdict_style
from .worktree import was_created_by_certo, worktree_warning

if TYPE_CHECKING:
    from openhands.sdk.event import ActionEvent


# The SDK takes about 2 seconds to import, so the modules that load it
# (runner, init_cmd, skills) are imported only by the commands that use
# them: `certo --version`, `--help` and `certo verify` start at once. These
# wrappers keep the names on this module, where tests replace them.
def run_task(*args: Any, **kwargs: Any) -> Any:
    from .runner import run_task as _run_task

    return _run_task(*args, **kwargs)


def init_main(*args: Any, **kwargs: Any) -> int:
    from .init_cmd import init_main as _init_main

    return _init_main(*args, **kwargs)


def check_main(*args: Any, **kwargs: Any) -> int:
    from .init_cmd import check_main as _check_main

    return _check_main(*args, **kwargs)


def run_sample_task(*args: Any, **kwargs: Any) -> Any:
    from .init_cmd import run_sample_task as _run_sample_task

    return _run_sample_task(*args, **kwargs)


_URL_FETCH_TIMEOUT_SECONDS = 15


def _flag(name: str) -> str:
    """An option as the command line spells it, for `api`'s messages."""
    return "--" + name.replace("_", "-")


def _looks_like_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


# Where the run's questions are answered: the terminal (`input`), or the
# interactive session's prompt while a run works in its thread (session.py).
_asker: Callable[[str], str] | None = None


def _ask_line(prompt: str) -> str:
    """Ask the user one line: at the terminal, or at the session's prompt.
    An answer starting with `?` is a question for `certo ask`: it is
    answered from Certo's docs, and the line is asked again."""
    while True:
        answer = (_asker or input)(prompt)
        question = answer.strip()
        if not (question.startswith("?") and question[1:].strip()):
            return answer
        _answer_from_docs(question[1:].strip())


def _answer_from_docs(question: str) -> None:
    """`certo ask QUESTION`, from a prompt; its failure never ends the run."""
    try:
        _main(["ask", question])
    except SystemExit:
        pass
    except Exception as exc:  # noqa: BLE001 - a help question must not stop the run
        print(f"certo ask failed: {exc}", file=sys.stderr)


# The folders this interactive session already ran a task in; None outside
# a session.
_session_folders: set[str] | None = None
# About the session's run working now: "checkpoints" is (project folder, how
# many checkpoints it had before the run), for /diff and /undo afterwards.
_session_run: dict[str, Any] = {}


def _in_session() -> bool:
    """True while a run works inside the interactive session, whose prompt
    answers its questions."""
    return _asker is not None


def _continue_hint(resume_hint: str) -> str:
    return "type a message to continue it" if _in_session() else resume_hint


def _unproven_states() -> tuple[str, ...]:
    from .result import UNPROVEN_STATES

    return UNPROVEN_STATES


def _confirm_pending_actions(pending: Sequence[ActionEvent]) -> bool:
    """Interactive terminal handler for `CERTO_CONFIRM_MODE=always`:
    prints each pending action and asks the user to approve or reject it.
    Any answer other than an explicit yes rejects — the safer default for
    a prompt nobody may be watching closely.
    """
    print("\n--- Confirmation required (CERTO_CONFIRM_MODE=always) ---")
    for action in pending:
        print(f"  {action.tool_name}: {action.action}")
    answer = _ask_line("Approve? [y/N] ").strip().lower()
    return answer in ("y", "yes")


def _prompt_for_continuation(narrative: str) -> str | None:
    """Interactive terminal handler for `CERTO_INTERACTIVE=yes`: prints
    the agent's latest reply and lets the user type a follow-up, or press
    Enter to accept it as done. The SDK can't tell a genuine clarifying
    question apart from real completion (see agent.py's `_AUTONOMOUS_SUFFIX`
    docstring), so this always offers the choice rather than guessing which
    one just happened.
    """
    if narrative:
        print(f"\n{narrative}\n")
    reply = _ask_line("Your reply (Enter to finish the task): ").strip()
    return reply or None


_DESCRIBED_CANDIDATES = 3


def _first_sentence(text: str, limit: int = 110) -> str:
    """The first sentence of `text`, on one line, cut to `limit` characters."""
    text = " ".join(text.split())
    match = re.search(r"(?<=[.!?])\s", text)
    sentence = text[: match.start()] if match else text
    return sentence if len(sentence) <= limit else sentence[: limit - 1] + "…"


def _prompt_for_model_choice(
    candidates: list[ModelCatalogEntry], recommended_index: int, reason: str
) -> int:
    """Interactive terminal handler for `CERTO_MODEL_SELECTION=auto`: shows
    the full ranked candidate list and lets the user accept the recommended
    one (Enter) or type the number of an alternative instead.
    """
    print(f"\n{reason}")
    for i, entry in enumerate(candidates):
        ratings = ", ".join(f"{axis}={value:g}" for axis, value in entry.ratings.items())
        marker = " (recommended)" if i == recommended_index else ""
        print(f"  [{i}] {entry.name}{marker} — {ratings}")
        # A description can be a paragraph: its first sentence, for the
        # first few candidates only, so the list fits on a screen.
        if entry.description and (i < _DESCRIBED_CANDIDATES or i == recommended_index):
            print(f"      {_first_sentence(entry.description)}")
    answer = _ask_line(
        f"Use recommended model [{candidates[recommended_index].name}]? [Y/n or a number]: "
    ).strip()
    if not answer or answer.lower() in ("y", "yes"):
        return recommended_index
    try:
        choice = int(answer)
    except ValueError:
        return recommended_index
    if 0 <= choice < len(candidates):
        return choice
    return recommended_index


def _confirm_escalation(question: str) -> bool:
    """Interactive terminal handler for an escalation climb: Enter or yes
    climbs, anything else stops with the current verdict."""
    try:
        answer = _ask_line(f"\n{question} [Y/n] ").strip().lower()
    except EOFError:
        return False
    return answer in ("", "y", "yes")


def _print_progress(line: str) -> None:
    print(line, flush=True)


def resolve_task_source(value: str) -> str:
    """Resolve the `task` argument to actual task text.

    Checked in order: an http(s) URL is fetched (the scheme check is also
    what keeps a bare `file://...` value from ever reaching urlopen); else an
    existing local file is read; else the value is used as literal task
    text, unchanged.
    """
    if _looks_like_url(value):
        try:
            with urllib.request.urlopen(value, timeout=_URL_FETCH_TIMEOUT_SECONDS) as resp:
                content = resp.read().decode("utf-8")
        except (urllib.error.URLError, UnicodeDecodeError) as exc:
            raise ValueError(f"Failed to fetch task from URL {value!r}: {exc}") from exc
    elif os.path.isfile(value):
        try:
            with open(value, encoding="utf-8") as f:
                content = f.read()
        except OSError as exc:
            raise ValueError(f"Failed to read task file {value!r}: {exc}") from exc
    else:
        return value

    content = content.strip()
    if not content:
        raise ValueError(f"Task content from {value!r} is empty")
    return content


def resolve_acceptance_checks(value: str) -> list[AcceptanceCheck]:
    """Resolve the `--acceptance-checks` argument to parsed `AcceptanceCheck`
    objects — a JSON array of check definitions, either read from an
    existing local file or given inline (same "existing file wins over
    literal text" pattern as `resolve_task_source`, minus the URL-fetch
    case: an acceptance-check *list* has no legitimate reason to come from
    a remote URL the way a task description might).
    """
    if os.path.isfile(value):
        try:
            with open(value, encoding="utf-8") as f:
                raw = f.read()
        except OSError as exc:
            raise ValueError(f"Failed to read acceptance checks file {value!r}: {exc}") from exc
    else:
        raw = value

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"--acceptance-checks must be valid JSON: {exc}") from exc
    if not isinstance(data, list):
        # ValueError, not TypeError (ruff's TRY004 suggestion): every error
        # this function raises must be a ValueError so main()'s single
        # `except ValueError` catches all of them uniformly.
        raise ValueError(  # noqa: TRY004
            "--acceptance-checks must be a JSON array of check objects."
        )

    try:
        return parse_acceptance_checks(data)
    except AcceptanceCheckError as exc:
        raise ValueError(str(exc)) from exc


# The subcommands `_main` dispatches before argparse runs, listed in `certo
# --help` the way argparse lists options.
_COMMANDS: tuple[tuple[str, str], ...] = (
    ("init [FOLDER]", "Create a ready-to-use workspace: settings, a model and sample tasks."),
    ("check", "Test that the configured model works, with one small real call."),
    ("verify [PATH]", "Run Certo's checks on a project, without an agent or a model."),
    ("bench", "Compare models and strategies on tasks graded by hidden tests."),
    ("checkpoints [PATH]", "List the snapshots Certo took of a project during its runs."),
    ("rollback N [PATH]", "Put a project's files back as they were at checkpoint N."),
    (
        "report [PATH]",
        "Write the last run's problems to one file, to share with Certo's maintainers.",
    ),
    ("ask QUESTION", "Answer a question about Certo from its own docs, with links."),
    ("explain QUESTION", "Answer a question about the project from its files; changes nothing."),
    ("skills", "See, add and remove the skills a run gets."),
    ("models", "Manage your model files: update or check the list, secure the keys."),
    ("mcp", "Run Certo as an MCP server, for an editor or an agent."),
)


def _commands_help(width: int | None = None) -> str:
    """The "commands:" section of `certo --help`, laid out as argparse lays
    out options: names indented 2, help from column 24, wrapped to the
    terminal's width."""
    if width is None:
        width = shutil.get_terminal_size().columns - 2
    help_col = 24
    lines = ["commands:"]
    for name, text in _COMMANDS:
        wrapped = textwrap.wrap(text, max(width - help_col, 20))
        head = f"  {name}"
        if len(head) + 2 > help_col:
            lines.append(head)
        else:
            lines.append(head.ljust(help_col) + wrapped.pop(0))
        lines.extend(" " * help_col + line for line in wrapped)
    lines.append("")
    lines.append("Each command takes --help.")
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="certo",
        description="Run a coding task through Certo.",
        epilog=_commands_help(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "task",
        nargs="?",
        default=None,
        help=(
            "The task to give the agent — literal text, a path to a local "
            "file containing it, or an http(s) URL to fetch it from. With "
            "--resume it is optional, and is sent as an extra instruction."
        ),
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help=(
            "Continue the last run in this folder (or --project) from where it "
            "stopped, using the state Certo keeps in .certo/. The agent gets "
            "its earlier conversation back when it is saved, and Certo's "
            "record of the last verdict and failing checks."
        ),
    )
    milestones = parser.add_mutually_exclusive_group()
    milestones.add_argument(
        "--milestones",
        action="store_true",
        help=(
            "Run the task file milestone by milestone: each '## Milestone N: title' "
            "heading starts one, run in its own conversation and verified before "
            "the next starts. A milestone may hold an ```acceptance block, the same "
            "JSON as --acceptance-checks. --resume continues the first milestone "
            "not verified. A task file with two or more such headings, numbered "
            "1, 2, 3..., runs this way without the flag."
        ),
    )
    parser.add_argument(
        "--from-milestone",
        type=int,
        default=None,
        metavar="N",
        help=(
            "With a task file in milestones: start at milestone N (as Certo numbers "
            "them, 'Milestone N of M'), skipping those before it. Without it, a task "
            "file run again in the same project goes on from the first milestone "
            "not verified; --from-milestone 1 starts again from the first."
        ),
    )
    milestones.add_argument(
        "--no-milestones",
        action="store_true",
        help=(
            "Send a task file written in milestones as one task, as it is, instead "
            "of running it milestone by milestone."
        ),
    )
    milestones.add_argument(
        "--make-milestones",
        action="store_true",
        help=(
            "Before the run, have a model split a task with no milestones into "
            "milestones, saved as .certo/milestones.md in the project, then run them "
            "as --milestones does. The model: CERTO_PLANNER_MODEL, else the 'planning' "
            "task profile with --auto-model or --escalate, else the run's own. A task "
            "the planner keeps as one milestone runs as it is."
        ),
    )
    milestones.add_argument(
        "--milestone-count",
        type=int,
        metavar="N",
        default=None,
        help=(
            "With --make-milestones (and turning it on): the planner splits the task "
            "into exactly N milestones (2 to 20) instead of choosing how many. A plan "
            "with another number, after one more try, runs as written, with a note."
        ),
    )
    parser.add_argument(
        "--execution",
        choices=("local", "docker"),
        default=None,
        help=("Override CERTO_EXECUTION for this run. Defaults to the value in .env (or 'local')."),
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=None,
        metavar="N",
        help=(
            "Override CERTO_MAX_ITERATIONS for this run: the most steps the agent "
            "may take. In milestone mode each milestone gets N steps."
        ),
    )
    parser.add_argument(
        "--max-time",
        type=int,
        default=None,
        metavar="MINUTES",
        help=(
            "Override CERTO_MAX_TASK_SECONDS for this run, in minutes: the time "
            "budget. In milestone mode each milestone gets MINUTES."
        ),
    )
    parser.add_argument(
        "--model",
        default=None,
        help=(
            "Override CERTO_LLM_MODEL for this run only, without touching .env — "
            "e.g. to compare how two models handle the same task."
        ),
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="Override CERTO_LLM_API_KEY for this run only (pairs with --model when swapping providers).",
    )
    parser.add_argument(
        "--api-key-file",
        default=None,
        metavar="PATH",
        help=(
            "As --api-key, but read the key from this file, then delete the file "
            "before the agent starts. For CI: the key is never in the environment or "
            "on the command line, where the agent's shell could read it."
        ),
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="Override CERTO_LLM_BASE_URL for this run only (e.g. to point at a local model endpoint).",
    )
    parser.add_argument(
        "--reasoning-effort",
        default=None,
        help=(
            "Override CERTO_LLM_REASONING_EFFORT for this run only, without touching "
            ".env — e.g. to compare how the same model behaves at different "
            "effort levels. Common values: none | minimal | low | medium | "
            "high | xhigh | max (provider-neutral; none or off disables "
            "reasoning; leave unset for the default)."
        ),
    )
    parser.add_argument(
        "--project",
        default=None,
        help=(
            "Project name. The agent's workspace becomes "
            "<CERTO_PROJECTS_DIR>/<project> (created if missing), so each "
            "project's generated software lands in its own subfolder. "
            "Defaults to CERTO_WORKSPACE when omitted."
        ),
    )
    parser.add_argument(
        "--agents-md",
        default=None,
        help=(
            "Content to write as this project's AGENTS.md before running the "
            "task — persistent, project-specific facts/conventions the agent "
            "picks up on this and every future task against the same "
            "project. Requires --project (there's no project directory to "
            "write into otherwise)."
        ),
    )
    parser.add_argument(
        "--independent-tests",
        action="store_true",
        help=(
            "Before the build, have a separate conversation write tests from "
            "the task and the project as it is then; after the verdict, run "
            "them and report the result. Report only: the verdict doesn't "
            "change. Local runs only. The same as CERTO_INDEPENDENT_TESTS=yes."
        ),
    )
    parser.add_argument(
        "--independent-tests-strict",
        action="store_true",
        help=(
            "Like --independent-tests, but a 'verified' run whose independent "
            "tests failed ends 'independent_failed' (exit 1). The same as "
            "CERTO_INDEPENDENT_TESTS_STRICT=yes."
        ),
    )
    parser.add_argument(
        "-i",
        "--interactive",
        action="store_true",
        help=(
            "In a terminal: open the interactive session (as `certo` alone does) and "
            "start TASK in it. Without a terminal: "
            "allow the agent to pause and ask you a question instead of "
            "always pushing forward autonomously. When the initial run "
            "reaches a normal stop, you'll be prompted at the terminal to "
            "reply (continuing the task) or press Enter to accept it as "
            "done. Only the initial run is interactive — the automated "
            "task_tracker-completion and test-verification retry loops "
            "that follow still run fully autonomously, same as today. Off "
            "by default (current fully-autonomous behavior unchanged)."
        ),
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help=(
            "Print the full output of the agent: the whole system prompt, the "
            "task with the skills Certo adds, and the SDK's own logs. By default "
            "each of these is one line. The same as CERTO_VERBOSE=yes."
        ),
    )
    parser.add_argument(
        "--auto-model",
        action="store_true",
        help=(
            "Pick the best-fit model for this task from a hand-curated "
            "catalog (models.yaml, or CERTO_MODELS_FILE), scored by task "
            "type instead of always using CERTO_LLM_MODEL. Falls back to the next "
            "candidate on a provider-level failure (auth/rate-limit/outage) "
            "or a failed verification/task_tracker retry. Combine with "
            "--interactive to be prompted before each choice instead of it "
            "deciding automatically. Off by default (current single-model "
            "behavior unchanged)."
        ),
    )
    parser.add_argument(
        "--escalate",
        nargs="?",
        const="",
        default=None,
        metavar="LADDER",
        help=(
            "Start on the first model of a ladder from escalation.yaml and move to the "
            "next one only when Certo's verification shows the model couldn't finish, or "
            "its provider fails. LADDER names a ladder under escalation.ladders; without "
            "it, the ladder named 'default' is used, else one built from the ratings. "
            'With only one value after it (certo --escalate "task"), that value is the '
            "task. Can't be combined with --auto-model or --model."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help=(
            "Print the run's result as JSON on standard output, and everything else "
            "on standard error: the verdict, the checks, the cost and more, in the "
            "format described in docs/reference/json-result.md."
        ),
    )
    parser.add_argument(
        "--require-verification",
        action="store_true",
        help=(
            "Treat an 'inconclusive' verification result (nothing runnable "
            "confirmed the software works — e.g. an unknown project type, a "
            "missing tool, or a project with no tests yet) or an 'unchanged' "
            "one (the agent changed no file) as a failure: nonzero exit, same "
            "as retry_exhausted/timed_out/stuck/etc. Off by default — both "
            "exit 0, since nothing was proven broken, only unproven."
        ),
    )
    parser.add_argument(
        "--acceptance-checks",
        default=None,
        help=(
            "Optional, opt-in machine-checkable acceptance criteria: a JSON "
            "array of check objects, either given inline or as a path to a "
            "local JSON file. Each object is "
            '{"kind": "file_exists"|"file_contains", "path": "relative/path", '
            '"contains": "text" (file_contains only), "required": true '
            '(default), "description": "..."}. `path` is always resolved '
            "relative to the task's own workspace and cannot escape it "
            "(absolute paths and '..' are rejected). A failing required "
            "check downgrades an otherwise-'verified' result to "
            "'acceptance_failed'; a failing optional check is recorded but "
            "never blocks 'verified'."
        ),
    )
    return parser


# Final verdicts that exit nonzero (result.py, shared with the MCP server).
_FAILING_STATES = FAILING_STATES


def _build_verify_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="certo verify",
        description=(
            "Run Certo's verification on a project without an agent or an LLM: "
            "project detection, the project's own environment, then every check "
            "Certo runs after an agent finishes. No CERTO_LLM_MODEL needed."
        ),
    )
    parser.add_argument(
        "path", nargs="?", default=".", help="Project directory (default: current directory)."
    )
    parser.add_argument(
        "--require-verification",
        action="store_true",
        help="Exit nonzero for 'inconclusive' too, not only for a failure.",
    )
    return parser


def verify_main(argv: list[str]) -> int:
    """`certo verify [PATH]`: the post-agent verification on its own.

    Same pipeline as runner.py's post-hoc check (`run_full_verification`),
    run locally against PATH once, with no retries (there's no agent to send
    a failure back to), so a failure is final here.
    """
    args = _build_verify_parser().parse_args(argv)
    path = os.path.abspath(args.path)
    if not os.path.isdir(path):
        print(f"Error: {args.path} is not a directory", file=sys.stderr)
        return 1

    detection = detect_project(path)
    print(f"Project: {path} ({detection.language})")
    try:
        app = load_app_check()
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    run = run_full_verification(path, app=app)
    for notice in run.notices:
        print(f"Certo: {notice}")
    for check in run.checks:
        print(
            f"  {check.status:<11} {check.name}" + (f"  ({check.command})" if check.command else "")
        )
    for check in run.failing + run.timed_out_checks:
        if check.output.strip():
            print(f"\n--- {check.name} output ---\n{check.output.rstrip()}")

    state = run.state
    print(f"\nVerification: {state}")
    contract = _build_completion_contract("certo verify", run, skipped=False, aborted=False)
    for note in contract.limitations:
        print(f"  - {note}")
    if state in _FAILING_STATES:
        return 1
    if args.require_verification and state == "inconclusive":
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    check = None if argv[:1] == ["bench"] else _start_update_check()
    try:
        return _main(argv)
    finally:
        line = check.notice() if check is not None else None
        if line:
            print(f"\n{line}", file=sys.stderr)


def _start_update_check() -> update_check.UpdateCheck | None:
    """A check for a newer Certo on PyPI, or None (update_check.py). The
    settings files are read into a copy of the environment, so
    CERTO_UPDATE_CHECK=0 in a `.env` works before the command loads it."""
    try:
        environ = dict(os.environ)
        load_settings_files(environ=environ)
        return update_check.start(environ)
    except Exception:  # noqa: BLE001 - never let the check stop a command
        return None


def _main(argv: list[str]) -> int:
    # `verify`, `init`, `check`, `models`, `skills`, `bench`, `checkpoints`,
    # `mcp`, `rollback`, `report` and `ask` are
    # subcommands only as the exact, whole first argument. A task is always
    # one argument (quoted), so "verify the login flow" or "init a repo" can
    # never match, and `certo -- verify` still runs the one-word task.
    if argv and argv[0] == "verify":
        return verify_main(argv[1:])
    if argv and argv[0] == "init":
        return init_main(argv[1:], run_sample=run_sample_task)
    if argv and argv[0] == "check":
        return check_main(argv[1:])
    if argv and argv[0] == "models":
        from .models_cmd import models_main

        return models_main(argv[1:])
    if argv and argv[0] == "skills":
        from .skills_cmd import skills_main

        return skills_main(argv[1:])
    if argv and argv[0] == "bench":
        from .bench import bench_main

        return bench_main(argv[1:])
    if argv and argv[0] == "checkpoints":
        from .checkpoints_cmd import checkpoints_main

        return checkpoints_main(argv[1:])
    if argv and argv[0] == "mcp":
        from .mcp_server import mcp_main

        return mcp_main(argv[1:])
    if argv and argv[0] == "rollback":
        from .checkpoints_cmd import rollback_main

        return rollback_main(argv[1:])
    if argv and argv[0] == "ask":
        from .ask_cmd import ask_main

        return ask_main(argv[1:])
    if argv and argv[0] == "explain":
        from .explain_cmd import explain_main

        return explain_main(argv[1:])
    if argv and argv[0] == "report":
        from .report_cmd import report_main

        return report_main(argv[1:])
    # In a terminal, `certo` alone and `certo -i [TASK]` open the interactive
    # session (session.py); scripts, pipes and --json keep the plain run.
    from .session import first_task, is_terminal

    if is_terminal() and (not argv or argv in (["-i"], ["--interactive"])):
        return _session([])
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.interactive and not args.json and is_terminal():
        return _session(first_task(argv))
    if not args.json:
        return _run_task_command(args, parser, None)
    # stdout carries only the JSON result: everything a run prints goes to
    # stderr instead (docs/reference/json-result.md).
    out = sys.stdout
    holder: dict[str, Any] = {}
    with contextlib.redirect_stdout(sys.stderr):
        code = _run_task_command(args, parser, holder)
    if "result" in holder:
        out.write(json.dumps(holder["result"], indent=2) + "\n")
        out.flush()
    return code


def _session(first: list[str]) -> int:
    """The interactive session, running tasks and commands through this
    module, as the command line would."""
    from .session import session_main

    def run(argv: list[str], live: Any = None) -> dict[str, Any] | None:
        """One run, in the session's run thread: its questions go to the
        session's prompt, its progress to the status line (`live`)."""
        global _asker
        parser = _build_parser()
        try:
            args = parser.parse_args(argv)
        except SystemExit:
            return None
        holder: dict[str, Any] = {}
        _asker = live.ask if live is not None else None
        _session_run.clear()
        try:
            _run_task_command(
                args, parser, holder, on_progress=live.watch if live is not None else None
            )
        finally:
            _asker = None
            if live is not None:
                live.undo_point = _undo_point(_session_run.get("checkpoints"))
        return holder.get("result")

    def command(name: str, argv: list[str]) -> int:
        try:
            return _main([name, *argv])
        except SystemExit as exc:  # a usage error, already printed
            return int(exc.code or 0)

    global _session_folders
    _session_folders = set()
    from .config import forget_settings_files, skip_folder_env

    # The folder is the user's project: its .env is the app's, not Certo's.
    skip_folder_env(True)
    forget_settings_files()  # anything an earlier read took from it
    try:
        return session_main(run, command, first)
    finally:
        skip_folder_env(False)
        _session_folders = None


def _count_checkpoints(workspace: str) -> int:
    from .checkpoints import git_available, list_checkpoints

    try:
        return len(list_checkpoints(workspace)) if git_available() else 0
    except Exception:  # noqa: BLE001 - only for /diff and /undo, never the run
        return 0


def _undo_point(before: tuple[str, int] | None) -> tuple[str, int] | None:
    """(project folder, checkpoint number) holding the files as the run
    that just ended found them, for the session's /diff and /undo."""
    if before is None:
        return None
    from .checkpoints import run_start

    try:
        start = run_start(*before)
    except Exception:  # noqa: BLE001 - only for /diff and /undo, never the run
        return None
    return (before[0], start.number) if start is not None else None


def _offer_setup() -> bool:
    """`certo "task"` with no model set anywhere, in a terminal: ask whether
    to set one up now, and do it. True when a model is saved and its test
    call passed, so the task can go on. Never in a script, a pipe or the
    session (which has its own /setup), and never when a model is named but
    something else is wrong: that error is the answer."""
    from .session import is_terminal

    if _in_session() or not is_terminal() or (os.environ.get("CERTO_LLM_MODEL") or "").strip():
        return False
    from .init_cmd import Cancelled, Prompter
    from .quick_setup import quick_setup

    prompter = Prompter()
    print("No model is set up yet, and Certo needs one to work.")
    try:
        if not prompter.confirm("Set one up now? It takes a question or two"):
            return False
    except Cancelled:
        return False
    ok = quick_setup(prompter)
    if ok:
        print()
    return ok


def _written_in_milestones(args: argparse.Namespace, task: str | None) -> int:
    """How many milestones the task file is written in, when the run should
    switch to milestones by itself: a file (not text or a URL), a new run,
    neither --milestones nor --no-milestones given. 0 otherwise."""
    from .milestones import written_in_milestones

    if task is None or args.milestones or args.no_milestones or args.resume:
        return 0
    if not os.path.isfile(args.task):
        return 0
    return written_in_milestones(task)


def _project_from_task(args: argparse.Namespace, task: str | None, cfg: Any) -> str | None:
    """The project name Certo picks for a new task run from a Certo
    workspace without --project, after printing it; None when Certo keeps
    the folder it runs in (a project given, a resume, CERTO_WORKSPACE set
    elsewhere, or a folder that is itself a project)."""
    from .project_root import is_certo_workspace, project_name_for_task, unused_project_name

    if args.project is not None or args.resume or task is None:
        return None
    if os.path.abspath(cfg.workspace) != os.getcwd():
        return None
    if not is_certo_workspace(cfg.workspace, cfg.projects_dir):
        return None
    wanted = project_name_for_task(args.task, task)
    name = unused_project_name(cfg.projects_dir, wanted)
    where = os.path.normpath(os.path.join(cfg.projects_dir, name))
    print(f"Project: {where}, named after the task. The agent works only in that folder.")
    if name != wanted:
        print(
            f"  {os.path.normpath(os.path.join(cfg.projects_dir, wanted))} already exists; "
            f"--project {wanted} works on it instead."
        )
    return name


def _make_milestones(
    args: argparse.Namespace, options: RunOptions, cfg: Any, task: str | None
) -> str | int:
    """`--make-milestones`: the planner's milestone task, saved in the
    project's `.certo/` and set as the task file to run in milestones (the
    text is returned); the task as it was when the planner kept it as one;
    or an exit code when the run must stop."""
    from .milestone_planner import choose_planner, plan_milestones, save_plan
    from .milestones import written_in_milestones

    if args.resume or args.from_milestone is not None:
        flag = "--resume" if args.resume else "--from-milestone"
        print(
            f"Error: --make-milestones can't be combined with {flag}: it writes a new plan. "
            "To continue a plan it wrote: certo --resume.",
            file=sys.stderr,
        )
        return 1
    if task is None:  # only with --resume, refused above
        return 1
    if written_in_milestones(task):
        print(
            f"Error: {args.task} is already written in milestones; run it without "
            "--make-milestones.",
            file=sys.stderr,
        )
        return 1
    try:
        planner, how = choose_planner(cfg)
        # The plan goes in the project's .certo/: the folder is made now, so
        # Certo still knows it created it.
        prepare_workspace(cfg, options)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Planning milestones with {planner.model} ({how})...", flush=True)
    planned = plan_milestones(task, planner, count=args.milestone_count)
    cost = f", ${planned.cost:.4f}" if planned.cost else ""
    if planned.text is None:
        if planned.note:
            print(f"Certo: {planned.note}.")
        print(f"Certo: {planned.reason}. The task runs as one, as it is.")
        return task
    if planned.note:
        print(f"Certo: {planned.note}.")
    while True:
        path = save_plan(cfg.workspace, planned.text)
        print(
            f"Plan: {len(planned.titles)} milestones, written by {planned.model} in "
            f"{planned.seconds:.0f}s{cost}. Saved as {path}"
        )
        for number, title in enumerate(planned.titles, start=1):
            print(f"  {number}. {title}")
        print(f"Edit it and run it again any time: certo --milestones {shlex.quote(path)}")
        if not (cfg.interactive or _in_session()):
            break
        answer = _ask_about_plan()
        if answer == "go":
            break
        if answer == "stop":
            print("Stopped before the first milestone. The plan is kept.")
            return 0
        _ask_line(f"Edit {path}, save it, then press Enter: ")
        planned = _read_edited_plan(path, planned)
        if planned is None:
            return 1
        if not planned.titles:
            break  # unchanged
    from .milestones import clear_state

    clear_state(cfg.workspace)  # a new plan: its milestones start from 1
    args.milestones = True
    args.task = path
    with open(path, encoding="utf-8") as f:
        return f.read()


def _between_milestones(done: int, nxt, total: int) -> tuple[bool, str]:
    """`--interactive` and the session: after a verified milestone, go on,
    go on with a note for the next one, or stop (the plan is kept)."""
    answer = _ask_line(
        f"\nMilestone {done} of {total} is verified. Next: milestone {nxt.number}, {nxt.label}.\n"
        "Press Enter to go on, type a note for the next milestone, or s to stop: "
    ).strip()
    if answer.lower() in ("s", "stop"):
        return False, ""
    return True, answer


def _ask_about_plan() -> str:
    """`--interactive`: run the plan, edit it first, or stop."""
    print("\n  1. Run it\n  2. Let me edit the file first\n  3. Stop")
    answer = _ask_line("Your choice [1]: ").strip()
    return {"": "go", "1": "go", "2": "edit", "3": "stop"}.get(answer, "go")


def _read_edited_plan(path: str, before: Any) -> Any:
    """The plan after the user edited it: shown again (unless unchanged),
    or None when it no longer reads as milestones."""
    from dataclasses import replace as _replace

    from .milestones import MilestoneError, parse_milestones

    with open(path, encoding="utf-8") as f:
        text = f.read()
    if text == before.text:
        return _replace(before, titles=())
    try:
        plan = parse_milestones(text)
    except MilestoneError as exc:
        print(f"Error: {path}: {exc}", file=sys.stderr)
        return None
    titles = tuple(m.label for m in plan.milestones)
    return _replace(before, text=text, titles=titles, model=f"{before.model}, edited by you")


def _run_task_command(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    holder: dict[str, Any] | None,
    on_progress: Callable[[RunProgress], None] | None = None,
) -> int:
    """`certo "task"` after its flags are parsed. With `holder`, the run's JSON
    result is put in `holder["result"]` once the run has started.
    `on_progress` (the interactive session) gets the run's progress to show
    live; the periodic progress line is then not printed."""
    if args.task is None and args.escalate and not args.resume:
        # `certo --escalate "task"`: LADDER is optional, so argparse took the
        # task for a ladder name. A ladder with no task can't run, so it was
        # the task, on the default ladder. (`certo --escalate hard "task"`
        # still names the ladder.)
        args.task, args.escalate = args.escalate, ""
    if args.task is None and not args.resume:
        parser.error("the following arguments are required: task")
    if args.milestone_count is not None:
        from .milestone_planner import MAX_MILESTONE_COUNT, MIN_MILESTONE_COUNT

        if not MIN_MILESTONE_COUNT <= args.milestone_count <= MAX_MILESTONE_COUNT:
            parser.error(
                f"--milestone-count must be from {MIN_MILESTONE_COUNT} to {MAX_MILESTONE_COUNT}"
            )
        args.make_milestones = True

    if args.api_key_file is not None:
        if args.api_key is not None:
            parser.error("--api-key and --api-key-file can't be used together")
        try:
            args.api_key = take_key_file(args.api_key_file)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    task = None
    if args.task is not None:
        try:
            task = resolve_task_source(args.task)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
    # A task file written in milestones runs in milestones (DECISIONS.md).
    auto_milestones = _written_in_milestones(args, task)
    if auto_milestones:
        args.milestones = True
        print(
            f"Certo: {args.task} is written in {auto_milestones} milestones, so it runs "
            "milestone by milestone (--no-milestones runs it as one task)."
        )

    options = RunOptions(
        project=args.project,
        model=args.model,
        api_key=args.api_key,
        base_url=args.base_url,
        reasoning_effort=args.reasoning_effort,
        escalate=args.escalate,
        auto_model=args.auto_model,
        execution=args.execution,
        interactive=args.interactive,
        independent_tests=True if args.independent_tests else None,
        independent_tests_strict=args.independent_tests_strict,
        verbose=args.verbose,
        agents_md=args.agents_md,
        max_steps=args.max_steps,
        max_minutes=args.max_time,
    )
    try:
        cfg = resolve_config(options, load=lambda: load_config(), spell=_flag)
    except UsageError as exc:
        print(f"Error: {exc}.", file=sys.stderr)
        return 1
    except ConfigError as exc:
        # In a terminal, with no model at all: offer to set one up now, then
        # go on with the task (quick_setup.py).
        chooses = args.model is not None or args.auto_model or args.escalate is not None
        if chooses or holder is not None or not _offer_setup():
            print(f"Configuration error: {exc}", file=sys.stderr)
            return 1
        try:
            cfg = resolve_config(options, load=lambda: load_config(), spell=_flag)
        except (UsageError, ConfigError) as again:
            print(f"Configuration error: {again}", file=sys.stderr)
            return 1
    # In a Certo workspace, a new task gets its own project folder, named
    # after the task: the agent's root (project_root.py).
    named = _project_from_task(args, task, cfg)
    if named is not None:
        args.project = named
        options = replace(options, project=named)
        try:
            cfg = resolve_config(options, load=lambda: load_config(), spell=_flag)
        except (UsageError, ConfigError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
    if args.make_milestones:
        made = _make_milestones(args, options, cfg, task)
        if isinstance(made, int):
            return made
        task = made
    try:
        plan = plan_run(
            cfg,
            task=task,
            resume=args.resume,
            milestones_file=args.task if args.milestones and not args.resume else None,
            from_project=args.project is not None,
            want_milestones=args.milestones,
            from_milestone=args.from_milestone,
            spell=_flag,
        )
    except NothingToDo as exc:
        print(exc)
        return 0
    except UsageError as exc:
        hint = (
            " It has milestone headings, so Certo read it as milestones; "
            "--no-milestones sends it as one task."
            if auto_milestones
            else ""
        )
        print(f"Error: {exc}{hint}", file=sys.stderr)
        return 1
    resume_from = plan.resume_from
    milestone_state = plan.milestones
    milestone_restart = plan.restart

    # A resume, or a milestone file run again, keeps how the run it continues
    # chose its models, unless the user chooses now.
    continued = resume_from
    if continued is None and milestone_state is not None:
        from .project_state import load_record

        continued = load_record(cfg.workspace)
    cfg, mode_note = continue_model_selection(
        cfg,
        continued,
        model_flag=args.model is not None or args.escalate is not None or args.auto_model,
    )
    if mode_note:
        print(mode_note)
    cfg, budget_note = continue_budgets(
        cfg,
        continued,
        time_flag=args.max_time is not None,
        steps_flag=args.max_steps is not None,
    )
    if budget_note:
        print(budget_note)
    if _in_session():
        # The user is there: a message that changes no file (a question) is
        # `unchanged` at once, with no follow-up pressing the agent to edit.
        cfg = replace(cfg, ask_for_change=False)

    # After the plan is known: a resume of milestones counts too.

    try:
        ladder = load_run_ladder(
            cfg, on_warning=lambda w: print(f"Warning (models.yaml): {w}", file=sys.stderr)
        )
    except ValueError as exc:  # EscalationError, ModelCatalogError
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    acceptance_checks: list[AcceptanceCheck] | None = None
    if args.acceptance_checks is not None:
        try:
            acceptance_checks = resolve_acceptance_checks(args.acceptance_checks)
        except ValueError as exc:
            print(f"Configuration error: {exc}", file=sys.stderr)
            return 1

    # OpenHands plugins from outside the project would load with no way to
    # turn them off (plugins.py): refused before anything is created.
    try:
        prepare_workspace(cfg, options)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    # After every check that can refuse the run, so it only shows for a run
    # that starts.
    # In the session, a folder's later runs get one line, and the note
    # about uncommitted changes only once: after the first run they are
    # the agent's own.
    folder_key = os.path.abspath(cfg.workspace)
    seen_before = _session_folders is not None and folder_key in _session_folders
    if _session_folders is not None:
        _session_folders.add(folder_key)
        _session_run["checkpoints"] = (folder_key, _count_checkpoints(folder_key))
    for line in format_banner(
        cfg, ladder=ladder, project=args.project, compact=seen_before, color=use_color()
    ):
        print(line)
    if milestone_state is not None:
        count = len(milestone_state.plan)
        print(f"Milestones: {count}, each verified before the next starts")
        if plan.note:
            print(plan.note)
    elif resume_from is not None:
        print(f"Resuming: {_first_line(resume_from.task)}")
    # A third-party skill replacing an official one is said before the run
    # (skill_library.py).
    from .skill_library import collect

    for line in collect(cfg, cfg.workspace, own=False).notices:
        print(line)

    certo_made = args.project is not None and was_created_by_certo(cfg.projects_dir, args.project)
    if not cfg.no_worktree_warning and not certo_made and not seen_before:
        warning = worktree_warning(cfg.workspace)
        if warning:
            print(warning, file=sys.stderr)

    on_confirm = _confirm_pending_actions if cfg.confirm_mode == "always" else None
    on_awaiting_input = _prompt_for_continuation if cfg.interactive else None
    # Asked under --interactive and in the session, whose prompt answers;
    # the continuation question stays --interactive only (in the session
    # the next message continues the task).
    asks_choices = cfg.interactive or _in_session()
    on_model_choice = (
        _prompt_for_model_choice if (cfg.model_selection == "auto" and asks_choices) else None
    )
    save_state = cfg.save_state or resume_from is not None or milestone_state is not None
    resume_hint = "certo --resume" + (f" --project {args.project}" if args.project else "")
    if cfg.projects_dir != DEFAULT_PROJECTS_DIR:
        resume_hint = f"CERTO_PROJECTS_DIR={shlex.quote(cfg.projects_dir)} {resume_hint}"
    started_at = datetime.now(UTC)
    history = {"task": resume_from.task if resume_from is not None else (task or "")}
    report: dict[str, str] = {}
    # Certo's notices, shown as they happen and kept for the result and the
    # run's report (what `certo report` reads afterwards).
    notices: list[str] = []

    def on_notice(text: str) -> None:
        notices.append(text)
        _print_progress(text)

    recorded = {"runs": 0}

    def record_run(ended: str, outcome=None, summary=None) -> None:
        if not save_state:
            return
        entry = run_entry(cfg, ladder, history["task"], ended, started_at, outcome, summary)
        # Only the first entry was resumed: in milestones, the milestones
        # after the resumed one are new runs.
        resumed = resume_from is not None and recorded["runs"] == 0
        recorded["runs"] += 1
        entry = replace(entry, resumed=resumed, report=report_relpath(started_at))
        try:
            append_run(cfg.workspace, entry)
        except OSError as exc:
            print(f"Warning: couldn't add this run to .certo/RUNS.md ({exc}).", file=sys.stderr)

    # The progress line (run_progress.py): one for the whole run, so its
    # time and cost count every milestone.
    progress = None
    if on_progress is not None:
        # The session's status line shows it live: no line every few minutes.
        progress = RunProgress(say=_print_progress, every_seconds=0)
        on_progress(progress)
    elif cfg.progress_seconds > 0:
        progress = RunProgress(say=_print_progress, every_seconds=cfg.progress_seconds)

    def run_one(text: str, resume, instruction: str | None, checks):
        if progress is not None and milestone_state is not None:
            total = len(milestone_state.plan.milestones)
            progress.where = f"milestone {milestone_state.current} of {total}"
            progress.checks = ""
        awaiting = on_awaiting_input
        if (
            asks_choices
            and milestone_state is not None
            and (milestone_state.current or 0) < len(milestone_state.plan.milestones)
        ):
            # The pause after the milestone asks instead, once the checks
            # have run (_between_milestones): no "Your reply" before them.
            awaiting = None
        result = run_task(
            text,
            cfg=cfg,
            on_confirm=on_confirm,
            acceptance_checks=checks,
            on_awaiting_input=awaiting,
            on_model_choice=on_model_choice,
            project=args.project,
            save_state=save_state,
            resume_from=resume,
            resume_instruction=instruction,
            ladder=ladder,
            on_escalate=_confirm_escalation if asks_choices else None,
            on_notice=on_notice,
            run_progress=progress,
        )
        summary = result.outcome.run_summary
        if progress is not None and summary is not None:
            progress.cost_before += summary.total_cost
            progress.detach()
        return result

    if save_state and milestone_state is None and resume_from is None:
        clear_state(cfg.workspace)  # a new task here isn't the old milestones

    def keep_result(outcome, error: str | None = None) -> None:
        # The JSON result for --json, and the run's report (run_report.py).
        if holder is None and not save_state:
            return
        milestones = None
        if milestone_state is not None:
            milestones = milestone_state.rows()
        result = run_result(
            outcome,
            task=history["task"],
            workspace=os.path.abspath(cfg.workspace),
            project=args.project,
            milestones=milestones,
            error=error,
            notices=notices,
        )
        if holder is not None:
            holder["result"] = result
        if save_state:
            try:
                report["path"] = write_report(cfg.workspace, result, started_at)
            except OSError as exc:
                print(f"Warning: couldn't write the run report ({exc}).", file=sys.stderr)

    try:
        if milestone_state is None:
            messages = run_one(
                resume_from.task if resume_from is not None else task,
                resume_from,
                task if resume_from is not None else None,
                acceptance_checks,
            )
            outcome = messages.outcome
        else:
            outcome = run_milestones(
                milestone_state,
                cfg,
                run_one,
                say=lambda line: print(line, flush=True),
                resume_from=resume_from,
                restart=milestone_restart,
                instruction=task if args.resume else None,
                acceptance_checks=acceptance_checks,
                history=history,
                record_run=record_run,
                between=_between_milestones if asks_choices else None,
            )
    except (KeyboardInterrupt, RunCancelled) as exc:
        # Ctrl-C, or the session's Ctrl-C while the run works in its thread.
        # The runner attaches the usage up to the interrupt to the exception.
        record_run("interrupted", summary=getattr(exc, "run_summary", None))
        keep_result(None, "interrupted")
        print("\nInterrupted.", file=sys.stderr)
        if save_state:
            print(f"Continue with: {_continue_hint(resume_hint)}", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 - surfaced as a clean CLI error, not a traceback
        record_run(
            f"error: {_first_line(str(exc) or type(exc).__name__)}",
            summary=getattr(exc, "run_summary", None),
        )
        keep_result(None, str(exc) or type(exc).__name__)
        print(f"Error: {exc}", file=sys.stderr)
        if save_state:
            print(f"Continue with: {_continue_hint(resume_hint)}", file=sys.stderr)
        return 1

    # The agent's last message is already on screen (the SDK's visualizer
    # printed it) and Certo's notices were printed as they happened, so
    # nothing is printed again here.

    # Make the terminal outcome explicit rather than letting the agent's own
    # (possibly optimistic) last message stand as the only signal — see
    # runner.py's TaskOutcome / MANUAL.md "Test verification". A task whose
    # verification failed and couldn't be fixed, made no observable progress
    # on a fix attempt, kept timing out, whose own task_tracker list was
    # left incomplete, needed a confirm-mode approval nobody could answer,
    # ran out of its shared CERTO_MAX_TASK_SECONDS budget, failed a
    # required --acceptance-checks criterion, or whose run never reached a
    # coherent finish, is a nonzero exit; "inconclusive" (nothing runnable
    # to check) is not an error but is still printed so it isn't mistaken
    # for a confirmed pass — unless --require-verification opted into
    # treating "nothing was checked" as a failure too (off by default: this
    # is a real behavior change a caller must ask for, not a silent default
    # flip — see DECISIONS.md).
    if milestone_state is None:
        record_run(outcome.verification_state, outcome)
    keep_result(outcome)
    # Only in a project folder Certo created: it never edits the README of
    # a project you brought.
    if certo_made:
        try:
            note_models_in_readme(cfg.workspace, _models_that_ran(cfg, outcome))
        except OSError as exc:
            print(f"Warning: couldn't add the model note to README.md ({exc}).", file=sys.stderr)
    if outcome.model_decisions:
        final = outcome.model_decisions[-1]
        print(f"\nModel used: {final.chosen} (see MODEL_DECISIONS.md for the full history)")
    print(f"\nVerification: {_painted_verdict(outcome.verification_state)}")
    for note in outcome.completion_contract.limitations:
        print(f"  - {note}")
    if outcome.independent_tests is not None:
        from .independent_tests import failing_tests, report_line, set_lines

        print(report_line(outcome.independent_tests, strict=cfg.independent_tests_strict))
        details = set_lines(outcome.independent_tests) or failing_tests(outcome.independent_tests)
        for line in details:
            print(f"  - {line}")
    if outcome.run_summary is not None:
        print("\nRun summary:")
        for line in outcome.run_summary.format_lines():
            print(f"  {line}")
    # In milestone mode each milestone's rungs were printed under its verdict.
    if outcome.rungs and milestone_state is None:
        for line in format_rung_lines(outcome.rungs, outcome.final_rung):
            print(f"  {line}")
    if report.get("path"):
        print(f"\nReport: {_short_path(report['path'])}")
    failing = outcome.verification_state in _FAILING_STATES or (
        args.require_verification and outcome.verification_state in _unproven_states()
    )
    if failing and save_state:
        status = _short_path(status_path(cfg.workspace))
        print(f"\nWhere it stopped: {status}. Continue with: {_continue_hint(resume_hint)}")
    elif milestone_state is not None and milestone_state.next_number() is not None:
        # Stopped between milestones, as the user asked: the rest is kept.
        print(f"\nThe next milestones are kept. Continue with: {_continue_hint(resume_hint)}")
    plan = _plan_hint(cfg.workspace, outcome, args) if milestone_state is None else None
    if plan:
        print(f"\n{plan}")
    if save_state and cfg.checkpoints:
        hint = _checkpoints_hint(cfg.workspace)
        if hint:
            print(hint)
    return 1 if failing else 0


def _painted_verdict(state: str) -> str:
    """The verdict, colored on a terminal: green passed, red failed, yellow
    nothing proven. Plain in a pipe, a file or with NO_COLOR."""
    style = verdict_style(state, _FAILING_STATES, _unproven_states())
    if not style or not use_color():
        return state
    mark = "✓ " if state == "verified" else ""
    return paint(f"{mark}{state}", "bold", style)


def _plan_hint(workspace: str, outcome, args: argparse.Namespace) -> str | None:
    """One line when the run left a plan in milestones (a Markdown file it
    created or changed): run as one task, a plan the user then approves
    goes on as one task on one budget (milestones.plan_hint)."""
    from .milestones import plan_hint

    changes = outcome.files_changed
    if changes is None:
        return None
    try:
        found = plan_hint(workspace, [*changes.created, *changes.modified])
    except Exception:  # noqa: BLE001 - a hint, never the run's outcome
        return None
    if found is None:
        return None
    rel, needs_flag = found
    path = shlex.quote(_short_path(os.path.join(workspace, rel)))
    if _in_session():
        command = f"/milestones {path}"
    else:
        project = f"--project {shlex.quote(args.project)} " if args.project else ""
        command = f"certo {project}{'--milestones ' if needs_flag else ''}{path}"
    return (
        f"The agent wrote a plan in milestones in {rel}. To run it milestone by "
        f"milestone, each checked and with its own time budget: {command}"
    )


def _short_path(path: str) -> str:
    """`path` relative to the current folder, or absolute when that is
    shorter (a project far away would be a long `../..` chain)."""
    path = os.path.abspath(path)
    try:
        return min(path, os.path.relpath(path), key=len)
    except ValueError:
        return path  # Windows: no relative path between different drives


def _checkpoints_hint(workspace: str) -> str | None:
    """One line naming the project's checkpoints (checkpoints.py)."""
    from .checkpoints import git_available, list_checkpoints

    try:
        count = len(list_checkpoints(workspace)) if git_available() else 0
    except Exception:  # noqa: BLE001 - a hint, never the run's outcome
        return None
    if not count:
        return None
    if _in_session():
        return f"Checkpoints: {count} (/checkpoints lists them; /rollback N goes back to one)"
    where = _short_path(workspace)
    path = "" if where == "." else f" {shlex.quote(where)}"
    return (
        f"Checkpoints: {count} (list them: certo checkpoints{path}; "
        f"go back to one: certo rollback N{path})"
    )


def _models_that_ran(cfg, outcome) -> list[str]:
    if outcome.rungs:
        return [r.model for r in outcome.rungs if r.wrote_code]
    summary = outcome.run_summary
    if summary and summary.models:
        return [m.model for m in summary.models]
    return [cfg.model] if cfg.model else []


def _first_line(text: str, limit: int = 100) -> str:
    line = text.strip().splitlines()[0] if text.strip() else ""
    return line if len(line) <= limit else line[: limit - 1] + "…"


if __name__ == "__main__":
    raise SystemExit(main())
