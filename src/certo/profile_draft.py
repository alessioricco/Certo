"""`certo models draft-profiles`: a model drafts task profiles from the
user's description of how they want models chosen, for review.

One call, outside any run: the user's words ("cheap first, Opus only for
architecture"), their enabled models with ratings and prices, and Certo's
profiles go in; a `task_profiles.yaml` layer comes out, holding only what
differs from Certo's own profiles. Certo checks it (known profiles and
axes, enabled models, ratings in range) before anything is written, and a
draft with errors is sent back once with the errors. Runs stay
deterministic: the drafted file is read like one written by hand.

No SDK import: the model call (`llm.complete_once`) is passed in, so this
module is testable with a fake.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import yaml

from .config import Config
from .model_catalog import ModelCatalogEntry, TaskProfile

# What a profile may ask of a model. `cost` is not a need: Certo already
# starts on the least costly model that fits.
NEED_AXES = ("code", "reasoning", "precision", "writing", "speed")
PROFILE_KEYS = ("model", "needs", "triggers")
MAX_DESCRIPTION_CHARS = 4000

PROMPT = """You are configuring Certo, a coding-agent harness. Certo sorts each task into a \
task profile by trigger words in the task's first line, and each profile says which model \
to start on.

Rewrite the user's policy, given in plain words below, as task profiles.

Rules:
- Answer with YAML only: one top-level key `task_profiles`, a mapping of profile name to \
its settings. No prose before or after.
- Include only the profiles the policy changes. A profile you leave out keeps Certo's own \
settings.
- A profile's settings are: `model` (one model name from the list below, the model to \
start on for that kind of task), and `needs` (minimum ratings from 1 to 5 on these axes: \
{axes}; Certo then starts on the least costly model that meets them).
- Use `model` when the policy names a model for a kind of task. Use `needs` when it \
describes what the task requires or asks for the cheapest model that is good enough.
- Use only model names from the list. Never invent a name.
- Use the existing profile names where they fit. A new profile also needs `triggers`: a \
list of lowercase words or short phrases that appear in the first line of its tasks.
- If the policy says nothing that changes a profile, answer: task_profiles: {{}}

The user's models (ratings from 1 to 5; a higher `cost` rating means cheaper):
{models}

Certo's profiles (name: what its tasks are, then its current settings):
{profiles}

The user's policy:
<policy>
{description}
</policy>
"""

RETRY = """

Your previous answer was:

{previous}

Certo could not use it:
{errors}

Answer again with the corrected YAML only."""

# (config, prompt) -> (reply text, cost in US dollars)
Complete = Callable[[Config, str], tuple[str, float]]


class DraftError(ValueError):
    """The draft can't be used. The message is user-facing."""


@dataclass(frozen=True)
class Draft:
    """A checked draft: `profiles` is the `task_profiles` mapping to write
    (empty when the policy changes nothing)."""

    profiles: dict[str, dict[str, Any]]
    cost: float
    calls: int


def _model_line(entry: ModelCatalogEntry) -> str:
    ratings = ", ".join(f"{axis} {value:g}" for axis, value in sorted(entry.ratings.items()))
    where = "local" if entry.base_url else "cloud"
    return f"- {entry.name} ({where}): {ratings or 'no ratings'}"


def _profile_line(profile: TaskProfile) -> str:
    settings = []
    if profile.model:
        settings.append(f"model {profile.model}")
    if profile.needs:
        settings.append(
            "needs " + ", ".join(f"{a} {v:g}" for a, v in sorted(profile.needs.items()))
        )
    triggers = ", ".join(profile.triggers[:8]) or "any task no other profile matches"
    return f"- {profile.name}: tasks with {triggers}; {'; '.join(settings) or 'no settings'}"


def draft_prompt(
    description: str, models: Sequence[ModelCatalogEntry], profiles: Sequence[TaskProfile]
) -> str:
    return PROMPT.format(
        axes=", ".join(NEED_AXES),
        models="\n".join(_model_line(m) for m in models),
        profiles="\n".join(_profile_line(p) for p in profiles),
        description=description.strip(),
    )


def parse_reply(reply: str) -> dict[str, Any]:
    """The `task_profiles` mapping of a reply, without an enclosing code
    fence. Raises DraftError when the reply isn't that."""
    text = reply.strip()
    fenced = re.search(r"(```+|~~~+)[^\n]*\n(.*?)\n?\1", text, re.DOTALL)
    if fenced:
        text = fenced.group(2)
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise DraftError(f"the answer isn't valid YAML ({str(exc).splitlines()[0]})") from exc
    if not isinstance(data, dict) or "task_profiles" not in data:
        raise DraftError("the answer has no top-level 'task_profiles' key")
    profiles = data["task_profiles"]
    if profiles is None:
        return {}
    if not isinstance(profiles, dict):
        raise DraftError("'task_profiles' must be a mapping of profile name to settings")
    return profiles


def check_profiles(
    raw: dict[str, Any], enabled: Sequence[str], known: Sequence[str]
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """The profiles Certo can use, cleaned, and every problem found."""
    errors: list[str] = []
    cleaned: dict[str, dict[str, Any]] = {}
    for name, data in raw.items():
        where = f"profile {name!r}"
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*", name):
            errors.append(f"{where}: a profile name is lowercase letters, digits, '-' and '_'")
            continue
        if not isinstance(data, dict) or not data:
            errors.append(f"{where}: must be a mapping with 'model' or 'needs'")
            continue
        unknown = sorted(set(data) - set(PROFILE_KEYS))
        if unknown:
            errors.append(
                f"{where}: unknown key(s) {', '.join(map(str, unknown))}; "
                f"a profile takes {', '.join(PROFILE_KEYS)}"
            )
        entry: dict[str, Any] = {}
        triggers = data.get("triggers")
        if triggers is not None:
            if (
                not isinstance(triggers, list)
                or not triggers
                or not all(isinstance(t, str) and t.strip() for t in triggers)
            ):
                errors.append(f"{where}: 'triggers' must be a list of words or phrases")
            else:
                entry["triggers"] = [t.strip().lower() for t in triggers]
        elif name not in known:
            errors.append(
                f"{where}: a new profile needs 'triggers' (Certo's profiles are: "
                f"{', '.join(known)})"
            )
        model = data.get("model")
        if model is not None:
            if model not in enabled:
                errors.append(
                    f"{where}: model {model!r} isn't one of the user's models "
                    f"({', '.join(enabled)})"
                )
            else:
                entry["model"] = model
        needs = data.get("needs")
        if needs is not None:
            if not isinstance(needs, dict) or not needs:
                errors.append(f"{where}: 'needs' must be a mapping of axis to minimum rating")
            else:
                good: dict[str, float] = {}
                for axis, value in needs.items():
                    if axis not in NEED_AXES:
                        errors.append(
                            f"{where}: unknown axis {axis!r} in 'needs'; the axes are "
                            f"{', '.join(NEED_AXES)}"
                        )
                    elif (
                        isinstance(value, bool)
                        or not isinstance(value, int | float)
                        or not 1 <= value <= 5
                    ):
                        errors.append(f"{where}: 'needs' {axis} must be a number from 1 to 5")
                    else:
                        good[axis] = value
                if good:
                    entry["needs"] = good
        if (
            "model" not in entry
            and "needs" not in entry
            and "model" not in data
            and ("needs" not in data)
        ):
            errors.append(f"{where}: must have 'model' or 'needs'")
        if entry:
            cleaned[name] = entry
    return cleaned, errors


def draft_profiles(
    description: str,
    cfg: Config,
    models: Sequence[ModelCatalogEntry],
    profiles: Sequence[TaskProfile],
    complete: Complete,
) -> Draft:
    """Ask `cfg`'s model for the profiles, check them, and ask once more
    with the errors when the first answer can't be used. Raises DraftError
    when the second can't either."""
    description = description.strip()
    if not description:
        raise DraftError("describe how you want models chosen, in plain words")
    if len(description) > MAX_DESCRIPTION_CHARS:
        raise DraftError(
            f"the description is too long ({len(description):,} characters; the limit is "
            f"{MAX_DESCRIPTION_CHARS:,})"
        )
    enabled = [m.name for m in models]
    known = [p.name for p in profiles]
    prompt = draft_prompt(description, models, profiles)
    cost = 0.0
    errors: list[str] = []
    for call in (1, 2):
        reply, spent = complete(cfg, prompt)
        cost += spent
        try:
            cleaned, errors = check_profiles(parse_reply(reply), enabled, known)
        except DraftError as exc:
            errors = [str(exc)]
        if not errors:
            return Draft(profiles=cleaned, cost=cost, calls=call)
        prompt = draft_prompt(description, models, profiles) + RETRY.format(
            previous=reply.strip()[:4000], errors="\n".join(f"- {e}" for e in errors)
        )
    raise DraftError("the model's draft can't be used, after one correction: " + "; ".join(errors))


def render(draft: Draft, description: str, model: str) -> str:
    """The file to write: a `task_profiles.yaml` layer with a header that
    says where it came from."""
    quoted = "\n".join(f"#   {line}" for line in description.strip().splitlines())
    header = (
        "# task_profiles.yaml: drafted by a model for you to review and edit.\n"
        f"# Drafted by {model} from this description:\n{quoted}\n"
        "#\n"
        "# It holds only what differs from Certo's own profiles, and is read on top\n"
        "# of them, by name. `model:` is the model a profile starts on; `needs:` are\n"
        "# minimum ratings, and Certo starts on the least costly model that meets them.\n"
        '# Check it with: certo check --task "<a task>"\n'
        "# See docs/guides/pick-models-automatically.md.\n\n"
    )
    body = yaml.safe_dump(
        {"task_profiles": draft.profiles}, sort_keys=False, default_flow_style=False
    )
    return header + body
