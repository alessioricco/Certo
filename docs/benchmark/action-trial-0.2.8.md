# The GitHub Action's first live trial, Certo 0.2.8

The first run of [the GitHub Action](../guides/github-action.md) on a
real repository: a small private test repository, four issues, each
labelled `certo`, to see the four ways a run can end. The model was a
local one, so the trial cost nothing.

## The setup

- **Certo:** 0.2.8 from the repository (unreleased), installed by the
  Action from `main` (`certo-version: git+https://github.com/alessioricco/certo@main`).
  Commit `aedcf93` for cases 1 to 3 and the first try of case 4;
  `35f38b1`, with the fix below, for the second try of case 4.
- **Runner:** a self-hosted GitHub Actions runner on Linux ARM64 (a DGX
  Spark, 128 GB), git 2.43.0, started in the foreground for the trial.
- **Model:** Qwen4 35B-A3B served by Basalt, an OpenAI-compatible
  server on the same machine (`hosted_vllm/qwen4`, `base-url:
  http://localhost:8001/v1`). No API key.
- **Time budget:** 20 minutes per run (`max-minutes`), 1 minute for
  case 2. The Action's `max-cost` doesn't apply: a local model costs
  nothing.
- **The project:** [`textkit`](action-trial-0.2.8/starter/), one
  `slugify` function and three pytest tests.
- **The workflow:** [certo.yml](action-trial-0.2.8/certo.yml), in the
  test repository's `.github/workflows/`. The runner's label is renamed
  here.
- **When:** 2026-12-28, 19:43 to 20:06 UTC.

## The issues

1. **Add a word_count function.** "Add `word_count(text: str) -> int`
   to `textkit.py`. It returns the number of words in the text, where a
   word is a run of characters that are not whitespace. An empty string
   or whitespace only gives 0. Add tests for it in
   `tests/test_textkit.py`."
2. **Add a small command-line tool.** "Add a `textkit` command-line
   tool (an entry point in `pyproject.toml`) with three subcommands:
   `slug TEXT` prints `slugify(TEXT)`; `count FILE` prints the word
   count of a file; `stats FILE` prints lines, words, characters and
   the 5 most common words with their counts, one per line, sorted by
   count then alphabetically. Add a `textkit.stats(text)` function
   behind it that returns these numbers as a dictionary. Errors (a
   missing file, an unknown subcommand) print a one-line message to
   stderr and exit 1. Add tests for every subcommand and for the
   errors." Run with a 1-minute budget, to get work that isn't
   verified.
3. **Make slugs lower case and join words with dashes.**
   "`slugify("Hello World")` should return `hello-world`: lower case,
   words joined by single dashes, no punctuation." `slugify` already
   does this.
4. **The label added again to issue 1**, to see the same pull request
   updated.

## Results

| Case | Expected | Verdict | Certo's time | Job time | What the Action did |
|---|---|---|---|---|---|
| 1. `word_count` | a pull request | `verified` | 22s | 59s | Opened a pull request that closes the issue |
| 2. Command-line tool, 1 minute | a draft | `stuck` | 1m 02s | 1m 22s | Opened a draft that doesn't close the issue |
| 3. Already done | only a comment | `verified` | 32s | 1m 53s | Opened a pull request |
| 4. Label again, first try | the same pull request, updated | `verified` | 17s | 34s | Pushed to the same branch, then failed to update the description; no comment |
| 4. Label again, after the fix | the same pull request, updated | `verified` | 2m 42s | 3m 07s | Pushed to the same branch, updated the description, commented |

Cost: $0 for every run. Each run also left a comment on its issue with
the verdict and a link, except the first try of case 4.

## What it shows

- **An issue became a verified pull request in under a minute.** In
  case 1 the agent wrote `word_count` as `len(text.split())` and three
  tests (punctuation, several kinds of whitespace, an empty string,
  whitespace only). The pull request lists the checks, notes that the
  agent changed a test file the checks rely on, and only the run's own
  files were committed: no `.venv`, no `.certo/`.
- **Work that isn't verified became a draft**, marked "Not verified",
  with the output of the failing check. But the verdict was `stuck`,
  not a budget stop: the agent finished in about 50 seconds, a check
  failed, and the budget cut the model's reply during the fix attempt.
  The cut-off call ended in a read timeout, which put the conversation
  in an error state.
- **The failing check in case 2 was Certo's, not the agent's.** Certo
  ran the module as a script with no arguments. The agent's tool
  printed its usage and exited 1, which a command-line tool may do, and
  the check counted it as a failure.
- **An issue that was already done still got a pull request.** The
  agent rightly left `slugify` alone, but it added sections to the
  README, and an editable install the agent ran left a
  `textkit.egg-info/` folder. Both counted as changes. The agent added
  README sections in all three runs, unasked; the egg-info files were
  also committed in case 2.
- **A second label updates the same branch,** after a fix. The first
  try pushed the new commit but failed on `gh pr edit`: on the runner's
  `gh`, that command also asks GitHub about Projects (classic), which
  GitHub has removed, and exits with an error. The Action now sets the
  description through the REST API, and when opening or updating the
  pull request fails, the issue still gets a comment. The second try
  took longer (2m 42s against 17s); that wasn't looked into.

## What wasn't tried

- A repository with its own CI. A pull request opened with the
  Action's default token starts no other workflow, so the project's CI
  doesn't run on it by itself; this repository had none, so the trial
  doesn't show it.
- A cloud model, and GitHub's own hosted runners.
- An issue written by someone without write access, and `--escalate`.

## What changed after it

Fixed in the trial: the pull request update through the REST API, and
the comment when publishing fails. Still open, each in `TODO.md`: the
budget stop shown as `stuck`, the no-argument script check, build
folders such as `*.egg-info` counted as changes, and README sections
nobody asked for.
