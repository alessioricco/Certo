# Benchmark: the scratch folder, Certo 0.2.6

From 0.2.5, in runs that save their state, the agent is told to keep
its logs and throwaway scripts in `.certo/scratch/`, a folder Certo
makes. The idea came from a user's milestone project that ended with 38
stray log files at its top. It shipped without its own measurement
([release check 0.2.5](release-check-0.2.5.md)). This benchmark checks
two things: that the instruction does no harm, and that it leaves fewer
files at the top of the project.

## The setup

- **Certo:** 0.2.6 from the repository (unreleased), commit `b4c125b`.
- **Machine running Certo:** Darwin 25.6.0, arm64, Apple M1, 8 CPUs,
  16 GB RAM.
- **Tasks:** `app-tasks/expenses` and `app-tasks/job-runner` (task set
  apps-3), in milestones.
- **Arms:** the same model told to use the scratch folder
  (`scratch_folder: true`) and not told (`scratch_folder: false`).
- **Cloud:** `anthropic/claude-haiku-5-5`, 15 minutes per milestone,
  both tasks, 3 runs per arm, three at a time, on 2026-12-05 from 00:54
  UTC. **File:**
  [bench-0.2.6-scratch-folder-cloud.yaml](bench-0.2.6-scratch-folder-cloud.yaml).
- **Local:** `ollama/qwen3.8:27b` on Ollama 0.40.15 on another machine
  (a 131,072-token window, model digest `aaee06c39dcf`), 20 minutes per
  milestone, `expenses` only, 2 runs per arm, one at a time with
  10-minute pauses, on 2026-12-05 from 00:56 to 03:10 UTC. **File:**
  [bench-0.2.6-scratch-folder-local.yaml](bench-0.2.6-scratch-folder-local.yaml).
- **Results folders:** `bench-results/20261205-scratch-folder-cloud` and
  `bench-results/20261205-scratch-folder-local`, on the machine that ran
  them.

## Results

| Arm | Verified | Hidden tests passed | Median time | All runs | Tokens in / out | Cost |
|---|---|---|---|---|---|---|
| Haiku, scratch folder | 6/6 | 6/6 | 13.2 min | 80 min | 7,143,467 / 255,259 | $0.2750 |
| Haiku, no scratch folder | 6/6 | 6/6 | 13.5 min | 82 min | 6,975,840 / 244,097 | $0.2671 |
| qwen3.8, scratch folder | 1/2 | 1/2 | 24.7 min | 49 min | 1,578,357 / 72,033 | $0 |
| qwen3.8, no scratch folder | 2/2 | 2/2 | 27.0 min | 54 min | 2,221,340 / 77,970 | $0 |

What each run left in its project, apart from the task's own starting
files, environments and caches:

| Arm | New at the top of the project | In `.certo/scratch/` |
|---|---|---|
| Haiku, scratch folder | the program, its tests, `README.md`, `pytest.ini`; in some runs `requirements-dev.txt` or `jobs.egg-info` | nothing (the folder was there, empty) |
| Haiku, no scratch folder | the same kinds of file; in one run `requirements.txt` | no folder |
| qwen3.8, scratch folder | `ledger.py`, `tests`, `README.md`; in one run `conftest.py` | nothing (the folder was there, empty) |
| qwen3.8, no scratch folder | `ledger.py`, `tests`, `README.md` | no folder |

No run in any arm left a log file, an output file or a throwaway script
anywhere in its project.

## What it shows

- **No harm on Haiku.** Both arms passed every run, in the same time
  and at the same cost within a few percent.
- **Nothing to tidy on these tasks.** No run left a stray file with or
  without the instruction, so the benchmark can't show the scratch
  folder leaving fewer files: these two tasks don't make an agent write
  logs. The folder was never used.
- **One qwen3.8 run failed, and not because of the folder.** The second
  run with the instruction ended `unchanged` at milestone 2 after 9.7
  minutes: the model wrote its tool calls as text (4 reminders), the
  known failure of this model
  ([reminders 0.1.26](reminders-0.1.26.md)). With two runs per arm it
  says nothing about the instruction.

## What it doesn't show

Whether the scratch folder helps where stray files do appear. That
needs a task whose work makes the agent save output: a project with a
long-running suite, a browser test run or a server to start, as in the
project the idea came from. Two tasks, one local task with two runs per
arm: small samples.
