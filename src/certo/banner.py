"""The banner `certo "<task>"` prints before a run: the version and the
settings that decide how the run goes, so a wrong model or folder is
seen before the agent starts, not after."""

from __future__ import annotations

import os
from urllib.parse import urlparse

from . import __version__
from .config import Config
from .escalation import ResolvedLadder
from .model_pricing import step_limit
from .style import paint

_RULE_WIDTH = 60


def _steps(cfg: Config) -> str:
    """The step limit: the model's own with one model; both when Certo
    picks the models and the two limits differ."""
    if cfg.model_selection == "manual" or cfg.max_iterations == cfg.max_iterations_local:
        return f"{step_limit(cfg)} steps"
    return f"{cfg.max_iterations} steps ({cfg.max_iterations_local} on a local model)"


def _server(base_url: str | None) -> str:
    # Host and port only: a URL can carry a user and password.
    if not base_url:
        return ""
    parsed = urlparse(base_url)
    host = parsed.hostname or ""
    if parsed.port:
        host = f"{host}:{parsed.port}"
    return f" at {host}" if host else ""


def _model_line(cfg: Config, ladder: ResolvedLadder | None) -> str:
    if ladder is not None:
        names = " → ".join(rung.name for rung in ladder.rungs)
        return f"escalate: {names}"
    if cfg.model_selection == "auto":
        return "auto: picked from the model files for this task"
    return f"{cfg.model}{_server(cfg.base_url)}"


def _duration(seconds: int) -> str:
    minutes, rest = divmod(seconds, 60)
    if minutes and rest:
        return f"{minutes}m {rest}s"
    return f"{minutes} min" if minutes else f"{rest}s"


def format_banner(
    cfg: Config,
    *,
    ladder: ResolvedLadder | None = None,
    project: str | None = None,
    compact: bool = False,
    color: bool = False,
) -> list[str]:
    """The run's settings, printed before it starts. `compact`: one line,
    for a later run in a folder the interactive session already showed
    the whole banner for."""
    title = f"── Certo {__version__} "
    folder = os.path.abspath(cfg.workspace)
    if project:
        folder += f" (project {project})"
    runs_in = "this computer" if cfg.execution == "local" else f"Docker ({cfg.docker_image})"
    if cfg.verify_tests == "never":
        checks = "off (CERTO_VERIFY_TESTS=never)"
    else:
        checks = f"on, up to {cfg.max_verify_retries} fix attempts"
    limits = [_duration(cfg.max_task_seconds), _steps(cfg)]
    if cfg.max_task_cost is not None:
        cost = cfg.max_task_cost
        # Cents, unless that would hide part of the limit ($0.004).
        limits.append(f"${cost:.2f}" if round(cost, 2) == cost else f"${cost:g}")
    if compact:
        facts = [_model_line(cfg, ladder), project or os.path.basename(folder) or folder]
        if cfg.execution != "local":
            facts.append(runs_in)
        if cfg.verify_tests == "never":
            facts.append("checks off")
        if cfg.confirm_mode == "always":
            facts.append("you approve every action")
        line = "── " + " · ".join([*facts, *limits]) + " ──"
        return [paint(line, "dim", on=color)]

    def row(label: str, value: str, *styles: str) -> str:
        return f"  {paint(f'{label:<8}', 'dim', on=color)} {paint(value, *styles, on=color)}"

    rule = "─" * max(0, _RULE_WIDTH - len(title))
    lines = [
        paint("── ", "blue", on=color)
        + paint(
            f"✓ Certo {__version__}" if color else f"Certo {__version__}", "bold", "green", on=color
        )
        + paint(" " + (rule[2:] if color else rule), "blue", on=color),
        row("Model", _model_line(cfg, ladder), "bold"),
        row("Folder", folder),
        row("Runs on", runs_in),
        row("Checks", checks),
        row("Limits", " · ".join(limits)),
    ]
    modes = []
    if cfg.interactive:
        modes.append("interactive: the agent may ask you questions")
    if cfg.confirm_mode == "always":
        modes.append("confirm: you approve every action")
    if modes:
        lines.append(row("Mode", "; ".join(modes), "yellow"))
    lines.append(paint("─" * _RULE_WIDTH, "blue", on=color))
    return lines
