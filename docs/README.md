# Certo documentation

Certo is a coding-agent harness that doesn't depend on one model or one
provider. It runs coding tasks on any model, local or cloud, can pick the
best model for each task, and hands a task to the next model when one
can't finish or its provider goes down. You give it a task. An agent
plans, edits files and runs commands until it says it is done. Then Certo
runs your project's real tests and build itself, with no AI involved, and
tells you if the work is really verified. That verdict is also how Certo
knows when to switch: it decides when a model's work is good enough, and
when to hand over.

This page explains what Certo is and where to read next.

## Why Certo exists

Models differ, and they change. One is cheap and good enough for most
tasks, another is needed for the hard ones, a third runs on your own
machine and keeps your code there. Providers go down, rate-limit you, or
reject a key. An agent built around one model or one provider inherits all
of that. Certo treats the model as one setting, and can move a task to
another model when the first one fails. For example, in Certo's own
[escalation benchmark](benchmark/escalation-0.1.17.md), a local
`qwen3.8:27b` with `claude-haiku-5-5` as the next model passed all 9
tasks, and 7 of them never left the machine.

Switching only works if something reliable says when a model failed, and
that can't be the agent itself. Coding agents are confident,
and often wrong about being finished. While
building Certo, an agent wrote a Tower of Hanoi game. Every unit test
passed. The game crashed the moment a player chose "solve". The agent said
the work was done, and so did the test runner.

Certo is built to catch that. When the agent stops, Certo:

1. runs the project's own checks (tests, build, lint, type checks) itself;
2. sends real failures back to the agent for another attempt;
3. stops early when a fix attempt changes nothing;
4. prints one verdict, such as `verified` or `retry_exhausted`, and exits
   with a code that scripts and CI can use.

The stories behind each of these checks are in
[Why agents lie](concepts/why-agents-lie.md).

## What Certo can do

- Work with almost any model: OpenAI, Anthropic, Google Gemini, DeepSeek, Kimi, Ollama on
  your own machine, or any model that [LiteLLM](https://docs.litellm.ai/docs/providers)
  supports. Switching is one setting.
- Pick a model for each task from the ones you use, by what the task
  needs, and fall back to the next one when a provider fails:
  `--auto-model`.
- Move a task to the next model of a ladder when Certo's verification
  shows the model couldn't finish, or when its provider fails:
  `--escalate`.
- Verify Python, Node/JavaScript/TypeScript, Go, Rust and Java projects.
- Check a project with no agent and no model at all: `certo verify`.
- Enforce limits: an iteration cap, a time budget, and an optional "approve
  every action" mode.
- Run the agent in a Docker container, or as an HTTP server.
- Keep a record of each run: the full transcript, tokens and cost.
- Resume a task that was interrupted or failed, with the agent's earlier
  conversation: `certo --resume`.
- Go back to an earlier point of a run, before the agent or after any fix
  attempt: `certo rollback`.
- Benchmark models on bundled tasks graded by hidden tests: `certo bench`.
- Work in one terminal window, a message at a time: `certo` alone opens
  the interactive session.
- Answer questions about Certo from these docs, with links: `certo ask`.
- Hand a run's problems to Certo's maintainers, keys hidden: `certo report`.
- Give an editor's agent Certo's runs, checks and docs: `certo mcp`.

## Where to go next

**New to Certo?** Start with [Getting started](getting-started.md). It
takes you from install to your first verified project.

**Want to do one specific thing?** Pick a guide:

| I want to... | Guide |
|---|---|
| Write a task the agent gets right, and Certo can check | [Write a task Certo can check](guides/write-a-good-task.md) |
| Know what to do after a verdict | [What to do after each verdict](guides/after-the-verdict.md) |
| Check the agent's work before I keep it, and undo it if needed | [Review the agent's work safely](guides/review-the-agents-work.md) |
| Use OpenAI, Claude or Gemini | [OpenAI, Claude and Gemini](guides/openai-claude-gemini.md) |
| Use a model on my own machine | [Ollama and local models](guides/ollama-and-local-models.md) |
| Pick which local model to use | [Choose a local model](guides/choose-a-local-model.md) |
| Let the agent work on a project I already have | [Work on an existing project](guides/work-on-an-existing-project.md) |
| Work with Certo in one terminal window, a message at a time | [The interactive session](guides/interactive-mode.md#the-interactive-session) |
| Send a run's problems to Certo's maintainers | [`certo report`](reference/commands.md#certo-report) |
| Update the model ratings from current benchmark data | [`certo models refresh`](reference/commands.md#certo-models-refresh) |
| Answer the agent's questions, or approve each action | [Interactive and confirm mode](guides/interactive-mode.md) |
| Let Certo choose the model for each task | [Pick models automatically](guides/pick-models-automatically.md) |
| Hand a task to the next model when one can't finish, or its provider fails | [Escalate between models](guides/escalate-between-models.md) |
| Decide between automatic model choice and escalation | [Auto-model or escalation](concepts/auto-model-or-escalation.md) |
| Understand which model settings Certo uses, and from which file | [Where model settings come from](concepts/where-model-settings-come-from.md) |
| Set up my project so Certo can check it | [Make your project checkable](guides/make-a-project-checkable.md) |
| Check that my web app or server really starts | [Check that the app starts](guides/check-that-the-app-starts.md) |
| Check projects in CI | [Verify in CI](guides/verify-in-ci.md) |
| Turn a GitHub issue into a checked pull request | [The GitHub Action](guides/github-action.md) |
| Check my work before each commit | [Verify before every commit](guides/verify-before-commit.md) |
| Check what another AI tool wrote (Claude Code, Cursor, Aider...) | [Check another AI tool's work](guides/verify-another-tools-work.md) |
| Add my own pass/fail rules for a task | [Acceptance checks](guides/acceptance-checks.md) |
| Check the work with tests written before the build | [Independent tests](guides/independent-tests.md) |
| Install on Windows, add an optional part, upgrade or remove Certo | [Install, upgrade and remove](guides/install-and-upgrade.md) |
| Run the agent inside a container | [Run in Docker](guides/run-in-docker.md) |
| Call Certo over HTTP | [Run as a server](guides/run-as-a-server.md) |
| Use Certo from an editor or an agent | [Use Certo over MCP](guides/use-certo-over-mcp.md) |
| Use Certo's MCP server on another machine | [Over SSH](guides/use-certo-mcp-on-another-machine.md) |
| Ask a question about Certo and get the answer from these docs, with links | [`certo ask`](reference/commands.md#certo-ask) |
| See what a run did and what it cost | [Run records and costs](guides/run-records-and-costs.md) |
| Spend less on cloud models, without worse results | [Keep costs down](guides/keep-costs-down.md) |
| Continue a task after an interruption or a failed verdict | [Resume an interrupted run](guides/resume-a-run.md) |
| Build something bigger in steps, each checked before the next | [Run a task in milestones](guides/run-in-milestones.md) |
| See a whole app built that way, step by step | [Build an app in several tasks](guides/build-an-app-in-several-tasks.md) |
| Undo what the agent did, back to an earlier point | [Go back to an earlier point](guides/checkpoints.md) |
| Teach the agent my conventions, for every project or one | [Manage skills](guides/manage-skills.md) |
| Give the agent a new action, in Python | [Add custom tools](guides/add-custom-tools.md) |
| Try the same task on several models, side by side | [Compare models on one task](guides/compare-models-on-a-task.md) |
| Measure which models and strategies really deliver | [Benchmark models and strategies](guides/benchmark.md) |
| Set up my own benchmark file | [Write a benchmark file](guides/write-a-benchmark-file.md) |
| Benchmark my own tasks, or add one to Certo's set | [Write or contribute a benchmark task](guides/contribute-a-benchmark-task.md) |
| See how Certo did on its own benchmark | [the GitHub Action's first live trial, 0.2.8](benchmark/action-trial-0.2.8.md), [`certo explain` against a task, 0.2.8](benchmark/explain-0.2.8.md), [the interactive session from an empty setup, 0.2.7](benchmark/session-0.2.7.md), [a run in Docker from an installed Certo](benchmark/docker-run-0.2.6.md), [the scratch folder](benchmark/scratch-folder-0.2.6.md), [auto-model by fit with Qwen4 as the local model, 0.2.8](benchmark/auto-fit-qwen4-0.2.8.md), [work nothing could check handed to the next model, 0.2.8](benchmark/inconclusive-handover-0.2.8.md), [Qwen4 on Basalt against Ollama, 0.2.8](benchmark/basalt-vs-ollama-0.2.8.md), [auto-model by fit against the weights rule, 5 of 13 tasks](benchmark/auto-fit-vs-weights-0.2.6.md), [Qwen4 35B-A3B against qwen3.8 27B, local](benchmark/qwen4-vs-qwen38-0.2.6.md), [Baseline 0.1.23](benchmark/baseline-0.1.23.md), [0.1.22](benchmark/baseline-0.1.22.md), [0.1.18, local](benchmark/baseline-0.1.18-local.md), [0.1.15](benchmark/baseline-0.1.15.md) (and [0.1.13](benchmark/baseline-0.1.13.md)), [escalation in 0.1.17](benchmark/escalation-0.1.17.md), [one escalation run](benchmark/escalation-wordle-0.1.19.md), [escalation past a provider failure](benchmark/escalation-provider-failure-0.1.22.md), [escalation past failing tests](benchmark/escalation-handoff-0.1.23.md), [the Haiku → Sonnet ladder in 0.1.25](benchmark/ladder-haiku-sonnet-0.1.25.md), [a lower reasoning effort first in 0.2.2](benchmark/effort-0.2.2.md), [auto-model on hand and computed ratings in 0.2.4](benchmark/ratings-0.2.4.md), [the ladder derived from those ratings in 0.2.4](benchmark/ladder-computed-0.2.4.md), [that ladder with Haiku writing the independent tests in 0.2.5](benchmark/ladder-independent-0.2.5.md), [`semver-order` 8 times on a local model with those tests](benchmark/semver-independent-0.2.5.md), [the cli-entry-points skill, local and cloud](benchmark/cli-entry-points-0.2.6.md), [the 0.2.5 release check](benchmark/release-check-0.2.5.md), [the slow-test note in 0.2.5](benchmark/slow-tests-0.2.5.md), [Certo writing the milestones in 0.2.4](benchmark/make-milestones-0.2.4.md), [`certo ask` in 0.2.4](benchmark/ask-0.2.4.md), [every run option over MCP in 0.2.4](benchmark/mcp-options-0.2.4.md), [condensing on a local model at 32K in 0.1.25](benchmark/context-0.1.25.md), [the testable-interactive-apps skill in 0.1.26](benchmark/interactive-0.1.26.md), [the python-environment and node-project-setup skills in 0.1.27](benchmark/setup-skills-0.1.27.md), [the `unchanged` verdict live in 0.1.27](benchmark/unchanged-live-0.1.27.md), [`--resume` after Ctrl-C in 0.1.27](benchmark/resume-after-ctrl-c-0.1.27.md), [a ladder of models inside milestones in 0.1.27](benchmark/milestones-escalate-0.1.27.md), [the first milestone runs in 0.1.27](benchmark/milestones-live-0.1.27.md), [milestones against one go on a local model in 0.1.27](benchmark/milestones-0.1.27.md) ([with a larger window](benchmark/milestones-64k-0.1.27.md), [with a handover between milestones](benchmark/milestones-handover-0.1.27.md), [with 60 minutes per milestone](benchmark/milestones-60min-0.1.27.md)), [a smaller app built and verified on a local model in 0.1.27](benchmark/expenses-0.1.27.md) ([with tool-call reminders counted in a row](benchmark/reminders-in-a-row-0.1.27.md), [with a turn that ends on plans sent back, in 0.2.1](benchmark/next-step-0.2.1.md)), [tool-call reminders in 0.1.26](benchmark/reminders-0.1.26.md), [independent tests on saved projects](benchmark/independent-tests-replay-0.1.24.md), [the test writer's expected values in 0.1.25](benchmark/writer-arithmetic-0.1.25.md), [independent tests in live runs](benchmark/independent-tests-live-0.1.24.md), [check files changed by benchmark runs](benchmark/check-file-changes-0.1.24.md), [provider swap in 0.1.19](benchmark/provider-swap-0.1.19.md), [first run with two models in 0.1.21](benchmark/first-run-auto-model-0.1.21.md), [five models build an Asteroids-style game](benchmark/compare-asteroids-0.1.19.md) |

**Looking something up?** The reference pages are complete and exact:

- [Commands](reference/commands.md): every command, subcommand and flag.
- [Configuration](reference/configuration.md): every setting, its default,
  and where Certo reads it from.
- [Verdicts](reference/verdicts.md): every verification state and its exit
  code.
- [Verification by language](reference/verification-by-language.md): what
  Certo runs for each kind of project.
- [The model files](reference/models-yaml.md): the model
  list, your personal model settings, the task profiles and the
  escalation ladders, for automatic model selection, escalation and the
  benchmark.
- [bench.yaml](reference/bench-yaml.md): the benchmark file.
- [Server API](reference/server-api.md): every HTTP and WebSocket endpoint.
- [The JSON result](reference/json-result.md): what `certo --json`
  prints, field by field.

**Curious how it works?**

- [How verification works](concepts/how-verification-works.md)
- [Auto-model or escalation](concepts/auto-model-or-escalation.md)
- [Where model settings come from](concepts/where-model-settings-come-from.md)
- [Why agents lie](concepts/why-agents-lie.md)
- [Safety](concepts/safety.md)

**Have a question?** See [Questions and answers](questions-and-answers.md):
how handoff decides, what the next model gets, and verdicts in CI.

**Something went wrong?** See [Troubleshooting](troubleshooting.md).

## Experimental features

Seven features are **experimental**: they work and have tests, but haven't
been proven in real use the way the core has (verification, escalation and
the benchmark). Use them, report what breaks, and expect them to change
between minor versions. Fixes to the core come first.

| Feature | What isn't proven yet |
|---|---|
| [Docker execution](guides/run-in-docker.md) (`--execution docker`) | Run once in a real container, from an installed Certo ([the record](benchmark/docker-run-0.2.6.md)); escalation has never run there. Automatic model selection can't switch models during a run. |
| [Server task stores](guides/run-as-a-server.md#keep-task-records) other than `memory` (`sqlite`, `mysql`, `postgres`, `redis`) | `sqlite` is tested on a real file. `mysql` and `postgres` share its code and were checked live once, not in the test suite. `redis` is tested only where `redis-server` is installed. |
| [The OpenAI-compatible endpoint](guides/run-as-a-server.md#use-it-from-an-openai-compatible-client) (`/v1/chat/completions`) | The answer has no verdict, and earlier messages aren't replayed. |
| [Milestone mode](guides/run-in-milestones.md) (`--milestones`) | Benchmarked on two app tasks only ([the spreadsheet](benchmark/milestones-60min-0.1.27.md), [the expense ledger](benchmark/expenses-0.1.27.md)). Not in server mode (`certo-server`). Milestones Certo writes itself ([`--make-milestones`](guides/run-in-milestones.md#let-certo-write-the-milestones)) were benchmarked once, on two app tasks: no gain over hand-written ones or one go, and two runs lost on Haiku ([the benchmark](benchmark/make-milestones-0.2.4.md)). A climb inside a milestone has been seen live once, not in a benchmark. |
| [The MCP server](guides/use-certo-over-mcp.md) (`certo mcp`) | Checked live from Claude Code and from the `mcp` Python package's client, over stdio, and [over SSH on another machine](guides/use-certo-mcp-on-another-machine.md) (handshake and tools that call no model); not yet from other editors. Every option of a run, the core tools, Certo's docs (`search_docs`, `read_docs`) and the project resources; the other commands come in later 0.2 versions. Runs are kept in memory and stop when the client closes. |
| [Skills downloaded from git](guides/manage-skills.md#download-a-skill-from-git) (`certo skills add github:...`) | Licenses are detected with a text match, only `SKILL.md` folders can be installed, and no third-party skill has been benchmarked. |
| [Trusted skill repositories](guides/manage-skills.md#trust-a-whole-repository) (`certo skills assess`, `certo skills suggest`) | Classification and matching are word rules on each skill's name, description and triggers. No benchmark yet shows whether the skills a run adds help; `CERTO_TRUSTED_SKILLS_TOKENS=0` turns them off. |

The rest of server mode (`POST /tasks`, the WebSocket stream, the memory
store) is not experimental, but has no authentication: see the first
limitation below.

## Known limitations

- **Server mode has no authentication.** Run it on `127.0.0.1` or behind
  your own gateway. See [Safety](concepts/safety.md#server-mode).
- **Verification only knows what the checks test.** Untested features can
  be broken and still `verified`, and interactive menus are never
  exercised. See [How verification works](concepts/how-verification-works.md#what-verification-cant-do).
- **Some rules are only instructions to the model**, such as writing a
  `README.md` or not asking questions. A model can ignore them.
- **Covered languages:** Python, Node, Go, Rust and Java. Other projects,
  and standalone HTML pages, end `inconclusive`. Java needs Maven or Gradle
  installed. See [Verification by language](reference/verification-by-language.md).
- **Windows file permissions:** settings files inherit the folder's access
  permissions. Certo does not set Windows ACLs; Unix permission `600` applies
  only on macOS and Linux. See [Safety](concepts/safety.md#secrets).
- **The interactive session hasn't been tried on Windows.** Its
  full-screen view has been used by hand only on macOS; the tests run
  on Windows too. A report from a Windows terminal is welcome:
  [#43](https://github.com/alessioricco/certo/issues/43).
- **Docker mode is experimental** (see above): automatic model
  selection can't switch models in the middle of a Docker run, and the
  model is called from inside the container, so a model server on
  `localhost` isn't reachable there. See [Run in Docker](guides/run-in-docker.md).
- **Some local models do no work on some setups**: they write their tool
  calls as plain text, and the run ends at once. `certo check` tests for
  it. Which models worked in Certo's benchmark:
  [Choose a local model](guides/choose-a-local-model.md).
- **Certo doesn't run while OpenHands plugins would load.** If you use
  OpenHands itself and keep plugins in `~/.agents/plugins/` or
  `~/.openhands/plugins/`, move them aside while you use Certo. See
  [OpenHands plugins](guides/manage-skills.md#openhands-plugins).
- **Costs show as unknown** for models newer than your installed LiteLLM.
- **New, empty folders:** the agent starts with a Python environment only
  if the task mentions Python (or a Python tool such as pytest). Otherwise
  packages the agent installs may land outside the project's environment,
  and imports can fail during verification until they are installed again.
- **A test runner Certo doesn't recognise counts "no tests" as a pass**
  when it exits successfully. `node --test`, Jest, Vitest, pytest, Go and
  Cargo are recognised. See
  [Verification by language](reference/verification-by-language.md#node-in-detail).
- **Escalation climbs only on a verification signal, a provider
  failure, or a rung using up its share of the time.** In a project with nothing to check, each rung ends
  `inconclusive`: the task moves to one more model, then the climb stops.
  In Docker mode a provider failure can't be told apart from another run
  error. See [Escalate between models](guides/escalate-between-models.md).
- **Resume in Docker mode starts a new conversation**: the agent gets the
  task, Certo's status record and the files, but not its earlier
  conversation. See [Resume an interrupted run](guides/resume-a-run.md#when-the-conversation-cant-be-resumed).
- **A task that is exactly the name of an existing file** in the current
  folder is read from that file.
- **The agent's questions (`CERTO_INTERACTIVE`) cover only its part of a
  task**: Certo's checks and the fix attempts after them ask nothing
  (in milestones, the pause after each milestone does). Neither it nor
  confirm mode works in server mode. See
  [Interactive and confirm mode](guides/interactive-mode.md).
- **The OpenAI-compatible endpoint** is experimental: it returns no
  verdict and doesn't replay chat history. See [Run as a server](guides/run-as-a-server.md#use-it-from-an-openai-compatible-client).
- **Skills downloaded from git** are experimental. Their licenses are
  detected with a simple text match, and only `SKILL.md` folders can be
  downloaded. See
  [Manage skills](guides/manage-skills.md#download-a-skill-from-git).

## For contributors

How to work on Certo itself, run its tests and make a release is in
[CONTRIBUTING.md](../CONTRIBUTING.md). Where the project is going is in
[ROADMAP.md](../ROADMAP.md), what's left to do in [TODO.md](../TODO.md),
and the reasons behind design decisions in
[DECISIONS.md](../DECISIONS.md). The
original build plan is [SPEC.md](history/SPEC.md).
