"""`certo explain "<question>"`: an answer about the project, from its files.

A short conversation that may only look: the agent gets the project's
read-only tools (custom_tools/project_reader.py: list, search and read
files inside the project) and the finish tool, with no terminal and no
editor, so nothing in the project can change. No checks run, no
checkpoint is taken, nothing is saved, and there is no verdict: the reply
is the model's reading of the files, not something Certo verified. The
session's `/explain` runs it (DECISIONS.md, "certo explain").

The system prompt is Certo's own, short one instead of the SDK's coding
prompt, and no skill is loaded: a question needs neither.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field

MAX_STEPS = 30

SYSTEM_PROMPT = """You answer questions about a software project by reading \
its files. Your tools can list, search and read the project's files and \
nothing else: you have no terminal and you can't change anything.

- Read what the question needs, no more: start from the file names, search \
for the names the question uses, then read the parts that matter.
- Answer in plain text, short and specific. Name the files (with line \
numbers where they help) that your answer rests on.
- Say what the files show. If they don't answer the question, say so and \
say where you looked; never guess or invent.
- Don't propose to change anything unless the question asks how to.
- When you have the answer, reply with it (or give it to the finish tool)."""

QUESTION_PROMPT = "The project is in {root}.\n\nQuestion: {question}"


@dataclass
class Explained:
    question: str
    text: str
    files: list[str] = field(default_factory=list)  # read, in order, once each
    steps: int = 0
    seconds: float = 0.0
    cost: float = 0.0
    finished: bool = True  # False: it stopped (steps, Ctrl-C) before an answer


# (system prompt, first message, project, cfg, on_event) -> cost in US dollars
Converse = Callable[[str, str, str, object, Callable[[object], None]], float]


def _converse(system: str, message: str, root: str, cfg, on_event) -> float:  # noqa: ANN001
    """The real conversation: read-only tools and finish, kept in memory."""
    import logging

    # The SDK's notes ("No persistence_dir provided", "ripgrep not
    # available") are about how it runs, not the answer: errors only.
    sdk_log = logging.getLogger("openhands")
    level = sdk_log.level
    if not (cfg.verbose or os.environ.get("LOG_LEVEL")):
        sdk_log.setLevel(logging.ERROR)
    try:
        return _converse_quietly(system, message, root, cfg, on_event)
    finally:
        sdk_log.setLevel(level)


def _converse_quietly(system: str, message: str, root: str, cfg, on_event) -> float:  # noqa: ANN001
    from openhands.sdk import Agent, Conversation

    from .cancel import raise_if_cancelled, stop_when_cancelled
    from .custom_tools.project_reader import read_only_tools
    from .llm import build_llm

    agent = Agent(
        llm=build_llm(cfg, usage_id="explain"),
        tools=read_only_tools(),
        include_default_tools=["FinishTool"],
        system_prompt=system,
    )
    conversation = Conversation(
        agent=agent,
        workspace=root,
        persistence_dir=None,
        visualizer=None,
        callbacks=[on_event],
        max_iteration_per_run=MAX_STEPS,
    )
    try:
        conversation.send_message(message)
        with stop_when_cancelled(conversation):
            conversation.run()
        raise_if_cancelled()  # Ctrl-C in the session paused it: "Stopped."
    finally:
        stats = conversation.conversation_stats.usage_to_metrics
        cost = sum(m.get().get("accumulated_cost") or 0.0 for m in stats.values())
    return float(cost)


def _text_of(event: object) -> str:
    message = getattr(event, "llm_message", None)
    parts = getattr(message, "content", None) or []
    return "".join(getattr(p, "text", "") or "" for p in parts).strip()


def explain(question: str, root: str, cfg, *, converse: Converse | None = None) -> Explained:  # noqa: ANN001
    """Answer `question` from the files under `root`, changing nothing."""
    answer = Explained(question=question, text="", finished=False)
    said: list[str] = []

    def on_event(event: object) -> None:
        action = getattr(event, "action", None)
        if getattr(event, "tool_name", None) is not None:
            answer.steps += 1
        if action is None:
            if getattr(event, "source", "") == "agent" and _text_of(event):
                said.append(_text_of(event))
            return
        if type(action).__name__ == "FinishAction":
            said.append(str(getattr(action, "message", "") or "").strip())
        elif type(action).__name__ == "ReadFileAction":
            path = str(getattr(action, "path", "")).strip()
            if path and path not in answer.files:
                answer.files.append(path)

    started = time.monotonic()
    try:
        answer.cost = (converse or _converse)(
            SYSTEM_PROMPT,
            QUESTION_PROMPT.format(root=root, question=question),
            root,
            cfg,
            on_event,
        )
    finally:
        answer.seconds = time.monotonic() - started
        replies = [s for s in said if s]
        if replies:
            answer.text, answer.finished = replies[-1], True
    return answer


def footer(answer: Explained, model: str) -> str:
    """The line under the answer: what it rests on and what it cost."""
    read = len(answer.files)
    files = f"after reading {read} file{'s' if read != 1 else ''}"
    cost = f", ${answer.cost:.4f}" if answer.cost else ""
    return (
        f"(Answered by {model} {files}, in {answer.seconds:.0f}s{cost}. "
        "Nothing was changed or checked.)"
    )


def build_explain_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="certo explain",
        description=(
            "Answer a question about the project from its files. The agent "
            "can only list, search and read the project's files: nothing is "
            "changed, nothing is checked, and there is no verdict."
        ),
    )
    parser.add_argument("question", nargs="+", help="the question, e.g. where is the port set")
    parser.add_argument(
        "--path",
        metavar="DIR",
        help="the project folder (default: the current folder)",
    )
    parser.add_argument(
        "--model",
        metavar="MODEL",
        help="the model: a name from models.yaml or a LiteLLM id (default: the configured one)",
    )
    return parser


def explain_main(argv: list[str], *, converse: Converse | None = None) -> int:
    args = build_explain_parser().parse_args(argv)
    question = " ".join(args.question).strip()
    root = os.path.abspath(os.path.expanduser(args.path or os.getcwd()))
    if not os.path.isdir(root):
        print(f"Error: {root} is not a folder.", file=sys.stderr)
        return 1
    from .config import ConfigError, load_config
    from .named_models import config_for_model_flag

    try:
        cfg = load_config()
        if args.model:
            cfg, _ = config_for_model_flag(cfg, args.model, project_dir=root)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1
    from .cancel import RunCancelled

    try:
        answer = explain(question, root, cfg, converse=converse)
    except RunCancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - a model failure is reported, not a traceback
        print(f"Error: {cfg.model} couldn't answer: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    if answer.text:
        print(answer.text)
    else:
        print(f"No answer: the model stopped after {answer.steps} step(s) without replying.")
    print()
    print(footer(answer, cfg.model))
    return 0 if answer.text else 1
