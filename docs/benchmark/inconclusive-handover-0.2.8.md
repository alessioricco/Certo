# Benchmark: work nothing could check goes to the next model, Certo 0.2.8

With `--auto-model`, a run whose checks found nothing to check ends
`inconclusive`. Since 0.2.8, if the model changed files and there is a
next model and time left, Certo hands the task to that model, asks it to
add tests with the project's own test runner, and checks again.

In the [fit run with Qwen4](auto-fit-qwen4-0.2.8.md), `room-bookings`
ended `inconclusive` on Qwen4 (it wrote no tests). This run repeats that
task 3 times to see the hand-over live. It is also the first run with
the step limit for local models (150 steps, `CERTO_MAX_ITERATIONS_LOCAL`).

## The setup

- **Certo:** 0.2.8 from the repository (unreleased), commit `af935d7`.
- **Machine running Certo:** Darwin 25.6.0, arm64, Apple M1, 8 CPUs,
  16 GB RAM.
- **Task:** `room-bookings` from the bundled task set (version 2, hash
  `322a82e560cb`), 3 runs, one at a time, with 5-minute pauses.
- **Models and ratings:** the same as the fit run:
  [models-0.2.8-fit.yaml](models-0.2.8-fit.yaml) and
  [models_list-0.2.8-fit.yaml](models_list-0.2.8-fit.yaml).
- **Local model:** `ollama/qwen4:35b-a3b-q4_K_M` on Ollama 0.40.21 on
  another machine (a 131,072-token window, model digest
  `2590105c1e3f`).
- **Profiles:** Certo's own task profiles; the task is `default`
  (needs code 3). 30 minutes per task.
- **When:** 2026-12-14, 21:42 to 22:35 UTC.
- **File:** [bench-0.2.8-inconclusive-handover.yaml](bench-0.2.8-inconclusive-handover.yaml).
- **Results folder:** `bench-results/20261214-214159`, on the machine
  that ran it.

The OpenAI key had expired that evening, so every call to GPT-6 Luna
failed at once (`401 expired_secret_key`) and Certo moved on to Claude
Haiku 5.5, the next model. That is the API-failure hand-over, working
as built; it changed which model finished each run.

## Results

| Run | Models | Why the task moved on | Verdict | Hidden tests | Time | Cost |
|---|---|---|---|---|---|---|
| r1 | Qwen4 → Luna → Haiku | Qwen4 used its half of the time; Luna's key had expired | verified | passed | 16m 43s | $0.029 |
| r2 | Qwen4 → Luna → Haiku | the same | verified | passed | 17m 46s | $0.034 |
| r3 | Qwen4 → Luna → Haiku | **nothing could check Qwen4's work**; Luna's key had expired | verified | passed | 8m 43s | $0.033 |

3 of 3 verified and passing the hidden tests, fooled 0, $0.096 in all.

## The hand-over in run 3

Qwen4 finished after 6.5 minutes with the app written and no tests.
`npm test` ran no tests, so the run was `inconclusive`. Certo wrote in
`MODEL_DECISIONS.md`:

```
## escalation_inconclusive — 2026-12-14T22:33:13

Reason: nothing could check qwen4-35b-local's work (inconclusive); the next model takes over the task.
```

Luna failed on its key, and Haiku got the message Certo sends with the
hand-over:

```
Automated verification ran the project's checks after the previous model
finished, and nothing could check the work (npm test ran no tests: none were
found, or every one was skipped). You take over the task from here: the files
are as it left them. Finish what the task asks, and add tests for it with the
project's own test runner, so the work can be checked. Run them before you
finish.
```

Haiku wrote 39 tests (`test/server.test.js` starts the app and checks
every endpoint; `test/ui.test.js` checks the page), and fixed what
Qwen4 had left wrong: `freeSlots` returned the busy periods instead of
the free ones, the overlap check caught only a booking that starts
inside another, and `server.js` didn't listen when run directly. All 39
passed, the run ended `verified`, and the hidden tests passed.

Before 0.2.8, this run would have ended `inconclusive` with Qwen4's
work, those three bugs included.

## Steps

No run reached the step limit. In runs 1 and 2 Qwen4 was still working
when its half of the time ran out; in run 3 it stopped by itself.

## Found along the way

Certo's `run_tests` tool, the one the agent calls, runs `npm run build`
on every Node project, even one with a `test` script and no `build`
script. In run 3 it answered Haiku with `npm error Missing script:
"build"`, and Haiku ran `npm test` itself. Certo's own check after the
run reads the project's scripts and ran `npm test`, so the verdict was
right. Fixed after this run: the tool now runs what Certo's own check
runs.

## What this shows, and what it doesn't

- The `inconclusive` hand-over fired live, once in 3 runs, and the next
  model turned unchecked work into checked, correct work.
- Qwen4 doesn't leave `room-bookings` without tests every time: twice it
  was still working at half time.
- One firing is not a rate. Whether the hand-over pays across the task
  set shows only in the next full fit run.
