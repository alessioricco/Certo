# Certo v0.2.8

Certo now works from GitHub: label an issue `certo`, and it comes back
as a pull request with Certo's verdict and the checks it ran, a draft
when the work isn't verified. Local models get more room too: 150 steps
a run, and Qwen4 as the example local model, which on a fast server
verified all 13 benchmark tasks in 41 minutes.

- **A GitHub Action: from an issue to a pull request.** Add the label
  `certo` to an issue, and the Action runs Certo on it in CI. Verified
  work becomes a pull request that closes the issue, with the verdict,
  the checks, the model, the time and the cost in its description;
  other work that changed files becomes a draft pull request with the
  failing checks; the issue gets a comment either way. The agent never
  sees a GitHub token or the model's key. Copy
  `examples/certo-workflow.yml.example`, set a model and a key, and add
  the label ([the guide](../guides/github-action.md)). Tried once on a
  test repository with a local model ([the record](../benchmark/action-trial-0.2.8.md)).
- **`--api-key-file PATH`**: as `--api-key`, but the key comes from a
  file that Certo deletes before the agent starts, so the agent's shell
  can't read it from the environment or the command line. The GitHub
  Action uses it.
- **Ask about your project without starting a task.** In the
  interactive session, `/explain QUESTION` answers from the project's
  files: the agent can only list, search and read them, with no
  terminal and no editor, so nothing changes, no checks run and there
  is no verdict. On Haiku a question about a small project took 14
  seconds and $0.0012; the same question sent as a task ran 12 minutes,
  cost $0.023 and changed three files
  ([the record](../benchmark/explain-0.2.8.md)). `certo explain` does the same from
  the command line. To ask about Certo itself, `?` and `/ask` work as
  before.
- **Qwen4 35B-A3B is the example local model** in the docs and the
  example files, in place of qwen3.8 27B. With it as the local model,
  `--auto-model` by fit verified 12 of the 13 benchmark tasks for $0.31,
  where the weights rule took $1.53 for 13; it was never fooled, and a
  model that used half of the time handed the task over, then verified
  ([the record](../benchmark/auto-fit-qwen4-0.2.8.md)).
- **`--auto-model` hands over work nothing could check.** When a model
  changed files but its work ends `inconclusive` (for example, it wrote
  no tests), the next model takes over and is asked to finish the task
  and add tests. Before, the task stayed on that model; in the benchmark
  above, that was the one task Qwen4 failed. A model that changed no
  file keeps the verdict. Seen live once in 3 runs of that task: Haiku
  added 39 tests, fixed three bugs Qwen4 had left, and the run ended
  `verified` ([the record](../benchmark/inconclusive-handover-0.2.8.md)).
- **A local model gets 150 steps per run**, where a cloud model keeps
  50: it takes more, smaller steps, and they cost nothing. Set it with
  `CERTO_MAX_ITERATIONS_LOCAL`; `--max-steps N` sets the limit for any
  model, as before. The time budget still ends a run that is too slow.
  Benchmark results for local models from earlier versions ran with 50.

## Measured

- **The same local model on a faster server.** Qwen4 35B-A3B served by
  Basalt, an OpenAI-compatible server (in Certo as `hosted_vllm/...`),
  against Ollama, on the 13 benchmark tasks: 41 minutes against 162,
  12 of 13 hidden passes against 11, no tool calls written as text
  against 36, both $0. Basalt fooled Certo once
  ([the record](../benchmark/basalt-vs-ollama-0.2.8.md)).

## Fixed

- **Python build folders (`*.egg-info`, `.eggs`)** were listed in
  "Files changed" when the agent ran `pip install -e .`, so a run that
  changed no code didn't count as unchanged, and the GitHub Action
  committed them. They are now left out, as environments and caches
  are. Found in the GitHub Action's trial.
- **A command-line tool that needs arguments** failed Certo's check
  that runs each Python program with no arguments when it printed its
  usage line and exited 1, as many hand-written tools do; only exit 2
  (argparse, click) passed. Exit 1 with a `usage:` line now passes too,
  unless the output has a Python traceback. Found in the GitHub Action's
  trial, where the failed check sent the agent after correct code.
- **A time budget that ran out during a fix attempt** gave `stuck`: the
  budget cut the model's reply, and the run ended in an error state. It
  now gives `budget_exhausted`, after one more run of the checks, as when
  the budget runs out during the first run; work that passes them is
  `verified`. Found in the GitHub Action's trial.
- **The agent's `run_tests` tool on a Node project** ran `npm run build`
  every time, so a project with only a `test` script got `Missing
  script: "build"`. It now runs what Certo's own check runs: `npm run
  build` when there is a build script, otherwise `npm test`, and it
  says when `npm test` ran no tests. Certo's verdict was right before
  too; only the agent's view was wrong.
- **No "Cost calculation failed" warning for a self-hosted model.** A
  local model LiteLLM has no price for (for example `hosted_vllm/...`
  on an OpenAI-compatible server) printed this warning on every call.
  Certo counts such a model as $0, so the warning is now hidden for it.
  A cloud model with no known price still shows it.
- **A ladder rung skipped for a missing key now says so.** When a
  model's key in `models.yaml` is `${NAME}` and `NAME` isn't set,
  `certo check` said the rung's model "has 'activated: false'", which
  you never wrote. It now says `needs ${NAME}, which isn't set`.
- **A Java project with no tests is no longer `verified`.** `mvn test`
  and `gradle test` succeed when there are no tests, so Certo said
  `verified`. It now reads Maven's `No tests to run.` and test counts,
  and Gradle's `NO-SOURCE`, and says `inconclusive`, as it already did
  for Node, Go and Rust. Checked with real Maven and Gradle
  ([#32](https://github.com/alessioricco/certo/issues/32)).
- **Security fixes in the packages Certo uses.** LiteLLM, filelock and
  pypdf (which come with the OpenHands SDK) are updated in Certo's
  lock file to versions with published security fixes. Certo's own
  version ranges already allowed them, so a fresh `pip install certo`
  or `uv tool install certo` gets them too. An existing install gets
  them with `uv tool upgrade certo`.
