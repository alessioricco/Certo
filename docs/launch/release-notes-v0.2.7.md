# Certo v0.2.7

Not released yet.

- **No setup before the first task.** `cd` into a project and type
  `certo`: with no model set up yet, the session asks which one to use,
  offering first what the computer already has (a provider key exported
  in your shell, an Ollama server with a model), saves it for every
  folder, tests it, and waits for your task. `/setup` changes it later,
  and `certo "task"` in a terminal offers the same instead of stopping
  with "CERTO_LLM_MODEL is required". A key typed in the session is
  hidden and never kept in the transcript or the history.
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
