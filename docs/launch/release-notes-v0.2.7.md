# Certo v0.2.7

Certo now works like the agent terminals you know: type `certo` in any
project folder and start writing. The first time, it asks which model to
use, right there in the session; no `certo init` first.

- **No setup before the first task.** `cd` into a project and type
  `certo`: with no model set up yet, the session asks which one to use,
  offering first what the computer already has (a provider key exported
  in your shell, an Ollama server with a model), saves it for every
  folder, tests it, and waits for your task. `/setup` changes it later,
  and `certo "task"` in a terminal offers the same instead of stopping
  with "CERTO_LLM_MODEL is required". A key typed in the session is
  hidden and never kept in the transcript or the history.
- **A session that feels like the agent terminals you know.** A new
  header with the model, the folder and its git branch, and how the last
  run here ended; `@` completes a file's path; `!command` runs a shell
  command of yours in the project folder; `/diff` shows what the last
  task changed and `/undo` puts it back; `/check` tests the model;
  Alt+Enter starts a new line; what you typed comes back with the Up key
  in later sessions.
- **A command typed in part works** when only one starts that way
  (`/q`, `/ver`), and the "CERTO_LLM_MODEL is required" error now says
  the shortest way out: type `certo` alone in a terminal.
- **Quieter turns.** After the first run in a folder the banner is one
  line and the note about uncommitted changes isn't repeated. A message
  that changes no file (a question) ends `unchanged` at once: Certo no
  longer presses the agent to edit something when you are there to say
  what you wanted, and such a message isn't sent up an escalation
  ladder.
- **Colors where they help.** The banner, a green `✓ verified`, a red
  failing verdict and a yellow unproven one, on a terminal only; never
  in a pipe or a file, and never with `NO_COLOR` set.
- **Fixed: the session's screen could stop with "list index out of
  range"** and a "Press ENTER to continue" line, when a run printed a
  line at the moment the screen was drawn.
- **Fixed: `certo check` run twice in one process** (the session's
  `/check`) named "environment variable" as the source of settings that
  came from a settings file.
- **Pick a model from your list in the interactive session.** `/model`
  alone lists the models you enabled in `models.yaml`, numbered, with
  where each runs and its price; `/model 2` or `/model NAME` picks one,
  Tab completes the names, and a misspelt name is refused with the
  closest one, so a typo can't start a task on a model you don't have.
- **`--model` takes a name from your `models.yaml`.** `certo "task"
  --model qwen4-35b-local` now runs on the model, server and key that
  entry names. A LiteLLM id (`provider/model`) works as before.

## Choose a model by name

Before, `--model` and `/model` took only a LiteLLM id, with the key and
address of your `.env`: a name from your list failed once the task
started, and `--model ollama/...` went to the Ollama of `.env`, not the
one your list names. Now:

| You give | Certo uses |
|---|---|
| a name enabled in `models.yaml` | that entry: model id, key, address, reasoning effort, timeout |
| a LiteLLM id, with a `/` | that model, with the key and address of your settings (as before) |
| a name that isn't enabled | nothing: it says which model you probably meant |

Without a `models.yaml`, any value is still taken as a model id. See
[Interactive mode](../guides/interactive-mode.md) and
[`--model`](../reference/commands.md#certo).
