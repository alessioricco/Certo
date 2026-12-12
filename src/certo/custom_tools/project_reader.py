"""Read-only tools for `certo explain`: search, list and read the project's
files, and nothing else.

`project_grep` and `project_glob` are the SDK's grep and glob tools with
every path kept inside the project: the SDK resolves a relative `path`
against Certo's own working folder and accepts any absolute one. Here a
relative path is the project's, and a path outside it is refused.
`read_file` reads a text file of the project, a window of numbered lines
at a time. With no terminal and no editor among them, a conversation
given only these tools can't change a file (DECISIONS.md, "certo explain").

A settings file (`.env`, `.env.local`, ...) is never read: it holds keys,
and the file's text would go to the model. `.env.example` is read.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from openhands.sdk import Action, ImageContent, Observation, TextContent, ToolDefinition
from openhands.sdk.tool import Tool, ToolAnnotations, ToolExecutor, register_tool
from openhands.tools.glob.definition import GlobAction, GlobObservation, GlobTool
from openhands.tools.glob.impl import GlobExecutor
from openhands.tools.grep.definition import GrepAction, GrepObservation, GrepTool
from openhands.tools.grep.impl import GrepExecutor
from pydantic import Field

if TYPE_CHECKING:
    from openhands.sdk.conversation.state import ConversationState

DEFAULT_LINES = 300
MAX_LINES = 1000
MAX_CHARS = 60_000  # one reply, about 15K tokens
_READ_ONLY = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)


def inside(root: str | Path, path: str | Path) -> Path | None:
    """`path` (relative to `root`, or absolute) resolved, symlinks followed,
    when it is `root` or under it; None otherwise."""
    base = Path(root).resolve()
    target = Path(path).expanduser()
    if not target.is_absolute():
        target = base / target
    target = target.resolve()
    if target == base or base in target.parents:
        return target
    return None


def is_settings_file(path: Path) -> bool:
    """`.env` and `.env.*`, which hold keys; `.env.example` is only a template."""
    name = path.name
    return (name == ".env" or name.startswith(".env.")) and name != ".env.example"


def _outside(path: str, root: str) -> str:
    return f"{path} is outside the project ({root}): only the project's own files can be read."


class ProjectGrepExecutor(GrepExecutor):
    def __call__(self, action: GrepAction, conversation=None) -> GrepObservation:  # noqa: ANN001
        root = str(self.working_dir)
        if action.path:
            target = inside(root, action.path)
            if target is None:
                return GrepObservation.from_text(
                    text=_outside(action.path, root),
                    matches=[],
                    pattern=action.pattern,
                    search_path=action.path,
                    include_pattern=action.include,
                    is_error=True,
                )
            action = action.model_copy(update={"path": str(target)})
        return super().__call__(action, conversation)


class ProjectGlobExecutor(GlobExecutor):
    def __call__(self, action: GlobAction, conversation=None) -> GlobObservation:  # noqa: ANN001
        root = str(self.working_dir)
        refused = ""
        if ".." in Path(action.pattern).parts or os.path.isabs(action.pattern):
            refused = (
                f"The pattern {action.pattern} reaches outside the project: use one relative to it."
            )
        elif action.path:
            target = inside(root, action.path)
            if target is None:
                refused = _outside(action.path, root)
            else:
                action = action.model_copy(update={"path": str(target)})
        if refused:
            return GlobObservation.from_text(
                text=refused,
                files=[],
                pattern=action.pattern,
                search_path=action.path or root,
                is_error=True,
            )
        return super().__call__(action, conversation)


def _same_but(cls, base: ToolDefinition, executor: ToolExecutor):  # noqa: ANN202
    """`base` (the SDK's own tool) as `cls`, with `executor` in place of its own."""
    return cls(
        description=base.description,
        action_type=base.action_type,
        observation_type=base.observation_type,
        annotations=base.annotations,
        executor=executor,
    )


class ProjectGrepTool(GrepTool):
    """The SDK's grep, kept inside the project."""

    @classmethod
    def create(cls, conv_state: ConversationState) -> Sequence[ProjectGrepTool]:
        [base] = GrepTool.create(conv_state)
        executor = ProjectGrepExecutor(working_dir=conv_state.workspace.working_dir)
        return [_same_but(cls, base, executor)]


class ProjectGlobTool(GlobTool):
    """The SDK's glob, kept inside the project."""

    @classmethod
    def create(cls, conv_state: ConversationState) -> Sequence[ProjectGlobTool]:
        [base] = GlobTool.create(conv_state)
        executor = ProjectGlobExecutor(working_dir=conv_state.workspace.working_dir)
        return [_same_but(cls, base, executor)]


class ReadFileAction(Action):
    path: str = Field(description="The file to read, relative to the project root.")
    offset: int = Field(default=1, description="The first line to read, counted from 1.")
    limit: int = Field(
        default=DEFAULT_LINES, description=f"How many lines to read, at most {MAX_LINES}."
    )


class ReadFileObservation(Observation):
    path: str = ""
    body: str = ""

    @property
    def to_llm_content(self) -> Sequence[TextContent | ImageContent]:
        return [TextContent(text=self.body or "(empty)")]


class ReadFileExecutor(ToolExecutor[ReadFileAction, ReadFileObservation]):
    def __init__(self, root: str) -> None:
        self.root = str(Path(root).resolve())

    def __call__(self, action: ReadFileAction, conversation=None) -> ReadFileObservation:  # noqa: ANN001
        def error(text: str) -> ReadFileObservation:
            return ReadFileObservation(path=action.path, body=text, is_error=True)

        target = inside(self.root, action.path)
        if target is None:
            return error(_outside(action.path, self.root))
        if target.is_dir():
            return error(f"{action.path} is a folder: list it with project_glob.")
        if not target.is_file():
            return error(f"{action.path} doesn't exist.")
        if is_settings_file(target):
            return error(f"{action.path} is a settings file with keys: it is never read.")
        data = target.read_bytes()
        if b"\0" in data[:8192]:
            return error(f"{action.path} isn't a text file.")
        lines = data.decode("utf-8", errors="replace").splitlines()
        first = max(action.offset, 1)
        count = min(max(action.limit, 1), MAX_LINES)
        shown = lines[first - 1 : first - 1 + count]
        width = len(str(first + len(shown)))
        body = "\n".join(f"{n:>{width}}  {line}" for n, line in enumerate(shown, first))
        if len(body) > MAX_CHARS:
            body = body[:MAX_CHARS] + "\n[cut: the lines are too long; read fewer]"
        last = first + len(shown) - 1
        if not shown:
            note = f"{action.path} has {len(lines)} line(s): nothing from line {first}."
        elif last < len(lines):
            note = f"Lines {first}-{last} of {len(lines)}; read on from line {last + 1}."
        else:
            note = f"Lines {first}-{last} of {len(lines)} (the end)."
        rel = target.relative_to(self.root).as_posix() if target != Path(self.root) else "."
        return ReadFileObservation(path=rel, body=f"{rel}\n{body}\n{note}".rstrip())


_READ_FILE_DESCRIPTION = (
    "Read a text file of the project, as numbered lines: "
    f"{DEFAULT_LINES} lines from `offset` unless `limit` says otherwise "
    f"(at most {MAX_LINES}). Only the project's own files; settings files "
    "with keys (.env) are never read."
)


class ReadFileTool(ToolDefinition[ReadFileAction, ReadFileObservation]):
    @classmethod
    def create(cls, conv_state: ConversationState) -> Sequence[ReadFileTool]:
        root = conv_state.workspace.working_dir
        return [
            cls(
                description=f"{_READ_FILE_DESCRIPTION}\n\nThe project root is: {root}",
                action_type=ReadFileAction,
                observation_type=ReadFileObservation,
                annotations=_READ_ONLY.model_copy(update={"title": "read_file"}),
                executor=ReadFileExecutor(root),
            )
        ]


register_tool(ProjectGrepTool.name, ProjectGrepTool)
register_tool(ProjectGlobTool.name, ProjectGlobTool)
register_tool(ReadFileTool.name, ReadFileTool)


def read_only_tools() -> list[Tool]:
    """The tools of a conversation that may only look at the project."""
    return [Tool(name=t.name) for t in (ProjectGlobTool, ProjectGrepTool, ReadFileTool)]
