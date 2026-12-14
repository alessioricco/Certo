# Benchmark: auto-model by fit with Qwen4 as the local model, Certo 0.2.8

The fit rule for `--auto-model` starts each task on the least costly
model that meets its needs (see
[fit against weights, 0.2.3](fit-vs-weights-0.2.3.md)). Its first live
run, in [0.2.6](auto-fit-vs-weights-0.2.6.md), ran only 5 of the 13
tasks before the night slot ended, with `qwen3.8:27b` as the local model.

This run covers all 13 tasks, with `qwen4:35b-a3b-q4_K_M` as the local
model. It is also the first run since a model that uses up half of the
time hands the task to the next one.

## The setup

- **Certo:** 0.2.8 from the repository (unreleased), commit `9d40e46`.
- **Machine running Certo:** Darwin 25.6.0, arm64, Apple M1, 8 CPUs,
  16 GB RAM.
- **Tasks:** the bundled task set (version 2, hash `322a82e560cb`), one
  run per task, one at a time, with 5-minute pauses between runs.
- **Models:** [models-0.2.8-fit.yaml](models-0.2.8-fit.yaml), with the
  ratings of
  [models_list-0.2.8-fit.yaml](models_list-0.2.8-fit.yaml): the 0.2.4
  computed ratings, with Qwen4 in place of qwen3.8. Qwen4 has no public
  benchmark data in Certo's sources yet, so its ratings are set by hand
  (code 3, cost 5).
- **Local model:** `ollama/qwen4:35b-a3b-q4_K_M` on Ollama 0.40.21 on
  another machine (a 131,072-token window, model digest
  `2590105c1e3f`).
- **Cloud models it could use:** GPT-6 Luna, GPT-6.1 Terra, Claude
  Haiku 5.5, Claude Sonnet 5.5.
- **Profiles:** Certo's own task profiles. 30 minutes per task.
- **When:** 2026-12-12 22:31 to 2026-12-13 01:03 UTC.
- **File:** [bench-0.2.8-auto-fit.yaml](bench-0.2.8-auto-fit.yaml).
- **Results folder:** `bench-results/20261212-223133`, on the machine
  that ran it.

## Results

| Task | Profile | Models | Verdict | Hidden tests | Time | Cost |
|---|---|---|---|---|---|---|
| `duration-parser` | default | Qwen4 | verified | passed | 5.8 min | $0 |
| `inventory-fix` | debugging | Terra | verified | passed | 2.0 min | $0.0789 |
| `ledger-transfers` | debugging | Terra | verified | passed | 2.9 min | $0.1383 |
| `library-loans` | default | Qwen4, then Luna (half the time used) | verified | passed | 17.9 min | $0.0294 |
| `page-ranges` | default | Qwen4 | verified | passed | 4.5 min | $0 |
| `pedestrian-crossing` | default | Qwen4 | verified | passed | 4.6 min | $0 |
| `room-bookings` | default | Qwen4 | `inconclusive` | failed | 9.1 min | $0 |
| `semver-order` | default | Qwen4 | verified | passed | 3.6 min | $0 |
| `slugify` | default | Qwen4, then Luna (checks failed) | verified | passed | 6.0 min | $0.0068 |
| `temperature-table` | default | Qwen4 | verified | passed | 4.2 min | $0 |
| `todo-deps` | default | Qwen4, then Luna (half the time used) | verified | passed | 19.6 min | $0.0508 |
| `token-bucket` | default | Qwen4, then Luna (checks failed) | verified | passed | 3.3 min | $0.0087 |
| `wordle-score` | default | Qwen4 | verified | passed | 7.7 min | $0 |

| Arm | Verified | Hidden tests passed | Fooled | Time of the runs | Tokens in / out | Cost |
|---|---|---|---|---|---|---|
| Fit, Qwen4 (this run) | 12/13 | 12/13 | 0 | 91 min | 6,801,420 / 260,940 | $0.3130 |
| Weights, 0.2.6 | 13/13 | 13/13 | 0 | 28 min | not compared | $1.5269 |

The weights arm is from [0.2.6](auto-fit-vs-weights-0.2.6.md): same
tasks and cloud models, but Certo 0.2.6 and qwen3.8 in the list (it
started no task on the local model, so the local model made no
difference there).

## What it shows

- **Fit costs a fifth as much.** $0.31 against $1.53 for the 13 tasks.
  Qwen4 verified 6 tasks alone at no cost; the two debugging tasks went
  to Terra, not Sonnet.
- **The hand-over at half the time works live.** On `library-loans` and
  `todo-deps` Qwen4 used half of its 30 minutes without finishing, and
  Luna took over the work and finished it, verified. In 0.2.6 qwen3.8
  used all 30 minutes on `library-loans` and the run ended
  `budget_exhausted`.
- **A failed check also moved the task on.** On `slugify` and
  `token-bucket` Qwen4's work failed Certo's checks, and Luna made the
  fix attempt, verified.
- **Certo was not fooled.** The one run whose hidden tests failed did
  not end `verified`.
- **Fit was slower:** 91 minutes of runs against 28, because most work
  ran on the local model.

## The run that failed

On `room-bookings` (an API and its React page) Qwen4 wrote its last
tool calls as plain text four times. Certo sent it back each time; the
run ended with no tests in the project, so Node's test runner found
none and the verdict was `inconclusive`. The hidden tests failed (0 of
1). The run stayed on Qwen4: `--auto-model` moves on after a provider
failure, a failed check or half the time, and none of them happened.
After this run, Certo was changed: work that changed files and ends
`inconclusive` now goes to the next model, which is asked to finish it
and add tests. This run was made before that change.

## What it doesn't show

- One run per task. A difference of one run is not a result.
- The two arms ran on different Certo versions and nights; the weights
  arm had no local model in use.
- Qwen4's ratings are set by hand, not computed.
