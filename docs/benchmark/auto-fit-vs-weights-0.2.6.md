# Benchmark: auto-model by fit against the weights rule, Certo 0.2.6

From 0.2.3, a task profile says what a task needs (`needs:`), and
`--auto-model` starts on the least costly model that meets those needs.
Before that, a profile held weights, and Certo started on the model with
the highest weighted sum of ratings. The two rules were compared on
paper in [fit against weights, 0.2.3](fit-vs-weights-0.2.3.md). This is
the live comparison: the same models, ratings and tasks, once with each
rule.

**The fit arm is not finished.** It ran 5 of its 13 tasks before the
night slot ended. The comparison below is on those 5 tasks, one run
each. It is too small to settle which rule is better.

## The setup

- **Certo:** 0.2.6 from the repository (unreleased), commit `f1f26cd`.
- **Machine running Certo:** Darwin 25.6.0, arm64, Apple M1, 8 CPUs,
  16 GB RAM.
- **Tasks:** the bundled task set (version 2, hash `322a82e560cb`), one
  run per task, one at a time.
- **Models and ratings:** the same for both arms:
  [models-0.2.4-ratings.yaml](models-0.2.4-ratings.yaml) with the
  ratings of
  [models_list-0.2.4-computed.yaml](models_list-0.2.4-computed.yaml).
  The local model is `ollama/qwen3.8:27b` on Ollama 0.40.15 on another
  machine (a 131,072-token window, model digest `aaee06c39dcf`).
- **Weights arm:** the task profiles of Certo 0.2.2
  ([task_profiles-0.2.2-weights.yaml](task_profiles-0.2.2-weights.yaml)),
  on 2026-12-05 from 02:03 to 02:32 UTC. **File:**
  [bench-0.2.6-auto-weights.yaml](bench-0.2.6-auto-weights.yaml).
- **Fit arm:** Certo's own task profiles, on 2026-12-05 from 03:20 to
  04:29 UTC, with 5-minute pauses between runs and no new run after
  04:30. **File:**
  [bench-0.2.6-auto-fit.yaml](bench-0.2.6-auto-fit.yaml).
- **Results folders:** `bench-results/20261205-auto-weights` and
  `bench-results/20261205-auto-fit`, on the machine that ran them.

## Results

The weights arm, all 13 tasks: 13 verified, 13 passed the hidden tests,
28 minutes of runs, $1.5269. It started 11 tasks on GPT-6.1 Terra and
the 2 debugging tasks on Claude Sonnet 5.5.

The 5 tasks both arms ran:

| Task | Profile | Weights: model, verdict, time, cost | Fit: model, verdict, time, cost |
|---|---|---|---|
| `duration-parser` | default | Terra, verified, 1.4 min, $0.0535 | qwen3.8, verified, 5.0 min, $0 |
| `inventory-fix` | debugging | Sonnet, verified, 0.8 min, $0.1444 | Terra, verified, 2.3 min, $0.0780 |
| `ledger-transfers` | debugging | Sonnet, verified, 2.7 min, $0.3851 | Terra, verified, 2.8 min, $0.1711 |
| `library-loans` | default | Terra, verified, 8.0 min, $0.2582 | qwen3.8, `budget_exhausted`, 30.2 min, $0 |
| `page-ranges` | default | Terra, verified, 1.3 min, $0.0523 | qwen3.8, verified, 8.3 min, $0 |

| On these 5 tasks | Verified | Hidden tests passed | Time of the runs | Tokens in / out | Cost |
|---|---|---|---|---|---|
| Weights | 5/5 | 5/5 | 14.2 min | 2,914,813 / 53,567 | $0.8936 |
| Fit | 4/5 | 5/5 | 48.7 min | 2,046,853 / 78,912 | $0.2492 |

No run in either arm passed Certo's checks and failed the hidden tests.

## What it shows

- **Fit starts on cheaper models, as designed.** Tasks with the default
  profile went to the local model, and debugging tasks to Terra, not
  Sonnet. On these 5 tasks the cost was $0.25 against $0.89.
- **The code was as good.** All 5 fit runs passed the hidden tests,
  like the weights runs.
- **One fit run ended without a verdict of verified.** On
  `library-loans` the local model used its whole 30 minutes
  (`budget_exhausted`). Its code passed the hidden tests, but Certo
  could not say so. Terra finished the same task, verified, in 8
  minutes.
- **Fit was slower.** 48.7 minutes of runs against 14.2, because the
  local model is slower. The default profile accepts a slow model;
  whether that is the right default is a question this result raises.

## What it doesn't show

- 8 tasks of the fit arm have no run yet: `pedestrian-crossing`,
  `room-bookings`, `semver-order`, `slugify`, `temperature-table`,
  `todo-deps`, `token-bucket` and `wordle-score`. Two of them
  (`room-bookings`, `todo-deps`) are among the larger tasks, where a
  local model is more likely to run out of time.
- One run per task. A difference of one run is not a result.
- `--auto-model` moves to the next model after a provider failure or a
  failed fix attempt, not when the time runs out, so `library-loans`
  stayed on the local model to the end. No run in either arm moved to
  a second model. (After this benchmark Certo was changed: a model with
  another one after it now hands the task on when it uses up half of
  the time. These runs were made before that.)

The fit rule was run again on all 13 tasks in 0.2.8, with Qwen4 as the
local model and the hand-over at half the time:
[auto-model by fit with Qwen4](auto-fit-qwen4-0.2.8.md).
