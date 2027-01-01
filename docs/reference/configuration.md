# Configuration

Every setting Certo reads: its default, what it does, and where Certo looks
for it. It is for looking things up. To set up a model the easy way, see
[Getting started](../getting-started.md).

## Where Certo looks

All settings are environment variables. Certo looks for each one in four
places, in this order, and uses the first value it finds:

| Order | Place | Written by |
|---|---|---|
| 1 | A variable exported in your shell | you |
| 2 | `.env` in the folder where you run `certo`; never in the interactive session ([below](#the-interactive-session-doesnt-read-the-folders-env)) | you, or `certo init --local` |
| 3 | The configuration file, `config.json`, for the model and its key and address ([below](#the-configuration-file-configjson)) | the setup in `certo`, or you |
| 4 | The user settings file: `$XDG_CONFIG_HOME/certo/.env`, or `~/.config/certo/.env` when `XDG_CONFIG_HOME` is not set or not an absolute path. The same path on macOS, Linux and Windows. | `certo init` (the default, `--global`) |

- Each setting is looked up on its own. A project's `.env` can set only
  `CERTO_LLM_MODEL` and still get `CERTO_LLM_API_KEY` from the user file.
- An empty value (`CERTO_LLM_API_KEY=`) counts as not set, so it doesn't
  hide a value from a later place.
- `${VAR}` inside either file is replaced with the value of `VAR`, from
  your shell or from a line above it. This lets you keep a key in your
  shell under a name that other tools don't read, and give it to Certo
  under the name it expects:

  ```bash
  # in your shell profile
  export ANTHROPIC_API_KEY_LOCAL=...
  ```

  ```dotenv
  # in .env
  CERTO_LLM_API_KEY=${ANTHROPIC_API_KEY_LOCAL}
  ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY_LOCAL}
  ```

  The variables a `.env` file sets exist only inside Certo's own
  process, so other programs, such as an assistant that switches to
  paid API use when it sees `ANTHROPIC_API_KEY`, don't see them. The
  second line covers [`models.yaml`](models-yaml.md) entries that use
  `${ANTHROPIC_API_KEY}`. A value already exported in your shell wins
  over the file's.
- `certo check` shows where each LLM setting came from.
- `certo verify` reads no settings at all.

### The configuration file: config.json

From 0.3 the models live in one JSON file, next to the user settings
file: `$XDG_CONFIG_HOME/certo/config.json`, or
`~/.config/certo/config.json`. The setup in the interactive session
(`certo`, then `/setup`) writes it; you can also edit it by hand.

```json
{
  "model": "anthropic/claude-sonnet-5-5",
  "models": {
    "anthropic/claude-sonnet-5-5": {},
    "ollama/qwen4:35b-a3b-q4_K_M": {"base_url": "http://localhost:11434", "timeout_seconds": 1200},
    "hosted_vllm/qwen4": {"base_url": "http://192.168.1.20:8001/v1", "api_key": "${SERVER_KEY}"}
  }
}
```

| Field | What it does |
|---|---|
| `model` | The model in use. |
| `models` | Every model you set up, by its LiteLLM id. `/model` in the session and `--model` switch between them, each with its own settings. |
| `base_url` | The server's address, for a local model or a server of your own. |
| `api_key` | The key, written out or as `${NAME}`, replaced with the variable `NAME` from your shell when Certo reads the file. Leave it out for a provider with its own key variable (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`, `MOONSHOT_API_KEY`, `MINIMAX_API_KEY`): Certo reads that variable. |
| `timeout_seconds` | How long one answer may take, as `CERTO_LLM_TIMEOUT_SECONDS`. |

- The file takes the place of the user settings file's four model
  settings (`CERTO_LLM_MODEL`, `CERTO_LLM_API_KEY`, `CERTO_LLM_BASE_URL`,
  `CERTO_LLM_TIMEOUT_SECONDS`): when it exists, those lines of the user
  settings file are not read. Its other settings still are.
- The shell and the folder's `.env` still come first. A model named there
  gets its key and address from the file when the file lists it.
- Certo writes the file readable only by you. A `${NAME}` whose variable
  isn't set stops Certo with an error that names the variable.
- `certo mcp --settings FILE` reads neither file, only `FILE`.

### The interactive session doesn't read the folder's .env

From 0.3 the session (`certo` with no task) works on the folder it starts
in, which is your project, and a project's `.env` holds the app's own
settings and secrets. So the session never reads it: its model comes
from your shell and `config.json`, its other settings from your shell and
the user settings file. The app's keys stay out of Certo, and a
`CERTO_LLM_MODEL` or `OPENAI_API_KEY` written for the app can't change
the model Certo uses.

`certo "task"`, scripts, the GitHub Action and the MCP server still read
the folder's `.env` as before.

Relative paths, such as `./projects`, are relative to the folder where you
run `certo`.

**Value formats.** Yes/no settings accept `1`, `true`, `yes`, `on` and
`0`, `false`, `no`, `off` (any case). Choice settings ignore case. Number
settings must be whole numbers; an invalid value stops Certo with a
`Configuration error` that names the variable.

**Old names.** Before the rename to Certo, settings were called
`HARNESS_*`. An old `HARNESS_` name is still read when the `CERTO_` one is
not set, with a warning to rename it. This does not apply to the LLM
settings: the bare `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL` and
`LLM_REASONING_EFFORT` (used up to version 0.1.1) are never read, so other
tools' variables can't leak in. If one is set while the `CERTO_LLM_` one is
missing, the error message names it.

## Model

| Variable | Default | Meaning |
|---|---|---|
| `CERTO_LLM_MODEL` | **required**, unless the model files pick the model (`--escalate`, `--auto-model`, `CERTO_MODEL_SELECTION`) | The model, as a [LiteLLM model id](https://docs.litellm.ai/docs/providers): `provider/model`, e.g. `anthropic/claude-sonnet-5-5`, `openai/gpt-6.1-sol`, `ollama/qwen3.8:27b`. Changing this is the only thing needed to switch provider. |
| `CERTO_LLM_API_KEY` | required, unless `CERTO_LLM_BASE_URL` is set or the model files pick the model | The key for the provider in `CERTO_LLM_MODEL`. |
| `CERTO_LLM_BASE_URL` | empty | The server address, for a local or self-hosted model, e.g. `http://localhost:11434`. In a `.env` file, leave the line with nothing after `=` when unused: `python-dotenv` keeps a trailing `# comment` on an otherwise empty value as the value itself. |
| `CERTO_LLM_REASONING_EFFORT` | empty | How much the model should think: `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`, or any value your provider accepts (not checked by Certo). `none` or `off` sends no reasoning setting. Empty means `high`, except for `ollama/` and `ollama_chat/` models, where empty means none. Run output and records name the effort next to the model, and an empty value as `effort default`. |
| `CERTO_LLM_CONTEXT_TOKENS` | `0` | The model's context window (how much it can see at once), in tokens. `0`: what LiteLLM reports for a cloud model; for an Ollama model, Certo asks the server after loading the model. A set value is used instead, and for Ollama it is also asked from the server, so you don't have to restart Ollama with `OLLAMA_CONTEXT_LENGTH`. A window under 16,384 tokens is refused. See [Give the model a large enough context window](../guides/ollama-and-local-models.md#give-the-model-a-large-enough-context-window). |
| `CERTO_LLM_TIMEOUT_SECONDS` | `300` | How long one call to the model may take, in seconds. A call that takes longer fails and is tried again from the start, up to 5 more times. On local runs a call never waits longer than the time left in `CERTO_MAX_TASK_SECONDS`. `0` means no limit. Raise it for slow local models: `certo init` writes `1200` when you choose Ollama. See [Ollama and local models](../guides/ollama-and-local-models.md#slow-answers-and-the-call-timeout). |

Per-run overrides: `--model`, `--api-key`, `--base-url`,
`--reasoning-effort` (see [Commands](commands.md#certo)). The flags are
applied before the required-field checks, so `--model` alone is enough
when `CERTO_LLM_MODEL` is unset, and `--model` with `--base-url` is
enough for a local model that needs no key.

## Where the agent works

| Variable | Default | Meaning |
|---|---|---|
| `CERTO_WORKSPACE` | `.` | The folder the agent works in when `--project` is not given. In a Certo workspace (a folder with `projects/`), a new task gets `projects/<name>` instead, named after the task. |
| `CERTO_PROJECTS_DIR` | `./projects` | The parent folder for `--project NAME`, which becomes `CERTO_PROJECTS_DIR/NAME`. |
| `CERTO_NO_WORKTREE_WARNING` | `false` | `true` turns off the warning printed before the agent edits a folder with uncommitted changes, or a folder outside git. |
| `CERTO_CONTEXT_WARN_TOKENS` | `32768` | Warn at the start of a run (and of each escalation rung) when the model's context window is smaller than this, in tokens. The run still starts. Certo knows the window when `CERTO_LLM_CONTEXT_TOKENS` or `context_tokens` sets it, or by asking Ollama; a cloud model's window isn't checked. `0` turns the warning off. Under 16,384 tokens the run is refused instead. See [Give the model a large enough context window](../guides/ollama-and-local-models.md#give-the-model-a-large-enough-context-window). |
| `CERTO_CONDENSE` | `true` | When the conversation nearly fills the model's context window, let the agent framework summarize the older steps (with the same model), keeping the task and the latest steps, instead of failing or, with Ollama, silently losing the start. It only acts near the window (`CERTO_LLM_CONTEXT_TOKENS`), so a run that fits is unchanged. `false` turns it off. See [Run records and costs](../guides/run-records-and-costs.md). |
| `CERTO_CREDITS` | `true` | In a project Certo created from scratch (not an existing project you point it at), add a credit before the checks run: a closing line `Generated with [Certo](https://github.com/alessioricco/Certo).` in `README.md`, and `<meta name="generator" content="Certo (https://github.com/alessioricco/Certo)">` in the `<head>` of each `index.html` near the top of the project (not in build output or `node_modules`). Added once, by Certo itself, not by the agent. `false` (or `no`) turns it off. |
| `CERTO_CHECKPOINTS` | `true` | During a run, snapshot the project's files into `.certo/checkpoints/` (before the agent, at every check run, at the end), for `certo checkpoints` and `certo rollback`. Needs git; never touches the project's own git repository. Only when the run keeps state (`CERTO_SAVE_STATE`). See [Go back to an earlier point](../guides/checkpoints.md). |
| `CERTO_UNDO_WORSE_FIX` | `false` | When a fix attempt leaves more checks failing than before it, put the project's files back as they were before the attempt, tell the agent, and go on from there. Off by default and not benchmarked yet. Needs `CERTO_CHECKPOINTS` and git; without them nothing is undone. See [Undo a fix attempt that made things worse](../guides/checkpoints.md#undo-a-fix-attempt-that-made-things-worse). |
| `CERTO_APP_START` | empty | The command that starts your app, for the [app start check](../guides/check-that-the-app-starts.md): after the project's own checks, Certo runs it from the project folder (without a shell), waits for an HTTP answer, and stops the app. The app gets a free port in the `PORT` environment variable; `{port}` in the command is replaced with it. Empty: no such check. Not under `--execution docker`. |
| `CERTO_APP_URL` | `/` | With `CERTO_APP_START`: the path that must answer with a status below 400, on `127.0.0.1` and the port Certo chose. A full `http://` or `https://` URL also works; `{port}` in it is replaced. |
| `CERTO_APP_READY_SECONDS` | `30` | With `CERTO_APP_START`: how long the app has to answer, in seconds. |
| `CERTO_SAVE_STATE` | `true` | The `certo` command keeps the last run's state in the project's `.certo/` folder, for `certo --resume`, and adds the run to `.certo/RUNS.md` with [its report](../guides/run-records-and-costs.md#the-report-of-each-run) in `.certo/reports/`. `false` turns them off (`--resume` still saves). Server mode and `certo bench` never write it. See [Resume an interrupted run](../guides/resume-a-run.md). |

## Limits and verification

| Variable | Default | Meaning |
|---|---|---|
| `CERTO_MAX_ITERATIONS` | `50` | The most steps the agent may take in one run on a cloud model (a local one has `CERTO_MAX_ITERATIONS_LOCAL`); `--max-steps N` sets both for one run. In milestone mode each milestone gets this many. Each retry after a failed check is a new run with the same limit. A run that uses all its steps is checked like a finished one: passing checks give `verified`, failing checks get the fix attempts (with `--auto-model`, on the next model), and nothing to check gives `stuck`. |
| `CERTO_MAX_ITERATIONS_LOCAL` | `150` | The same limit for a local model: one served by Ollama, LM Studio, vLLM or llamafile, or at an address on this machine or your network. A local model takes more, smaller steps, and they cost nothing. With `--auto-model`, each model has its own limit when Certo switches. See [More steps for a local model](../guides/ollama-and-local-models.md#more-steps-for-a-local-model). |
| `CERTO_MILESTONE_TIME_RETRIES` | `1` | In milestone mode, how many times a milestone that ran out of time (`budget_exhausted`) after changing files goes on in a new conversation, with its own time budget, before the milestones stop. `0` stops at the first time-out. See [Run in milestones](../guides/run-in-milestones.md). |
| `CERTO_MAX_TASK_SECONDS` | `1800` | The time budget for the whole task, in seconds: the first run plus every retry; `--max-time MINUTES` sets it for one run. In milestone mode each milestone gets this much. With escalation it is one budget for every rung, and each rung but the last gets half of the time left when it starts; a rung that uses up its share hands the task to the next one ([Escalate between models](../guides/escalate-between-models.md#what-makes-certo-climb)). When it runs out, the verdict is `budget_exhausted`. When it runs out during a run, the agent is stopped after its current step. On local runs, neither a terminal command nor a call to the model can wait longer than the time left, and a model call that fails after the budget isn't tried again, so a task ends within a few seconds of its budget. When the agent's last run ends after the budget, Certo still runs the project's checks once, with no fix attempt: passing work is `verified`. Before the end (15% of the budget, between 2 and 10 minutes, so 9 minutes for an hour), Certo tells the agent once that time is nearly up: finish what is open, make the checks pass, record what was done, and meet the required acceptance checks that don't hold yet, which it names. Not with a budget of 2 minutes or less. When one of the agent's own test runs takes a tenth of the budget or more (at least a minute; with escalation, a tenth of the rung's share), Certo tells it once to run only the tests for what it changed while it works, the whole suite once at the end, and to fix or narrow a test that fails on a timeout first. At the end of every local run, Certo stops the processes the agent left running in the project (a test run or server started in the background) and names them. |
| `CERTO_TOOL_CALL_REMINDERS` | `3` | When the agent ends with a tool call written as text instead of making it, or with a sentence that only says what it will do next ("Now let me add the tests."), which some local models do, Certo tells it to make the call and lets it go on, at most this many times in a row (each model on an escalation ladder, and each milestone, counts its own). A real tool call after a reminder starts the count again. A model that makes real tool calls is never sent one. `0` turns this off. See [Troubleshooting](../troubleshooting.md#the-run-ends-at-once-with-a-tool-call-as-the-agents-last-message). |
| `CERTO_VERIFY_TESTS` | `always` | `always` or `never`. With `never`, Certo doesn't check the result, and the verdict is always `inconclusive`. |
| `CERTO_MAX_VERIFY_RETRIES` | `2` | How many times a failure is sent back to the agent to fix. Must be at least 1. Also used for unfinished to-do items. |
| `CERTO_CONFIRM_MODE` | `never` | `never` or `always`. `always` asks you to approve every action. See [Interactive and confirm mode](../guides/interactive-mode.md). |
| `CERTO_INTERACTIVE` | `false` | Let the agent stop and ask you questions (`Your reply`), also in the [interactive session](../guides/interactive-mode.md#the-interactive-session). In a terminal, the `--interactive` flag opens the session instead; without a terminal, or with `--json`, the flag is the same as this setting. In milestone mode, Certo also asks after each verified milestone whether to go on ([Run in milestones](../guides/run-in-milestones.md#run-it)). Has no useful effect in server mode. |
| `CERTO_INDEPENDENT_TESTS` | `false` | Before the build, separate conversations with the same model write sets of tests from the task and the project as it is then; after the verdict, Certo runs them and prints the result under it. Report only: the verdict and exit code don't change (unless `CERTO_INDEPENDENT_TESTS_STRICT`). Local runs only, not on `--resume`. The same as `--independent-tests`. See [Independent tests](../guides/independent-tests.md). |
| `CERTO_INDEPENDENT_TESTS_STRICT` | `false` | When most sets of independent tests fail, a `verified` run ends `independent_failed` (exit 1) instead. Turns the tests on. The same as `--independent-tests-strict`. See [Make them change the verdict](../guides/independent-tests.md#make-them-change-the-verdict). |
| `CERTO_INDEPENDENT_TESTS_MODEL` | empty | The model that writes the [independent tests](../guides/independent-tests.md), by its name in `models.yaml` (it must be enabled there; a wrong name refuses the run before it starts). Empty: the run's own model; with `--escalate`, the first model of the ladder. A weaker model writes milder tests that catch less. |
| `CERTO_INDEPENDENT_TESTS_SETS` | `3` | How many sets of independent tests are written, each by its own conversation, from 1 to 5. The result is `failed` only when most sets fail (2 of 3), `split` when fewer do. |
| `CERTO_PROGRESS_SECONDS` | `120` | How often a run in the terminal prints its progress line while the agent works, in seconds: the milestone, the model Certo chose (escalation, `--auto-model`), the fix attempt, the last check run, the time and the cost so far. It is also printed after each check run and when a fix attempt starts. `0` turns the line off. The interactive session shows it live in its status line instead. See [The progress line](../guides/run-records-and-costs.md#the-progress-line). |
| `CERTO_TRUSTED_SKILLS_TOKENS` | `4000` | How much of the system prompt skills from your trusted repositories may take in a run, in rough tokens (four characters each). The usable skills that fit the run's project and task (as `certo skills suggest` shows them) are added best first, whole, until this is used up. Needs `certo skills assess` first. `0` turns them off. See [Trust a whole repository](../guides/manage-skills.md#trust-a-whole-repository). |
| `CERTO_VERBOSE` | `false` | Print the agent's full output: the whole system prompt, the task with the skills Certo adds, and the SDK's `INFO` logs. By default the system prompt and the task are one line each and the `INFO` logs are hidden (the SDK's own `LOG_LEVEL`, when set, still applies). The same as `--verbose`. |

## Execution

| Variable | Default | Meaning |
|---|---|---|
| `CERTO_EXECUTION` | `local` | `local` or `docker`: where the agent's tools run. `docker` is [experimental](../README.md#experimental-features). See [Run in Docker](../guides/run-in-docker.md). |
| `CERTO_DOCKER_IMAGE` | `certo/agent-server:local` | The image for Docker mode. Certo builds it on first use, from the installed package. See [The image](../guides/run-in-docker.md#the-image). |
| `CERTO_DOCKER_PLATFORM` | `linux/arm64` on ARM machines, `linux/amd64` otherwise | `linux/amd64` or `linux/arm64`. Leave empty to detect. |

## Automatic model selection

| Variable | Default | Meaning |
|---|---|---|
| `CERTO_MODEL_SELECTION` | `manual` | `manual`, `auto` or `escalate`. `auto` is the same as `--auto-model`, `escalate` the same as `--escalate`. |
| `CERTO_MODELS_FILE` | empty | Your personal `models.yaml` (keys, addresses, which models you use). Empty: `./models.yaml`, else `~/.config/certo/models.yaml`. Read when selection is `auto` or `escalate`, and by `certo check`. See [The model files](models-yaml.md). |
| `CERTO_MODELS_LIST_FILE` | empty | The model catalog, `models_list.yaml` (the models and their ratings). Set: that file alone. Empty: Certo's own list, with your files on top (user settings folder, current folder, project). See [Where Certo looks](models-yaml.md#where-certo-looks). |
| `CERTO_TASK_PROFILES_FILE` | empty | The task profiles for `--auto-model`, `task_profiles.yaml`. Set: that file alone (`--auto-model` refuses a file with no profile). Empty: Certo's own profiles, with your files on top (user settings folder, current folder, project). See [Where Certo looks](models-yaml.md#where-certo-looks). |
| `CERTO_ESCALATION_FILE` | empty | The ladders for `--escalate` (and `certo bench`), `escalation.yaml`. Optional. Empty: `./escalation.yaml`, else `~/.config/certo/escalation.yaml`, else none, and `--escalate` derives a ladder from the ratings. |
| `CERTO_MAX_TASK_COST` | empty | A limit, in US dollars, on what one task may spend: every model call, fix attempts, escalation rungs and [independent tests](../guides/independent-tests.md) included. Certo checks the cost every few seconds and stops the agent at its next step once the cost reaches the limit, so a run can end a little over it (the calls made since the last reading are paid for). The checks then run once, and work that fails them ends `cost_exhausted`. With escalation, no rung starts past the limit either. Models with no known price count as 0. `--resume` starts a fresh limit. Empty means no limit. |
| `CERTO_ESCALATION_LADDER` | empty | With `escalate`: the ladder in `escalation.yaml` to climb. Empty uses the ladder named `default`, or one built from the ratings. |
| `CERTO_PLANNER_MODEL` | empty | With `--make-milestones`: the model that writes the milestones, by its name in `models.yaml` (it must be enabled there). Empty: with `auto` or `escalate`, the first model of the `planning` task profile that can be reached; else the run's own model. See [Let Certo write the milestones](../guides/run-in-milestones.md#let-certo-write-the-milestones). |
| `CERTO_PLANNER_REASONING_EFFORT` | `xhigh` | With `--make-milestones`: the reasoning effort of the planning call only, never the build's. One call, so more reasoning costs little: on Haiku, `xhigh` took 26 s and $0.003 against 12 s and $0.001 at `high` (and `max` 220 s, $0.025). It applies to local models too. `default` keeps the planner model's own. A model that refuses the effort plans at its own, and Certo says so. |
| `CERTO_ASK_MODEL` | empty | The model [`certo ask`](commands.md#certo-ask) answers with, by its name in `models.yaml` (it must be enabled there). Empty: the configured model (`CERTO_LLM_MODEL`). |
| `CERTO_ESCALATION_HANDOFF` | `continue` | With `escalate`: what the next model starts from. `continue`: the files as the previous model left them. `restart`: the files as they were before the first model, restored from a [checkpoint](../guides/checkpoints.md) (the previous model's work is kept in one). Needs git. See [Start each rung from the original files](../guides/escalate-between-models.md#start-each-rung-from-the-original-files). |

## Skills

Skills are managed with [`certo skills`](commands.md#certo-skills), in
`~/.config/certo/skills/` and `<project>/.certo/skills/`; no setting is
needed. The old folders' settings (`CERTO_SKILLS_DIR`,
`CERTO_THIRD_PARTY_SKILLS_DIR`, `CERTO_THIRD_PARTY_SKILLS_LOCK`) were
removed in 0.1.23; Certo warns while one is still set. See
[Moving from the old folders](../guides/manage-skills.md#moving-from-the-old-folders).

## Run records

| Variable | Default | Meaning |
|---|---|---|
| `CERTO_ARTIFACTS_DIR` | empty (off) | A folder where each run writes `metadata.json`, `transcript.json` and `metrics.json`. See [Run records and costs](../guides/run-records-and-costs.md). |

## Update check

| Variable | Default | Meaning |
|---|---|---|
| `CERTO_UPDATE_CHECK` | on | When a newer Certo is on PyPI, `certo` prints one line at the end of a command, such as `Certo 0.1.28 is out (you have 0.1.27). To update: uv tool upgrade certo`, with the command that matches how Certo was installed (`uv tool`, `pipx` or `pip`). It asks pypi.org at most once a day, in the background, and keeps the answer in `~/.cache/certo/update-check.json` (or under `XDG_CACHE_HOME`). Only in a terminal: never when the output goes to a file or a pipe, in CI (when `CI` is set), or in `certo bench`. `0` turns it off. |

## Server task records

Read only by `certo-server` and `certo-admin`. See
[Run as a server](../guides/run-as-a-server.md#keep-task-records). Every
store except `memory` is [experimental](../README.md#experimental-features).

| Variable | Default | Meaning |
|---|---|---|
| `CERTO_TASK_STORE` | `memory` | `memory`, `sqlite`, `mysql`, `postgres` or `redis`. |
| `CERTO_TASK_TTL_SECONDS` | `0` | Seconds to keep a finished task record. `0` keeps records forever. |
| `CERTO_TASK_STORE_SQLITE_PATH` | `./certo_tasks.db` | sqlite: the database file. |
| `CERTO_TASK_STORE_MYSQL_HOST` | `localhost` | mysql: host. |
| `CERTO_TASK_STORE_MYSQL_PORT` | `3306` | mysql: port. |
| `CERTO_TASK_STORE_MYSQL_USER` | `root` | mysql: user. |
| `CERTO_TASK_STORE_MYSQL_PASSWORD` | empty | mysql: password. |
| `CERTO_TASK_STORE_MYSQL_DATABASE` | `certo` | mysql: database. |
| `CERTO_TASK_STORE_POSTGRES_HOST` | `localhost` | postgres: host. |
| `CERTO_TASK_STORE_POSTGRES_PORT` | `5432` | postgres: port. |
| `CERTO_TASK_STORE_POSTGRES_USER` | `postgres` | postgres: user. |
| `CERTO_TASK_STORE_POSTGRES_PASSWORD` | empty | postgres: password. |
| `CERTO_TASK_STORE_POSTGRES_DATABASE` | `certo` | postgres: database. |
| `CERTO_TASK_STORE_REDIS_HOST` | `localhost` | redis: host. |
| `CERTO_TASK_STORE_REDIS_PORT` | `6379` | redis: port. |
| `CERTO_TASK_STORE_REDIS_DB` | `0` | redis: database number. |
| `CERTO_TASK_STORE_REDIS_PASSWORD` | empty | redis: password. |
| `CERTO_TASK_STORE_REDIS_USE_TLS` | `false` | redis: connect with TLS. |

**Stores created before the rename to Certo** keep working:

- sqlite: if the path is left at its default, `./certo_tasks.db` doesn't
  exist and `./harness_tasks.db` does, the old file is used, with a
  warning.
- SQL table: an old `harness_tasks` table is used (with a warning) when
  there is no `certo_tasks` table. Rename it when convenient:
  `ALTER TABLE harness_tasks RENAME TO certo_tasks`.
- mysql/postgres database: the default name changed from `harness` to
  `certo`, with no automatic fallback. To keep an old database, set
  `CERTO_TASK_STORE_MYSQL_DATABASE=harness` (or the `POSTGRES` one).
- redis: keys moved from `harness:` to `certo:`. Old keys are still read
  and move to the new name when a record is saved.

## Other variables Certo uses

| Variable | Meaning |
|---|---|
| `XDG_CONFIG_HOME` | Changes where the user settings file is (see the table at the top). To give only the MCP server another settings file, use [`certo mcp --settings FILE`](commands.md#certo-mcp) instead. |
| `XDG_CACHE_HOME` | Changes where the [update check](#update-check) keeps its answer, and where [`certo ask`](commands.md#certo-ask) keeps the docs it downloads. |
| `CI` | When set, there is no [update check](#update-check). |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`, `MOONSHOT_API_KEY`, `MINIMAX_API_KEY` | Read only by `certo init`, which offers to reuse them (and then writes `CERTO_LLM_API_KEY=${...}`). |
| `OPENHANDS_SUPPRESS_BANNER` | Certo sets it to `1` unless you set it, to hide the OpenHands start-up banner. |
| `LITELLM_MODE` | Certo sets it to `PRODUCTION` unless you set it. Otherwise LiteLLM loads a `.env` file of its own, found from its install folder, which could override your settings. |
