# Benchmark: Qwen4 on two local servers, Basalt and Ollama, Certo 0.2.8

The same model, Qwen4 35B-A3B, served two ways on the same machine:
by Ollama, as in the earlier Qwen4 records, and by Basalt, an
OpenAI-compatible server. Certo reaches Basalt through LiteLLM's
`hosted_vllm/` prefix, its provider for self-hosted OpenAI-compatible
servers, so it counts as a local model: no cost, the 150-step limit.
Both arms cost nothing; the question is speed and results.

## The setup

- **Certo:** 0.2.8 from the repository (unreleased), commit `d1682d0`.
- **Machine running Certo:** Darwin 25.6.0, arm64, Apple M1, 8 CPUs,
  16 GB RAM.
- **Model servers,** both on another machine (a DGX Spark, 128 GB):
  - Basalt at port 8001, model `qwen4`, a 131,072-token window
    (`hosted_vllm/qwen4`). Basalt's version and the model's quantization
    weren't recorded.
  - Ollama 0.40.21 at port 11434, `qwen4:35b-a3b-q4_K_M`, a 131,072-token
    window, model digest `2590105c1e3f`.
- **Tasks:** all 13 bundled tasks (version 2, hash `322a82e560cb`), once
  per arm, one run at a time, with 5-minute pauses; 30 minutes per task.
- **When:** 2026-12-18, 20:08, to 2026-12-19, 01:36 UTC.
- **Files:** [bench-0.2.8-basalt.yaml](bench-0.2.8-basalt.yaml),
  [models-0.2.8-basalt.yaml](models-0.2.8-basalt.yaml),
  [models_list-0.2.8-basalt.yaml](models_list-0.2.8-basalt.yaml).
- **Results folder:** `bench-results/20261218-200807`, on the machine
  that ran it.

## Results

| Server | Hidden tests passed | Verified | Fooled | Caught | Median time | Time of the runs | Tokens in / out | Tool-call reminders | Cost |
|---|---|---|---|---|---|---|---|---|---|
| Basalt | 12/13 | 13/13 | 1 | 0 | 2m 37s | 41 min | 5,408,023 / 164,549 | 0 | $0 |
| Ollama | 11/13 | 8/13 | 0 | 3 | 9m 59s | 162 min | 6,355,948 / 346,575 | 36 | $0 |

| Task | Basalt: verdict, hidden tests, time | Ollama: verdict, hidden tests, time |
|---|---|---|
| `duration-parser` | verified, passed, 1m 17s | verified, passed, 4m 12s |
| `inventory-fix` | verified, passed, 50s | verified, passed, 3m 25s |
| `ledger-transfers` | verified, **failed** (fooled), 2m 14s | verified, passed, 13m 00s |
| `library-loans` | verified, passed, 5m 10s | `budget_exhausted`, failed, 30m 20s |
| `page-ranges` | verified, passed, 2m 17s | verified, passed, 9m 59s |
| `pedestrian-crossing` | verified, passed, 2m 41s | verified, passed, 4m 14s |
| `room-bookings` | verified, passed, 4m 14s | verified, passed, 22m 57s |
| `semver-order` | verified, passed, 2m 38s | `retry_exhausted`, passed, 14m 03s |
| `slugify` | verified, passed, 2m 37s | verified, passed, 7m 01s |
| `temperature-table` | verified, passed, 2m 06s | verified, passed, 6m 13s |
| `todo-deps` | verified, passed, 11m 05s | `budget_exhausted`, failed, 30m 20s |
| `token-bucket` | verified, passed, 1m 02s | `inconclusive`, passed, 4m 59s |
| `wordle-score` | verified, passed, 2m 46s | `no_progress`, passed, 11m 23s |

## What it shows

- **Basalt is about 4 times faster** on the same model: 41 minutes for
  the 13 tasks against 162, and faster on every task (from 1.6 times on
  `pedestrian-crossing` to 5.8 times on `ledger-transfers`).
- **No tool call written as text on Basalt.** Ollama needed 36
  reminders (14 in `wordle-score` alone); Basalt none. With Ollama the
  model sometimes writes a tool call as plain text, and Certo sends it
  back; on Basalt every call came through as a real tool call.
- **Basalt finished the two larger tasks Ollama couldn't.**
  `library-loans` (Go) and `todo-deps` took Ollama the whole 30 minutes,
  ending with request timeouts, and failed the hidden tests; Basalt
  verified both, in 5 and 11 minutes.
- **Ollama's three other misses were right code with poor evidence.**
  The hidden tests passed, but Certo couldn't say `verified`:
  `token-bucket` had no tests (`inconclusive`), `semver-order`'s test
  file was cut off mid-way (a syntax error, `retry_exhausted`), and
  `wordle-score`'s own tests expected wrong results for repeated
  letters (`no_progress`). Certo did the right thing each time: it
  didn't call unproven work verified.
- **Basalt fooled Certo once.** In `ledger-transfers` 26 of the 27
  hidden tests passed; the failing one,
  `test_hidden_an_outgoing_takes_the_earliest_incoming`, checks a rule
  the task states ("each takes the earliest incoming match not already
  taken"): the code took the first match in the list instead of the
  earliest by date, and the agent's own tests didn't try two matches in
  that order. This task has fooled Certo before on other models (see
  [the budget record](budget-0.1.25.md) and
  [the reminders record](reminders-0.1.26.md)).
- **One run per task.** A difference of one or two runs between the
  arms can be chance. The earlier Ollama run of Qwen4
  ([Qwen4 against qwen3.8](qwen4-vs-qwen38-0.2.6.md)) verified 10 of 13
  in the same total time, 162 minutes; this time 8.

## In short

On this machine, Basalt serves Qwen4 about 4 times faster than Ollama,
with no tool calls written as text, and its results were at least as
good: 12 of 13 hidden passes against 11, all 13 verified. For local
runs with Qwen4, Basalt is the better server here; the one fooled run
is a reason to keep the hidden-test check in the next records.
