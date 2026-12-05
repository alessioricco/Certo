# Certo v0.2.6

Not released yet.

## New: a benchmark strategy with several attempts

`strategy: best_of` in a benchmark file gives one model up to five
attempts at each task, each from the task's starting files; the first
attempt Certo says is `verified` is kept. Next to a `single` arm of the
same model it shows what more attempts solve and what they cost. Not
measured yet. See
[`strategy: best_of`](../reference/bench-yaml.md#strategy-best_of).

## New: ESLint and TypeScript checks without a script

For a Node project, Certo ran lint and type checks only when
`package.json` had a script for them. Now a project that configures
ESLint (`eslint.config.js`, `.eslintrc.*`) or TypeScript
(`tsconfig.json`) and has the tool installed gets `eslint .` or
`tsc --noEmit` as an extra check, as a Python project that configures
ruff does. The project's own script still wins, and Certo never
installs the tool: configured but not installed is `unavailable`, not
`failed`. See
[Node in detail](../reference/verification-by-language.md#node-in-detail).

## Docs: installing, upgrading and removing Certo

A new guide gathers what was spread over several pages: install with uv
or pip (Windows too), the optional parts and what each is for,
upgrading, and removing Certo and its settings:
[Install, upgrade and remove Certo](../guides/install-and-upgrade.md).

## Changed: benchmark cost estimates from earlier results

The plan `certo bench` prints prices a model with no measured runs on
this computer from the earlier results next to the new ones (each
folder's `cost.json`), before falling back to the fixed guess of 500k
input tokens a run. See
[the cost estimate](../guides/benchmark.md#run-it).

## New: a model drafts your task profiles

`certo models draft-profiles "cheap first, Sonnet only for debugging"`
turns a description in plain words into task profiles for
`--auto-model`. One model call, never during a run; Certo checks the
draft (only models you enabled, only known ratings) and writes it to
`task_profiles.draft.yaml`, which no run reads until you rename it. See
[Let a model draft the profiles](../guides/pick-models-automatically.md#let-a-model-draft-the-profiles).

## New: undo a fix attempt that made things worse (opt-in)

With `CERTO_UNDO_WORSE_FIX=yes`, when a fix attempt leaves more checks
failing than before it, Certo puts the files back as they were before
the attempt, runs the checks again and tells the agent to try another
way. The undone files stay in a checkpoint. Off by default, and not
measured on the benchmark yet. See
[Undo a fix attempt that made things worse](../guides/checkpoints.md#undo-a-fix-attempt-that-made-things-worse).

## Fixed: Docker execution from an installed Certo

`--execution docker` builds its image on first use, and until now that
build only worked from a checkout of the repository. The Dockerfile now
ships in the package, so the build also works after `pip install` or
`uv tool install`. Tried against a real container for the first time
([the record](../benchmark/docker-run-0.2.6.md)), which found two more
things, both fixed: the agent server left `conversations/` and
`bash_events/` folders in the project, and its log filled the output
(it now shows only with `--verbose`). Remove an older image so it is
built again: `docker rmi certo/agent-server:local`. The guide now also
covers installing Docker and what a first run looks like:
[Run in Docker](../guides/run-in-docker.md).

## New: a settings file for the MCP server

`certo mcp --settings FILE` gives one MCP server its own settings file,
read in place of the user settings file: its own model, time budget and
limits, while your other Certo commands keep theirs. The file has the
same format as `~/.config/certo/.env`, and a key can stay out of it
with a `${NAME}` reference. Your model files are still found in the
user settings folder. See
[One server with its own settings](../guides/use-certo-over-mcp.md#one-server-with-its-own-settings).
