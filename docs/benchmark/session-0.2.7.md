# Record: the interactive session from an empty setup, 0.2.7

0.2.7 lets `certo`, typed in a project folder, set up its own model and
take tasks at once ([The interactive session](../guides/interactive-mode.md#the-interactive-session)).
These are the first real runs of that path: single runs, to show that it
works, not a measurement.

## The setup

- **Date:** 2026-12-08 and 2026-12-09.
- **Certo:** 0.2.7 (unreleased), from the repository, during the work
  that ended at commit `a1e5c42`.
- **Machine:** macOS (Apple M1). The session ran in a pseudo-terminal of
  110 columns by 40 rows, driven by a script that types the keys.
- **Settings:** a new, empty settings folder (`XDG_CONFIG_HOME`), so
  Certo had no model; `ANTHROPIC_API_KEY` exported; no Ollama server on
  the machine. `CERTO_MAX_TASK_COST=0.30`.
- **Folder:** a new, empty folder after `git init`.

## What happened

| Step | Typed | Result | Time | Cost |
|---|---|---|---|---|
| Setup in the session | `certo`, then 4 answers (another provider, Anthropic, `claude-haiku-5-5`, use the exported key) | Saved, test call ok, `Ready.` | under a minute | one test call |
| A task | "Write greet.py with a function greet(name) that returns Hello, NAME! and a pytest test for it" | `verified` | 30.6s | $0.0058 |
| A question, before the change below | "what does greet return for an empty name?" | Certo asked the agent to change a file; `unchanged` | 16.5s | $0.0023 |
| The same question, after it | the same | `unchanged` at once | 9.9s | $0.0029 |
| A follow-up | "add a docstring to greet in @gre" | `verified` | 11.7s | $0.0017 |
| Another task, then `/diff` | "rename the parameter of greet to who, in greet.py only" | `verified`; `/diff`: `greet.py`, 2 lines added, 2 removed | 25.1s | $0.0035 |
| `certo "task"` with no model | "Create hi.txt containing the word hi", Enter twice | setup offered, `anthropic/claude-sonnet-5-5` saved and tested, then the task ran: `inconclusive` (a text file, nothing to check) | 9.7s | $0.0577 |

All on `anthropic/claude-haiku-5-5`, default effort, except the last
row.

## What the runs showed

- **The setup works from nothing.** The exported key was found and
  offered first; the settings file names the variable and holds no key.
- **A question was pressed to become a change.** Before the change, the
  first message of a session that changed no file got Certo's follow-up
  ("If the task needs changes, make them now"), and the agent went to
  check the README before giving up. Now the verdict is `unchanged`
  with no follow-up. The two runs differ by 6.6s; the costs (cached
  tokens differ) say nothing either way.
- **A fault in the screen.** In one run a redraw failed with "list
  index out of range" and the terminal showed "Press ENTER to continue"
  in the middle of the session: a line printed by a command's thread
  between two reads of the transcript. Fixed in the same release; the
  runs after the fix showed none.
- **`/diff` went back too far at first.** It compared with the last
  checkpoint named "before the agent", which a run starting on unchanged
  files doesn't take. It now uses the checkpoint the session's own last
  task started at (the row above is from after that fix).
- **A question still costs a short agent run**, about 10 seconds here,
  because the agent gets its usual instructions. A lighter way to ask is
  in `TODO.md`.

## Limits of this record

One machine, one cloud model, single runs. No local model, no Windows,
no `--escalate` or `--auto-model` in the session. Keys were sent by a
script, not typed by a person.
