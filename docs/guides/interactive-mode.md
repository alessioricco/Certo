# Interactive and confirm mode

By default, Certo's agent works alone from start to finish. This guide
shows how to stay involved: the interactive session, where you give
tasks and follow-ups one message at a time; answering the agent's
questions (interactive mode); and approving every action before it runs
(confirm mode). They work only in the `certo` command, not in server
mode.

## The interactive session

In a terminal, run `certo` with no task, or `certo -i "task"` to start
with one (since 0.2.4). The session takes the whole terminal window: the
transcript at the top, starting with a header, an input box under it, and
a status line at the bottom:

```text
╭──────────────────────────────────────────────────────────────────╮
│                                                                  │
│  █▀▀ █▀▀ █▀█ ▀█▀ █▀█   ✓ certo 0.2.7                             │
│  █   █▀▀ █▀▄  █  █ █   the coding agent that checks its own work │
│  ▀▀▀ ▀▀▀ ▀ ▀  ▀  ▀▀▀                                             │
│                                                                  │
│  model    anthropic/claude-haiku-5-5                             │
│  folder   ~/code/greeter  (master)                               │
│  last run unchanged, 9 minutes ago · /resume continues it        │
│                                                                  │
│  Type what you want done here.                                   │
│  /help commands · @ files · ! shell · ? docs                     │
│                                                                  │
╰──────────────────────────────────────────────────────────────────╯

┌──────────────────────────────────────────────────────────────────────────────┐
│>                                                                             │
└──────────────────────────────────────────────────────────────────────────────┘
 haiku-5-5 · manual · ~/code/greeter
 ask before actions: off · mode: manual · effort: default   (shift+tab, ctrl+t, ctrl+o)
```

The header names the model, the folder with its git branch, how many
models your list has (when it has any), and how the last run in this
folder ended. On a terminal narrower than the box, the big letters are
left out. Colors (the header, the run banner, a green `✓ verified`, a red
failing verdict, a yellow unproven one) are used only on a terminal, and
never when the [`NO_COLOR`](https://no-color.org) environment variable is
set.

- **No setup first.** `cd` into your project and type `certo`. If no
  model is set up yet, the session starts by
  [choosing one](#the-first-time-choose-a-model), right there.
- **A message is a task.** The run prints what `certo "task"` prints
  (the agent's work, Certo's checks, the verdict) into the transcript.
  In a Certo workspace the task gets its own project folder, as usual.
- **The next message continues it**, as `certo --resume "message"`: the
  agent gets its conversation back, and Certo checks the result again.
  `/new` makes the next message a new task. After the first run in a
  folder, the banner before each run is one line (`── model · folder ·
  limits ──`), and the note about uncommitted changes isn't repeated:
  by then they are the agent's own.
- **A message can be a question.** When the agent changes no file, the
  verdict is `unchanged` at once: Certo doesn't press the agent to edit
  something, as a plain `certo "task"` does, because you are there to
  say what you wanted ([below](#a-question-instead-of-a-task)).
- **`@` names a file.** Type `@` and the start of a path: the files of
  the project folder are offered, one folder level at a time (Tab or the
  arrows choose). The agent gets the path without the `@`.
- **`!` runs a shell command** of your own in the project folder, with
  no agent: `!git status`, `!npm test`. Its output goes to the
  transcript; Ctrl-C ends it. It gets no input, so a command that asks
  something won't work. While a run works, it waits.
- **Alt+Enter** (or Ctrl+J) starts a new line in a message; Enter sends
  it. Pasted text keeps its lines.
- **Ctrl-C** stops a run after its current step; the next message
  continues it. With nothing running, it clears the input box. Ctrl-D
  (on an empty box) or `/quit` ends the session; a run still working is
  stopped first. When the session ends, the whole transcript is printed
  to the terminal, so it stays in its scrollback.
- **Scroll the transcript** with the mouse wheel or PgUp/PgDn; pressing
  Enter goes back to the end. The window keeps the last 5,000 lines; the
  transcript printed when the session ends has all of them. Up and Down in the input box bring back
  what you typed before, also in earlier sessions: the messages are
  kept in `~/.config/certo/session_history` (readable only by you;
  delete the file to forget them). Answers to questions, such as a key
  or `y`, are never kept. The session takes the mouse, so to select text
  for copying, hold Shift (Option in macOS Terminal) while you drag.
- **Under the prompt**, a status line shows the model, the mode, the
  project, the last verdict and its time, and what the session has
  spent; under it, the switches:

  ```text
   haiku-5-5 · manual · ledger · verified · 4m 12s · $0.03
   ask before actions: off · mode: manual · effort: default   (shift+tab, ctrl+t, ctrl+o)
  ```

  With `--auto-model` or `--escalate` the line shows the model that
  ended the last run, or `model per task` before the first.

  Shift+Tab turns asking before each action ([confirm mode](#confirm-mode-approve-every-action))
  on or off, Ctrl+T cycles the mode (manual, `--auto-model`,
  `--escalate`), Ctrl+O the reasoning effort. A switch changes the next
  task, never one that is running.
- **Type `/`** to see the commands, completed as you type (the table
  below). A command typed in part works when only one starts that way:
  `/q` is `/quit`, `/ver` is `/verify`.

### While a run works

The prompt stays, and the status line follows the run, about four times
a second. The model working now comes first: with `--escalate`, the
rung's model and which rung; with `--auto-model`, the model Certo chose
(and the next one, if a model fails and Certo moves on). Then the
milestone, the fix attempt and the last check run when they apply, the
agent's steps, the time, the cost so far and the last action:

```text
 ⠹ haiku-5-5 · step 7 · 17s · $0.0035 · last: terminal python -m pytest -v 2>&1; python -c "from hello im…
 ctrl+c stops · ask before actions: off · mode: manual · effort: default   (shift+tab, ctrl+t, ctrl+o)
```

```text
 ⠋ qwen3.8-27b-local · rung 1 of 6 · 11s · $0.0000
```

- **Questions come to the input box.** With asking before actions on,
  `Approve? [y/N]` replaces `>`: type the answer and press Enter. A
  command that asks, such as `/rollback`, asks there too. So do the
  questions `certo --interactive` asks about models: with
  `--auto-model`, which model to start on (Enter takes the recommended
  one, or type its number):

  ```text
  Use recommended model [qwen3.8-27b-local]? [Y/n or a number]:
  ```

  with `--escalate`, whether to try the next model before each climb;
  with `/make-milestones`, whether to run the plan, edit it first, or
  stop; in milestone mode, after each verified milestone, whether to go
  on, with a note for the next one, or stop
  ([Run in milestones](run-in-milestones.md#run-it)). The run waits for
  your answer. The agent itself doesn't stop to ask you (see
  [below](#why-the-agent-doesnt-ask-by-default)), unless you set
  `CERTO_INTERACTIVE=yes`: your next message continues the task.
- **`?` asks Certo's docs**, as `/ask`: type `?how does auto-model pick
  a model`. At the prompt, also while a run works; and at a run's
  question, where the answer comes first and the question is asked
  again. A `?` alone is an ordinary answer.
- **A message you type waits** for the run to end, then continues it.
  The status line shows it (`queued: ...`); a second message replaces
  the first. If you stop the run, the waiting message isn't sent, and
  Certo says so.
- **Commands:** `/help`, `/ask` (and `?`), `/model`, `/mode`, `/effort`, `/clear`
  and `/quit` work during a run. The others (`/verify`, `/new`,
  `/diff`, `/rollback`, ...) say they wait for the run to end. A command such as
  `/verify` works in the background too, with its name on the status
  line. `/clear` empties the screen; the transcript printed at the end
  still has everything.

The commands:

| Command | Does |
|---|---|
| `/help` | The commands and the keys. |
| `/new` | The next message is a new task. |
| `/resume` | Continue the last run here, as `certo --resume`. |
| `/milestones FILE` | Run a task file [milestone by milestone](run-in-milestones.md). |
| `/make-milestones [N] TASK` | Have a model [plan the milestones](run-in-milestones.md#let-certo-write-the-milestones), exactly `N` of them when given, then run them. |
| `/verify` | Check the project, with no agent (`certo verify`). |
| `/ask QUESTION` | Answer from Certo's docs (`certo ask`). `?QUESTION` does the same. |
| `/explain QUESTION` | Answer a question about the project from its files ([`certo explain`](../reference/commands.md#certo-explain)): reads only, changes nothing, runs no checks. Waits for a run to end. |
| `/report [NOTE]` | Write the last run's problems to a file (`certo report`). |
| `/diff` | The files the last task of this session changed, with lines added and removed. Before the first task: since the last run here that began with a checkpoint. |
| `/diff FILE` | That file's changes, line by line. |
| `/undo` | Put the files back as they were before the last task of this session (lists them and asks first). |
| `/checkpoints` | List the checkpoints. |
| `/rollback N` | Go back to checkpoint `N` (asks first). |
| `/check` | Test that the model works, with one small call (`certo check`). |
| `/setup` | Choose the models Certo uses, and save them in `config.json` for all folders ([below](#the-first-time-choose-a-model)). |
| `/model` | Choose your model from a menu of those in `config.json`, or change your models (its last line opens the setup). With no `config.json`, lists the models `models.yaml` enables. |
| `/model NAME`, `/model N` | Use this model for the next tasks: a name from the list (Tab completes it), its number, or a LiteLLM id (`provider/model`). |
| `/model default` | Back to the configured model (`CERTO_LLM_MODEL`). |
| `/mode manual\|auto\|escalate` | Set the mode, as Ctrl+T. |
| `/effort default\|low\|medium\|high` | Set the effort, as Ctrl+O. |
| `/clear` | Clear the screen. |
| `/quit` | End the session (also `/exit`, Ctrl-D). |

`/model` alone lists your models, with where each one runs and its price
per 1M tokens in / out:

```text
Your models (now: claude-haiku-5-5):
   1. qwen4-35b-local     local, turing.local:11434
   2. claude-haiku-5-5  ▸ cloud, $0.1/$0.5
   3. claude-sonnet-5-5   cloud, $2/$10
/model NAME or /model N uses one for the next tasks; /model default goes back to the configured one (claude-haiku-5-5).
```

With a
[`config.json`](../reference/configuration.md#the-configuration-file-configjson),
`/model` alone opens a menu of its models, the one in use marked. The
one you pick becomes the one in use, saved in the file, with its own key,
address and timeout. The menu's last line, "Change models", opens the
setup. During a run, `/model` prints the list instead. `/model NAME` and
`/model N` still pick one for the next tasks only. Without `config.json`,
`/model` lists the models `models.yaml` enables: a name brings its whole entry, so
`/model qwen4-35b-local` runs on the server that entry names. A name that isn't in the list is refused, and the model
stays as it was: `'qwen4-35b' isn't one of your models. Did you mean
qwen4-35b-local? The model is unchanged.` Choosing a model switches the
mode to manual.

`/diff` and `/undo` use the [checkpoints](checkpoints.md) Certo takes
during a run, so they need git and `CERTO_CHECKPOINTS` on (the default):

```text
> /diff
Since checkpoint 3 (checks 1: verified, 2026-12-09 00:11):
 greet.py | 4 ++--
 1 file changed, 2 insertions(+), 2 deletions(-)
/diff FILE shows one file's changes line by line; /undo puts all of them back.
```

`/undo` is `/rollback` to that checkpoint, so it can itself be undone
(the files before it become a checkpoint too). The agent's conversation
still describes the work that was undone: `/new` starts a clean task, or
tell the agent what you put back.

`/verify`, `/report`, `/diff`, `/undo`, `/checkpoints` and `/rollback`
work on the last task's project. Without a terminal (a pipe, CI) or with `--json`, no
session opens: scripts keep the plain run.

### A question instead of a task

Not every message asks for a change: "what does `greet` return for an
empty name?" is answered from the code. In the session, a first message
after which no file changed ends like this, with no further step:

```text
Certo: no file changed, so there was nothing to check for this message.

Verification: unchanged
  - The agent changed no file in the project folder. The checks pass, as they did before this message, so they show nothing about it. If you asked for a change, say so: your next message continues the task.
```

`unchanged` is not a failure. If you did ask for a change and the agent
made none (some local models stop early), say so in your next message.
Outside the session, `certo "task"` still asks the agent once to do the
task or say why not, since nobody is there to
([`unchanged` in more detail](../reference/verdicts.md#unchanged-in-more-detail)).
With `--escalate`, such a message isn't handed to the next model.

The agent still gets its usual instructions, so it may check the README
or run the tests before it answers; a question asked this way costs a
whole run. **`/explain QUESTION` is the lighter way:**

```text
/explain What happens if someone posts a note that is too big, and is that tested?
```

The agent gets only tools that list, search and read the project's
files: no terminal, no editor, so nothing can change. No checks run, no
checkpoint is taken and there is no verdict: the answer is the model's
reading of the files, and it ends with what it read and what it cost.
`@` works in the question. It uses the model of the session (the one
from `/model`, in manual mode). Settings files with keys (`.env`) are
never read, and nothing outside the project folder is. The same answer
from the command line: [`certo explain`](../reference/commands.md#certo-explain).

To ask about Certo itself, use `?` or `/ask`.

### The first time: choose a model

The session starts with the setup, in the input box, when there is no
[`config.json`](../reference/configuration.md#the-configuration-file-configjson)
yet, or when no model works (a model with no key). If a model already
works (set up with Certo 0.2, or exported in your shell), Ctrl-C leaves
the setup and the session goes on with that model; the next session asks
again, until the file exists. The setup starts from what this computer
already has, in this order:

1. your model from Certo 0.2, if you have one and no `config.json` yet:
   it is offered, and copied over on yes;
2. otherwise one menu with every kind of model, cloud and local. What
   this computer already has comes ticked: a provider whose key is
   exported in your shell (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`,
   `GEMINI_API_KEY` and the others `certo init` knows), and Ollama when
   it runs here.

The questions are menus, drawn above the input box as Claude Code draws
its own: ↑↓ move, a number goes to its line, Space ticks, Enter
confirms, Esc leaves the setup. In a menu with one answer, a number
answers at once.

```text
Which models do you use? Cloud providers and local ones
❯ 1. [✔] OpenAI (key found in OPENAI_API_KEY)
  2. [ ] Anthropic
  3. [ ] Google Gemini
  4. [ ] DeepSeek
  5. [ ] Kimi
  6. [ ] MiniMax
  7. [✔] Ollama (local models, no key) · running on this computer
  8. [ ] A model server at an address (vLLM, LM Studio, llama.cpp...)
  9. [ ] Another provider (advanced: a LiteLLM model id)
Space to select · Enter to confirm · ↑↓ to move · Esc to cancel
```

Then, for each line ticked:

- **A cloud provider:** its key, when none was found: typed (hidden:
  never shown on screen, in the transcript or in the input history) or
  the name of the variable that holds it. Then Certo asks the provider
  which models that key can use, and lists the ones it can work with
  (chat models that can call tools), newest first with the month each
  came out, the recommended one ticked. Tick as many as you like. A key
  the provider refuses is said at once, and that provider is left out.
- **Ollama:** only its address (Enter keeps `http://localhost:11434`;
  type another machine's if it runs there). Certo lists the models
  installed there to tick. No model id to know.
- **A model server at an address:** its address, and whether it needs a
  key. Certo asks the server for its models and lists them.
- **Another provider:** any LiteLLM model id, for a provider not in the
  list. Only here do you type an id.

Enter on an empty answer skips a question: no address, no key, no id.

Each answer stays in the transcript as one line. When you have more
than one model, the last question is which one to use now; `/model`
switches later. Then:

```text
Saved in /home/me/.config/certo/config.json
```

**Changing your models later.** `/setup` (or `/model`, then its last
line) shows what the file has, then the same menu with your models
ticked: tick a provider or a model to add it, untick it to remove it.
A key already in the file is used again, not asked. Only the models you
add get a test call. Unticking everything changes nothing.

```text
Your models now (/home/me/.config/certo/config.json):
  • anthropic/claude-sonnet-5-5 (in use)
  • ollama/qwen4:35b-a3b-q4_K_M at http://localhost:11434
Tick or untick below to change them.
```

Above each menu, Certo repeats what you picked in the first menu and
which of them this menu is for. A long list shows 12 lines at a time
and scrolls with ↑↓; typing filters it (`mini`, `6.1`), Backspace
undoes a letter, and what you ticked stays ticked while hidden. Dated
copies of a model (`gpt-5.5-2026-04-23` next to `gpt-5.5`) and models
made for one use (audio, search, healthcare) are folded into one line
near the end, "N more versions"; tick it to see them all.

```text
You picked: OpenAI, Ollama
Now: OpenAI (1 of 2)
Which OpenAI models? Newest first
❯  1. [ ] gpt-6.3-astra · Dec 2026
   2. [ ] gpt-6.2-sol · Nov 2026
   3. [ ] gpt-6.2-astra · Oct 2026
   4. [ ] gpt-6.1-terra · Oct 2026
   5. [✔] gpt-6.1-sol · Sep 2026 · recommended
   ...
  12. [ ] gpt-5.5-pro · Apr 2026
  ↓ 15 more
Type to filter · Space to select · Enter to confirm · ↑↓ to move · Esc to cancel
```

A model too new for the price list Certo uses (LiteLLM's) is still
shown, marked `new: no price yet`, when it looks like one Certo knows
(`claude-opus-5-6` next to `claude-opus-5-5`). If you pick it, the
setup says so: its cost shows as unknown and counts as 0, so
`CERTO_MAX_TASK_COST` can't stop it.

OpenAI and Anthropic give each model's date; other providers' lists
keep their own order, without dates. MiniMax has no list Certo can
read, so it offers its recommended model to accept or change.

The answers are saved in one file,
[`config.json`](../reference/configuration.md#the-configuration-file-configjson):

```json
{
  "model": "anthropic/claude-sonnet-5-5",
  "models": {
    "anthropic/claude-sonnet-5-5": {"api_key": "sk-ant-..."},
    "hosted_vllm/qwen4": {
      "base_url": "http://192.168.1.20:8001/v1",
      "api_key": "${SERVER_KEY}",
      "timeout_seconds": 1200
    }
  }
}
```

- A provider's own key variable is never copied: the file keeps no key
  for that model, and Certo reads the variable each time.
- Another key is yours to place: typed, it is written in the file, which
  only you can read; or the file names the variable that holds it
  (`${SERVER_KEY}`), and Certo reads it when it reads the file.
- Then Certo makes one small test call to each model it saved, as
  [`certo check`](../reference/commands.md#certo-check) does.
- `/model` lists the file's models and switches between them, each with
  its own key and address.
- `/setup` runs it again at any time, to add a model. The file's other
  models stay.
- Ctrl-C leaves the setup, and nothing is written. Until a model is set,
  a message gets `No model is set up yet, so no task can run. /setup
  chooses one.`
- If your shell exports `CERTO_LLM_MODEL`, that one still comes first,
  and the setup says so.
- The session never reads the folder's `.env`: it is your project's, not
  Certo's ([why](../reference/configuration.md#the-interactive-session-doesnt-read-the-folders-env)).
- `certo "task"` in a terminal offers the same setup (`Set one up now?`)
  instead of stopping with "CERTO_LLM_MODEL is required". A script, a
  pipe and `--json` still get the error.

The setup doesn't create the folder with sample tasks, and doesn't set
up ladders or automatic model choice:
[`certo init`](../reference/commands.md#certo-init) and
[`certo init models`](../reference/commands.md#certo-init-models) do.

## Why the agent doesn't ask by default

The agent is told that nobody is available to answer questions, so it
should decide for itself and keep working until the task is done. This is
on purpose: the tool Certo is built on can't tell a question from a final
answer. Without this rule, an agent that stops to ask "should I use SQLite
or Postgres?" would look exactly like an agent that finished.

## Interactive mode: answer the agent

Set `CERTO_INTERACTIVE=yes` in your settings, then run the task:

```bash
certo "Scaffold a FastAPI service" --project my-api
```

In a terminal, the `--interactive` flag opens the
[interactive session](#the-interactive-session) instead, where your next
message continues the task. Without a terminal, or with `--json`,
`--interactive` is the same as `CERTO_INTERACTIVE=yes`.

- The agent may stop and ask instead of guessing.
- When it stops, Certo shows its last message and asks you:

  ```text
  Your reply (Enter to finish the task):
  ```

  Type an answer to continue the same conversation, or press Enter to
  accept the work as done.
- You can go back and forth as many times as you want.
- In milestone mode, only the last milestone asks this. Every other
  milestone asks once, after its checks: go on, add a note for the next
  milestone, or stop ([Run in milestones](run-in-milestones.md#run-it)).
- At any of Certo's questions, an answer starting with `?` is a question
  for [`certo ask`](../reference/commands.md#certo-ask): Certo answers it
  from its docs and asks again.
- Time spent waiting for you doesn't count against the task's time budget.

**Only the agent's part of the task is interactive.** After you press Enter,
Certo's own checks run as usual: if a test fails, Certo sends the failure
back to the agent and lets it retry with no further questions to you.

With `--auto-model` too, Certo also shows the ranked model list and lets
you pick one. See [Pick models automatically](pick-models-automatically.md).

## Confirm mode: approve every action

Set this in your settings (there is no command-line flag):

```bash
CERTO_CONFIRM_MODE=always
```

Before every action, such as a terminal command or a file edit, Certo
shows it and waits:

```text
--- Confirmation required (CERTO_CONFIRM_MODE=always) ---
  terminal: command='rm -rf build/' is_input=False timeout=None reset=False kind='TerminalAction'
Approve? [y/N]
```

- Only `y` or `yes` approves. Anything else, including just Enter, rejects
  the action. The agent sees the rejection and can try something else.
- Approving lets exactly that one action run. The agent asks again before
  the next one.

Confirm mode is slow for long tasks, but useful when you try a new model,
a new skill, or a task on an important folder.

## In server mode

The server has no terminal to ask you, so:

- `CERTO_INTERACTIVE=yes` only removes the "work alone" rule. Nobody can
  answer, so tasks may end less complete. Leave it at `no` for
  `certo-server`.
- With `CERTO_CONFIRM_MODE=always`, the first action is rejected and the
  task stops with the verdict `confirmation_required`. Leave it at `never`
  for `certo-server`.

## Related

- [Safety](../concepts/safety.md)
- [Commands](../reference/commands.md#certo)
