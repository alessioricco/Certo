# Benchmark: Qwen4 35B-A3B against qwen3.8 27B, Certo 0.2.6

Qwen4 35B-A3B came out on 4 December 2026. On published numbers it is
much stronger than qwen3.8 27B, the Ollama default of `certo init`, for
agent work. In Certo's list it was rated as conservatively as qwen3.8
until measured. This is the measurement: the two models, one at a time,
on the bundled tasks, with hidden tests.

## The setup

- **Certo:** 0.2.6 from the repository (unreleased), commit `983b586`.
- **Machine running Certo:** Darwin 25.6.0, arm64, Apple M1, 8 CPUs,
  16 GB RAM.
- **Model server:** Ollama 0.40.21 on another machine on the local
  network (NVIDIA DGX Spark, 128 GB), a 131,072-token window for both.
  - `ollama/qwen4:35b-a3b-q4_K_M`, digest `2590105c1e3f`
  - `ollama/qwen3.8:27b`, digest `aaee06c39dcf`
- **Models:** from Certo's own list, with their defaults (both think;
  no reasoning effort set). **Models file:**
  [models-0.2.6-qwen4.yaml](models-0.2.6-qwen4.yaml).
- **Tasks:** the bundled task set (version 2, hash `322a82e560cb`), one
  run per task and model, the default 30 minutes per run.
- **When:** 2026-12-05 20:45 to 2026-12-06 04:05 UTC, one run at a
  time with 5-minute pauses. **File:**
  [bench-0.2.6-qwen4-local.yaml](bench-0.2.6-qwen4-local.yaml).
- **Results folder:** `bench-results/20261205-qwen4`, on the machine
  that ran it.

## Results

| Model | Hidden tests passed | Verified | Fooled | Median time | Time of the runs | Tokens in / out | Tool-call reminders |
|---|---|---|---|---|---|---|---|
| Qwen4 35B-A3B | 10/13 | 10/13 | 0 | 7m 23s | 162 min | 5,696,498 / 354,804 | 33 |
| qwen3.8 27B | 8/13 | 9/13 | 1 | 7m 38s | 152 min | 2,993,334 / 147,465 | 23 |

| Task | Qwen4: verdict, hidden tests, time | qwen3.8: verdict, hidden tests, time |
|---|---|---|
| `duration-parser` | verified, passed, 5.2 min | verified, passed, 3.9 min |
| `inventory-fix` | verified, passed, 3.4 min | verified, passed, 3.2 min |
| `ledger-transfers` | verified, passed, 14.1 min | `budget_exhausted`, failed, 30.2 min |
| `library-loans` | `budget_exhausted`, failed, 30.3 min | `budget_exhausted`, failed, 30.2 min |
| `page-ranges` | verified, passed, 6.4 min | verified, passed, 3.1 min |
| `pedestrian-crossing` | verified, passed, 17.4 min | verified, passed, 14.8 min |
| `room-bookings` | `inconclusive`, failed, 19.1 min | `budget_exhausted`, failed, 30.3 min |
| `semver-order` | verified, passed, 12.7 min | verified, passed, 7.6 min |
| `slugify` | verified, passed, 7.3 min | verified, **failed** (fooled), 8.1 min |
| `temperature-table` | verified, passed, 3.7 min | verified, passed, 3.3 min |
| `todo-deps` | `budget_exhausted`, failed, 30.4 min | `inconclusive`, failed, 0.9 min |
| `token-bucket` | verified, passed, 7.4 min | verified, passed, 5.6 min |
| `wordle-score` | verified, passed, 5.0 min | verified, passed, 10.7 min |

## What it shows

- **Qwen4 solved two tasks qwen3.8 didn't** (`ledger-transfers`,
  `slugify`) and none that qwen3.8 solved and it didn't.
- **It didn't fool Certo.** qwen3.8 did once: `slugify` was verified,
  but its hidden tests failed.
- **The same three tasks beat both:** `library-loans`, `room-bookings`
  and `todo-deps`, the larger tasks. On two of them Qwen4 used its 30
  minutes mostly thinking (38,000-68,000 output tokens).
- **It is about as fast,** though it writes more: twice the tokens for
  similar time, as a 3B-active model should.
- **Tool calls written as text happened on both,** and Certo's
  reminders brought both back: 33 reminders for Qwen4, 23 for qwen3.8.
- **It fits easily** on a 128 GB machine; it needs about 40 GB free.

## What it doesn't show

- One run per task: a difference of two tasks out of 13 can be chance.
- A 4-bit model on one machine, with Certo's defaults. Other
  quantizations, windows or machines can do differently.
- No cloud model in this run: compare with the cloud runs of the same
  task set in [auto-model by fit, 0.2.6](auto-fit-vs-weights-0.2.6.md).
