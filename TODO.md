# TODO

Everything still to do, so nothing is forgotten. One entry per item: what,
why, and when it counts as done. Where Certo is going, and why these
items, is in `ROADMAP.md`; why past choices were made is in `DECISIONS.md`.

> **Maintenance note:** add an item the moment it is found (a bug, a
> deferred step, an idea). When it is done, delete it in the same change,
> and record the decision in `DECISIONS.md` if it was a non-obvious one.
> Git history and the release notes keep what was done. See `CLAUDE.md`.

Sections follow the themes in `ROADMAP.md`. Inside each section, the
first item is the suggested next one.

## Before the next release

- **Release 0.2.8.** The work is on main; PyPI still has 0.2.7. Left: the
  final wording of the release notes, and `ROADMAP.md`, which still
  describes 0.2.5 as the current work. The maintainer decides when.

- **A presentation of Certo**: what it is, how it differs from other
  coding agents, and how it works. Left: choose the audience, length and
  language, then make it.

- **The weekly release check: maybe a PyPI job.** `weekly.yml` runs the
  release check on a wheel from main every Monday (first scheduled run
  2026-12-14, passed). Maybe later: a second job that installs the
  released `certo` from PyPI. Only if a break slips past the wheel job.

- **A live run where an open to-do item stays open** (after 0.2.3's
  replay, docs/benchmark/open-items-replay-0.2.3.md, which found no run
  turned `verified`). Seen next on an `--escalate` milestone run: record
  it there. Not blocking the release.
- **A longer time budget from `certo init` for Ollama?** The mazeman
  sample took 41 minutes on `qwen3.8:27b` (2026-10-22), past the default
  30-minute `CERTO_MAX_TASK_SECONDS`; it ended `verified` only because the
  checks now run once after the budget, with no time left for a fix
  attempt. Decide whether init writes a longer budget for Ollama (as it
  does the 1200s call timeout). Measured 2026-10-26
  (`docs/benchmark/budget-0.1.25.md`): 60 minutes solved 2/8 of the
  larger tasks against 3/8 with 30; the only right work the budget
  stopped had no tests. Not shown to help. The Author agreed
  (2026-11-06) that a longer budget can be chosen later: pick the value
  from data. The 3-repeat effort run (`docs/benchmark/effort-0.2.2.md`)
  hit the 30 minutes in 10 of 78 runs on the small bundled tasks; 5 of
  them were `library-loans`, which never passed, and only 1 run that
  hit it had right work.
- **Baselines, when the Author chooses.** `docs/benchmark/baseline-<version>.md`
  (local vs cloud, fooled rate, cost per solved task), run when the
  Author decides; minor releases may skip it (2026-10-23). Also a README
  badge. 0.1.13, 0.1.15, 0.1.18 (local only), 0.1.22 and 0.1.23 (the
  first on task set v2) exist; no badge yet. A `qwen2.5-coder:7b` arm would replace "unmeasured" for the
  small-machine suggestion ([#18](https://github.com/alessioricco/certo/issues/18) asks contributors for local runs).
- **`certo bench` keeps every run's project, and they pile up.** Each
  run copies its project to `<out>/workspaces/<run-id>` (bench.py, after
  grading; environments and caches already left out). Reports, records
  and `--resume` read only `results.csv`, `meta.json` and `runs/`, so
  the copies are ~90% of a results folder: on 2026-12-05 they were
  2.9 of 3.4 GB in `bench-results`, deleted by hand with the Author's
  OK. Proposal: don't keep them by default; a flag (e.g.
  `--keep-projects`, or keep only failed / not-verified runs) for when
  a project must be looked at. Done when a default bench leaves no
  `workspaces/` (or only what was asked for), with docs/reference/commands.md
  and the bench guide updated.
- **Bench tasks that separate cloud models.** Task set v2 separates
  `qwen3.8` from the cloud models (7 of 12 on the four larger tasks,
  against 4 of 4 each) but not the cloud models from each other: all
  three passed 13 of 13 (`docs/benchmark/baseline-0.1.23.md`). Harder
  tasks would. They are also what a cloud ladder needs to show its
  worth: in the 0.1.25 Haiku → Sonnet run Haiku solved all 13, so the
  ladder never climbed (`docs/benchmark/ladder-haiku-sonnet-0.1.25.md`). Contributed tasks in the current format help:
  [#3](https://github.com/alessioricco/certo/issues/3).
- **Escalation after a `failed` rung is unmeasured.** The 0.1.17
  escalation run climbed 10 times, all past a model that did no work.
  A derived ladder (qwen3.8 → Terra → Sonnet) was benched on 2026-11-18
  (`docs/benchmark/ladder-computed-0.2.4.md`): 3 climbs, all after
  qwen3.8 used its 30 minutes. Climbing after a failed verification and
  the handoff of half-done work are still unmeasured as a benchmark; one
  recorded run of a half-done handoff exists
  (`docs/benchmark/escalation-handoff-0.1.23.md`, tests in the folder
  from the start). Needs task set v2. Candidate ladder from the
  0.1.15 local benchmark: `qwen3.8-27b-local` → `gemma4-31b-qat-local` →
  a cloud model (qwen3.8 is about 3× faster; gemma never wrote tool calls
  as text, qwen3.8's only failure mode). Bench it as three arms: each
  model alone, and the ladder.
- **Re-verify the "confident but wrong" fixes live**: #1, #3, #5 and #6
  for Java in `ARCHITECTURE.md` say "not re-verified live" (#2, #4 and #6
  for Go/Rust were, 2026-10-19; #10, 2026-10-31). #1 and #5 are hard to
  trigger on purpose. A climb inside a milestone (`--milestones
  --escalate`) and `--resume` after Ctrl-C were seen live, 2026-10-31.
- **Escalation under Docker has never run against a real container.**
  Verification has, once (`docs/benchmark/docker-run-0.2.6.md`). Open
  for a report: [#34](https://github.com/alessioricco/certo/issues/34).

## 2. Complex tasks

- **`--make-milestones`: what's left** (built in 0.2.4, opt-in and
  experimental; DECISIONS.md "Certo writes the milestones: the task as
  context, the planner's milestones after it"). Left:
  - *Measured once* (`make-milestones-0.2.4.md`, 2026-11-17): no gain
    over hand-written milestones or one go on `expenses`/`spreadsheet`;
    two of six Haiku spreadsheet runs lost (thin acceptance checks).
    Next measure on a task too big for one go (the milestone samples
    with their milestones removed), where splitting should pay. A
    default on only after it shows no loss on either model.
  - *Planner-written acceptance checks:* left out for now (they can be
    wrong, as independent tests can); try them report-only once measured.
  - *Run `star-swarm.md` once* (the sample from a user's milestone task,
    10 milestones) and add it to `milestone-samples-0.2.3.md`.
  Done when the benchmark shows planned milestones no worse than one go
  on both models. Supersedes area (5) of the agent-loop study.
- **Study and improve the agent loop** (the Author's prompt, 2026-11-07,
  "a big activity, not now"; kept as written in
  `docs/history/agent-loop-prompt.md`). Trace the run, verification,
  retry, escalation, checkpoint, independent-test and milestone flows;
  give a prioritized plan; implement one improvement at a time, only
  the one the Author picks. Five areas: (1) undo a fix attempt that
  makes the checks worse (see "Automatic use of checkpoints" below);
  (2) tell legitimate test changes from ones that weaken the evidence
  (see "Changed check files"); (3) fewer misread independent tests,
  maybe a separate writer model (see "Independent tests: the rest");
  (4) bounded smoke checks of the app (an HTTP endpoint, a page that
  renders), within the existing security decisions; (5) Certo proposes
  milestones with acceptance criteria for the user to approve (now its
  item: "`--make-milestones`: what's left"). Sky
  Hopper is the candidate evaluation task. Benchmark on a local and a cloud model before claiming a gain; no live
  calls without the Author's OK. Done item by item.
- **The three milestone samples: the menu?** First runs done
  (`docs/benchmark/milestone-samples-0.2.3.md`): all `verified` on Haiku
  alone, $0.34 to $1.11 and 14 to 47 minutes each. Left: the Author
  judges how they look and play; then decide whether they join the menu
  at the end of `certo init` (with those times) and the benchmark task
  set. A run on a local model is still to try (at night).
- **The milestone samples on other models** (the Author's wish,
  2026-11-07, "not now"). Same three tasks, same way, one model each, to
  compare by eye and by numbers: `gpt-6.1-sol` first (the Author's
  choice; the November 2026 discount is on `gpt-5.6-sol`, but 6.1 Sol is
  cheaper at list price and stronger), then maybe Sonnet 5.5 and qwen3.8
  at night. `examples/compare-models.sh.example` already runs one task per
  model and tabulates verdict, time and cost (a milestone file now runs
  in milestones without the flag). Estimate first: Haiku took $2.28 for
  all three; Sonnet costs 20x per token. Start with `iron-horizon`, the
  cheapest. Done when each model's projects can be opened side by side,
  with a record page.
- **Milestone mode: what's left.** Phase 3 closed on 2026-10-31 (the
  Author): `app-tasks/expenses` (apps-2), qwen3.8 `verified` in 2/3
  runs, 80/80 hidden (`docs/benchmark/expenses-0.1.27.md`). The
  spreadsheet still
  stops at milestone 4 on qwen3.8 (`milestones-60min-0.1.27.md`). Left:
  a climb inside a milestone seen in a benchmark (only one live run,
  `milestones-escalate-0.1.27.md`); with the next `apps-` version, say
  in the spreadsheet task that a chain of 200 cells must work (hidden
  `test_m2_a_long_chain` is stricter than the text). Certo planning the
  milestones itself: its own item above.
- **A harder app task** (`app-tasks`, next `apps-` version). Haiku and
  Sonnet both pass the spreadsheet 111/111 in one go, so it doesn't
  separate cloud models: a task that does would show the ladder climbing
  for a reason and the fooled rate on app-scale work. Done when one
  cloud model fails it in one go and another passes.
- **Independent tests: the rest** (0.1.24: `--independent-tests`, three
  sets by default with a 2-of-3 vote, report only; replay in
  `docs/benchmark/independent-tests-replay-0.1.24.md`). Live Haiku arm
  done 2026-10-25 (`docs/benchmark/independent-tests-live-0.1.24.md`: 1
  of 38 right runs failed, by a wrong test; ~34 s to write per run; cost
  about doubled). The writer's wrong sums are fixed (0.1.25: it writes
  the calculation in the test; `docs/benchmark/writer-arithmetic-0.1.25.md`).
  Left: (1) tests that misread the task still turn up in some runs (0
  to 7 of 65 sets); (2) a fooled run caught live: the writer setting
  (`CERTO_INDEPENDENT_TESTS_MODEL`, 0.2.5) was benched with the derived
  ladder and Haiku writing (`docs/benchmark/ladder-independent-0.2.5.md`:
  13/13, no false alarms, $0.026 per task), but no run was fooled, so
  the `semver-order` catch is still replay-only. 8 more `semver-order`
  runs on qwen3.8 weren't fooled either (`docs/benchmark/semver-independent-0.2.5.md`:
  8/8, 1 wrong set in 24, fooled 1 in 10 runs so far). A second fooled
  run (`todo-deps` on qwen3.8) was caught in a replay, 3 of 3 sets
  (`docs/benchmark/cli-entry-points-0.2.6.md`). Done when a live
  run that fools Certo's checks fails the vote; next try a task qwen3.8
  is fooled on more often, or a replay on saved fooled projects. (A 2-of-3
  failure changes the verdict only with `--independent-tests-strict`,
  0.1.25.) The `qwen3.8` replay
  (2026-10-25) caught 2 of 8 fooled runs with the vote (Haiku: 7 of 8),
  and the Author keeps qwen away from high-effort work, so its own tests
  aren't the answer for local users.
- **Find the best use of local models for coding.** The Author doesn't
  know yet what `qwen3.8` is best at among Certo's coding activities
  (not high-effort ones such as writing independent tests). Look for it
  in the benchmark results before building more local-only features.
- **Changed check files: decide again with new data** (0.1.24 lists
  them after a `verified` run, report only). On 379 saved bench runs
  (2026-10-25, `scripts/count_check_file_changes.py`) no run removed a
  test line or deleted a test, and the 8 fooled runs changed no check
  file, so there is nothing yet to justify a verdict change. Re-run the
  count after each baseline; also give some starters a test to break.
- **Measure escalation's restart mode.** `CERTO_ESCALATION_HANDOFF=restart`
  exists (0.1.25, off by default). Bench two escalate arms that differ only
  in `handoff`, on tasks where the first rung fails (task set v2's larger
  tasks with `qwen3.8` first), then decide whether it becomes a ladder
  option or the default.
- **Measure `CERTO_UNDO_WORSE_FIX`** (0.2.6, off by default: a fix
  attempt that leaves more checks failing is undone and the agent told).
  Built, not benchmarked, and not yet seen in a live run. Bench it as
  two arms (`undo_worse_fix: true` and unset) on a local and a cloud
  model, on tasks with more than one check; count how often it fires.
  It compares by check, not by test: counting failing tests per runner
  would catch more. Done when a record page shows whether it helps;
  then decide the default.

## 3. Languages and verification

- **Run-the-app verification: what's left** (the HTTP start check,
  `CERTO_APP_START`, is in 0.2.6, opt-in). (1) Measure it: a bench arm
  option (`app_start:`) and an app task that serves HTTP, with and
  without the check, local and cloud. One live run so far (2026-12-05,
  gpt-6-luna, a notes API: verified, the agent read `PORT`, $0.0098),
  which shows it works, not that it helps.
  (2) Under `--execution docker`: start the app in the container
  (today `unavailable`). (3) Readiness other than HTTP (a line of
  output, a TCP port) for workers and non-HTTP servers. (4) A start
  command per milestone, and from the task file instead of a setting?
  Only if users ask. (5) Windows: the tests run in CI; a real app there
  is untried. (6) A frontend: build it and load it in a headless
  browser (the SDK ships a browser tool) for a blank page or console
  errors. Done when (1) is recorded.

- **Java: a Maven/Gradle toolchain** in the Docker image and the dev
  environment. Java is detection-only in both today.
- **New ecosystems**, in order: C#/.NET, PHP (Composer), Ruby, Kotlin/
  Android (Gradle), C/C++ (CMake), Swift. Open for contributors: Ruby
  [#19](https://github.com/alessioricco/certo/issues/19), PHP [#20](https://github.com/alessioricco/certo/issues/20), .NET [#21](https://github.com/alessioricco/certo/issues/21), Swift [#22](https://github.com/alessioricco/certo/issues/22).
- **Interactive programs can't be driven** (menus, `SOLVE`-style choices).
  Deliberately not built: no safe general way to guess input. Would need
  the agent to declare an interaction script. Keep as a known gap unless
  a design appears.

## 4. Models and strategies

- **Add MiniMax M4 to Certo's list when LiteLLM prices it.** Released 3
  Dec 2026: `minimax/MiniMax-M4`, $0.80 in / $3.10 out, 1M context;
  Terminal-Bench 4.1 56.1%, AA Intelligence Index 47, non-hallucination
  58.4% (Artificial Analysis). Proposed ratings: reasoning 4, precision
  3, code 5, writing 4, speed 3, cost 3.8. Left out on 2026-12-05 because
  LiteLLM's price list (installed and current) doesn't have it, so its
  runs would show no cost and CERTO_MAX_TASK_COST couldn't stop them;
  `tests/test_model_price_check.py` refuses such an id. Then also make
  it MiniMax's default in `starter/providers.toml` (M3.1 Flash for now).
  Done when the entry is in models_list.yaml and that test passes.

**Model configuration you can trust** (ROADMAP theme 7, the Author's
request 2026-11-14). In this order: B, C, then 5b (5a, a model
drafting the profiles, is `certo models draft-profiles`, 0.2.6). Steps 1
(keys out of `models.yaml`), 2 (`certo models choose`) and A (folder
layers) are done.

- **B. Fit-based auto-model.** A profile says what a task needs
  (`needs: {code: 4}`, minimums per axis, plus `slow_ok`/speed), not
  weights: Certo keeps the models that meet the needs and starts with the
  least costly of them (real price where known, else the `cost` rating;
  tie: the higher on the task's main need); a local model counts as
  cheapest only where slowness is acceptable. The fallback climbs: next
  more capable among those that fit, then above. No model fits: the
  closest, said in `MODEL_DECISIONS.md`. New axes `writing` and `speed`
  in the example list (estimates marked). Profiles with only `weights:`
  keep the old rule. `certo models choose` proposes fit orders. Benchmark
  against the current rule (local + cloud) before release. Done when
  each of the Author's models wins where it fits (Haiku for builds, Luna
  for precise work, Terra for hard bugs, Opus for architecture, qwen for
  patient writing) in `certo check --task`, and the benchmark is no worse.
  *Progress (0.2.3, 2026-11-14):* `needs:`, fit ranking with a climbing
  fallback, `writing`/`speed` (estimated) in the example list, example
  profiles with needs, `certo models choose` proposing fit orders, done.
  The static comparison is in docs/benchmark/fit-vs-weights-0.2.3.md
  (4 of the 5 goals hold; debugging starts on Sol, not Terra, because
  Terra's reasoning 3 is an estimate). 2026-12-05: Terra's reasoning is
  now 4 in Certo's list (AA Index 51), so debugging fits Terra too.
  *Live benchmark:* weights 13/13 verified, $1.53
  (docs/benchmark/auto-fit-vs-weights-0.2.6.md); fit with Qwen4 as the
  local model, all 13 tasks (0.2.8, 2026-12-12,
  docs/benchmark/auto-fit-qwen4-0.2.8.md): 12/13 verified and hidden,
  fooled 0, $0.31, 91 min against 28. The half-time hand-over was seen
  live twice (`library-loans`, `todo-deps`, both then verified on
  Luna). Left: the same fit arm on a cloud-only list (the "no worse"
  check on cloud), and the goals check in `certo check --task`.
- **D. No ratings for the user to keep** (the Author, 2026-11-14:
  "this is annoying"). Users keep a full copy of the model list that
  drifts from Certo's (the Author's copy rated Terra 4/4, the example
  3/3) and misses new axes. (1) Certo's own list and profiles become the
  lowest layer, read from the package, never copied; the user's files
  hold only their exceptions. (2) `certo models update` slims an old
  copy to the user's real edits (fields changed against the base it was
  copied from), so the built-in values take over. (3) Re-rate the
  built-in list once by the rubric, from the benchmark numbers in each
  description; estimates marked. Done when a new user sets up models
  without a `models_list.yaml` and the Author's copy is slimmed.
  *Progress (0.2.3):* (1) and (2) built; (3) checked: every built-in
  `code` follows the rubric (now a test), `reasoning`/`precision` without
  benchmark numbers are marked estimates in the descriptions (Terra's
  3/3 is one) and wait for C's data. Left: the Author slims their copy.
- **C. `certo models refresh`.** Ratings computed from third-party
  data, not hand-written (sources and formulas agreed 2026-11-16, see
  DECISIONS.md). Two separate steps: `refresh` updates the ratings any
  time and touches no project file; `certo models choose` generates the
  ladder and profiles into `certo-models.yaml` when the author decides.
  Parts, in order:
  1. ~~Anchors~~ and 2. ~~`rate()`~~: done (`ratings.py`,
     `DEFAULT_ANCHORS`). Left for refresh: turning own results into
     the observed rating per axis (verified rate → code, fooled rate →
     precision, cost per verified task → cost).
  3. ~~Maintainer script~~: done (`scripts/build_model_data.py`,
     `model_data.py`, `src/certo/data/model_data.json` shipped in the
     package, attached to each GitHub Release by release.yml;
     CONTRIBUTING.md "Refresh the model data"). Was: fetches LMArena's
     dataset, Epoch's ZIP and LiteLLM's prices, maps names through a
     reviewed name→id table (flags every name it can't match), writes
     the data file attached to each release with the attribution lines.
     Every model the sources rate, not only Certo's list, keyed by
     LiteLLM id, with input/output $ per 1M tokens. Start from the
     comparison script of 2026-11-16 (35 of 39 have data; Llama 3 8B,
     qwen3-coder 30B, devstral-small-2, flint 40B have none: marked
     "no data", hand ratings kept).
  4. ~~`certo models refresh`~~: done (computed_ratings.py,
     `ratings.yaml` in the user folder, read as a layer on Certo's
     list). Left: own results for precision (needs a fooled signal
     outside the benchmark) and cost (Certo's task size differs from
     LMArena's); benchmark derived ladders on computed ratings (auto-model
     done: docs/benchmark/ratings-0.2.4.md). (`certo check` now says
     where ratings come from and when the data is old.)
  5. ~~`certo models choose` fingerprint~~: done (`generated:` in
     `certo-models.yaml`, `--replace-edits`).
  Done when a user's table is recomputed from current data for their
  own models with no hand-written rating.
- **5b. Opt-in router mode.** A cheap model the user names reads the
  whole task or milestone (not only titles) with the chosen models,
  their prices and the user's policy, and returns an ordered list with a
  reason each; the fallback walks it as today; if the router fails, the
  rules decide. Recorded in `MODEL_DECISIONS.md`. Off by default (decided
  2026-11-14). Done when a benchmark on a local and a cloud model shows
  it no worse than the rules on score and cost; until then experimental.

- **The example profiles favour free local models** (2026-11-11). With
  `cost` weighted ×3 and local models rated `cost: 5`, the example
  `default` profile ranks qwen3.8-local above gpt-6-luna, and `build`
  puts them within 0.5 points. Fine at night on a local machine, not
  during the day when it is off (a user's milestone project, 2026-11-10). Now that the
  user pins a model per profile (`certo init models --profiles`), check
  whether the example weights should change, or local models be rated
  for cost on another scale. Done when the example profiles are
  re-checked against the benchmark records and the change (or the
  decision not to) is in DECISIONS.md.
- **Benchmark `--auto-model` for the README.** The bench `auto` arm
  exists (0.1.25); a two-task live check picked Sonnet for a `debugging`
  task and Haiku for a `default` one, both verified. Left: a full run of
  an `auto` arm next to its models alone (cloud, or local plus cloud at
  night), so the README can show a number instead of "unmeasured".
  Prepared 2026-12-28, not run: `docs/benchmark/bench-0.2.8-auto-cloud.yaml`
  (auto on the four cloud models, and each alone; 65 runs, about $4.60,
  an hour with `--parallel 3`). Also the "no worse on cloud" check of
  item B. Waits for a working OpenAI key and the Author's OK.
- **Why `qwen3.8` writes tool calls as text in some runs.** The
  reminder doesn't fix it (`docs/benchmark/reminders-0.1.26.md`: one
  real call, then back to text). Open: Ollama's template or parser, or
  the model's build (bench results record the digest from 0.1.26 on).
  Done when the cause is known, or a setting that avoids it is
  measured.
- **Measure the bench strategy `best_of`** (0.2.6: one model, up to N
  attempts from the same files, the first `verified` one kept). Built,
  not benchmarked. Bench it next to a `single` arm of the same model, on
  the tasks `qwen3.8` fails some of the time (task set v2's larger
  tasks), local at night and cloud by day. Done when a record page says
  what the extra attempts solve and cost; then decide whether a run
  mode outside the benchmark is worth building.
- **Per-tier tuning for small models.** Shorter prompts and stricter
  tool-call repair, gated by model tier and measured on both tiers.
- **Measured speed and context in the catalog**, filled from real runs,
  so ladders can weigh speed. A `speed` rating would count as capability
  today.
- **Auto-model: no mid-task fallback under Docker.** `RemoteConversation`
  has no public `switch_llm`. Revisit when the SDK adds one.
- **Auto-model: switching to a model with a smaller context window**
  surfaces as a context-overflow error (which then falls through to the
  next candidate). A condenser, or ordering to avoid it, would be cleaner.
- **Auto-model: per-sub-step model choice** (a cheap model for
  scaffolding, a strong one for the hard part), hooked on `task_tracker`
  items. Needs interrupting a run mid-call; open design.
- **Other SDK reasoning fields** (`reasoning_summary`,
  `extended_thinking_budget`, `enable_encrypted_reasoning`): left unwired
  on purpose (provider-specific). Only if a provider needs one.

## 5. Adoption

Walked through as a new user on 2026-10-20 (certo 0.1.20 from PyPI, an
empty home folder, Ollama on another machine). `certo init` took 16s and
the first task, Wordle, ended `verified` in 11m 49s. What got in the way
is in the first item and in "Smaller bugs". (The quieter run, 0.1.21,
cut that first run's output from 2,949 lines to 1,021.)

- **A first run in minutes, with one model.** No catalog, no ladders:
  `certo init`, then a first verified project. Getting started shows only
  that path. Measured 2026-10-19 in an empty home folder: 88.5s from
  `uv tool install` to `verified` (`docs/benchmark/first-run-0.1.19.md`).
  Still to do: a truly clean machine (no Python, no uv).
- **One menu at the start of `certo init` for one or several models?**
  (Author's request, 2026-11-07.) 0.2.3 asks "Set up more models now?"
  after a passing check and runs `certo init models` on yes. If users
  still miss it: ask "one model / several" first, and explain the three
  modes (one model, `--auto-model`, `--escalate`) in plain words, with
  what each costs. Also open: offering it with "This folder only".
  Done when a new user reaches the mode choice without reading the docs.
- **GitHub Action: after the live trial** (run 2026-12-28 on a
  self-hosted runner with a local model, $0). Worked: an issue became a
  verified pull request in under a minute; a short budget gave a draft;
  a second label updated the same pull request (after a fix: older `gh`
  fails on `gh pr edit`). Left: a record page in `docs/benchmark/` with
  the starter project and issue texts; drop "not yet tried" from the
  guide and README; a test of the CI-token limit (a pull request opened
  with the Action's token starts no other workflow) on a repository with
  CI. Found in the trial, each its own item below: the budget stop shows
  as `stuck`, the no-argument script check, egg-info committed, README
  rewrites. Later, if asked: `--escalate` in the Action, and `certo init`
  writing the workflow.
- **A time-budget stop during a fix attempt ends `stuck`.** The budget
  cut the model's reply; the read timeout put the conversation in an
  error state. Should give the budget verdict. Done with a test.
- **Running a script with no arguments: exit 1 counts as failed.** A
  command-line tool that prints its usage and exits 1 without arguments
  failed the check and cost a fix attempt. Decide how a tool that needs
  arguments is checked. Done with a test.
- **Build leftovers (`*.egg-info`) count as changed files**, so the
  Action commits them. Leave them out as environments and caches are.
- **Agents rewrite the README when nobody asked** (all three trial
  runs, also one with no code change, which then got a pull request
  instead of only a comment). Find the guidance that asks for it;
  decide whether it applies only when setup changed, or whether the
  Action treats a docs-only change as no work.
- **Docs articles still to write** (ideas from 2026-10-18):
  share your benchmark results (with the benchmark file, as `docs/benchmark/` does).
- **Docker mode: quieter, and the rest unproven.** First real run on
  2026-12-05 (`docs/benchmark/docker-run-0.2.6.md`): the image builds
  from an installed package and the checks ran in the container. Left:
  (1) the SDK prints Docker's build steps, `docker version`, a repeated
  `true` while the container starts and the container id: capture or
  hide them; (2) a model server on the same machine through
  `host.docker.internal`, untried (the guide says so); (3) a Linux or
  Windows report (#34); (4) a published image would save the build,
  only if people ask.
- **A secret manager for keys** (an idea, 2026-10-20). Keys live only in
  the settings file for now. Later, read them from the system keychain
  or a secret manager (1Password, Bitwarden, a cloud vault) instead.
  Decide which, and how a key is named, when someone asks for it.
- **MCP tools for `certo skills remove` and `disable`** (on request
  only). They only take skills away, so a tool is safe, with
  `rollback`'s confirm step; nobody has asked. Every other command has
  a tool or a lasting reason (`NO_TOOL`, DECISIONS.md).
- **An MCP tool for `certo skills add` with a local file or folder**
  (on request only): for a skill just written in the editor. It refuses
  a git source, and replaces a skill of the same name only with a
  confirm step, like `rollback`. Done when the tool exists and
  `NO_TOOL` no longer lists `certo skills add` for local files.
- **Docs website and gallery**: a site generator for `docs/`, a gallery of
  apps built with Certo (verdict and cost each), a short demo video.

- **The interactive session: what's left** (0.2.7 made it the easy way
  in; 0.2.8 added `/explain` for questions). Left, in the order
  suggested: (1) *A follow-up message that changes nothing ends
  `verified`*, as every resume does (its changes may come from before):
  in the session `unchanged` would be more exact; needs the listing
  taken at the resume's start. (2) *Try it on Windows* (the screen was
  never run there; `!` uses the system shell). (3) *Setup for several
  models from the session* (`certo init models` uses arrow-key menus
  that can't draw inside the full screen). (4) *`/explain` on a local
  model*: tried only on Haiku. Done when (1) is built or dropped.

## 6. Server mode

- **No authentication.** Bound to `127.0.0.1` by default, but with
  `--host` every endpoint is open: `POST /tasks` runs an agent with a
  terminal (shell access on the host), and requests may override
  `api_key`/`base_url` with no validation. Minimal fix: a shared-secret
  header (e.g. `CERTO_SERVER_API_KEY`) checked on every task route, and a
  loud docs warning against a public `--host` without it.
- **`/v1/chat/completions` has no verdict.** Its wire format has no field
  for `verification_state`, so a caller gets the agent's own claim only.
  Needs a deliberate wire-format choice (a custom field, or a trailing
  message).
- **No way to list tasks over REST** (`GET /tasks`): `certo-admin list`
  does it locally (0.2.1). Waits for server authentication, since the
  list would show every client's tasks.
- **ECS/EC2 or other remote execution backends.** `build_workspace()` is
  the single dispatch point. No concrete need yet.

## 7. Built-in skills to make

Rules for every new skill: short and narrowly triggered (prefer `paths:`
triggers; every skill that fires costs context a 32K local model can't
spare); measured with `certo bench` on a local and a cloud model before
release; authored for Certo in the legacy `triggers:`/`paths:` format.
Today there are 16 (eight `lifecycle/`, `git/commit-conventions`,
`python-web/fastapi-conventions` and `pin-dependencies`,
`testing/pytest-conventions` and `testable-interactive-apps`,
`python/python-environment`, `node/node-project-setup`,
`cli/cli-entry-points`).

**Make a project verifiable** (first; suggested order: the first two):
- *Measure `cli-entry-points` on app tasks* (0.2.5): on `todo-deps` it
  made no measurable difference, local or cloud
  (`docs/benchmark/cli-entry-points-0.2.6.md`). Left: the
  `expenses`/`spreadsheet` app tasks with `skills_off: [cli-entry-points]`
  as the other arm; and maybe a line on unknown options (qwen3.8 ignored
  them with the skill too).
- `test-oracles`: derive expected values independently, never from the
  implementation's output; check a suspicious test against its own setup
  before re-editing correct code. Maybe a section of
  `lifecycle/testing-and-verification` instead.

**Languages** (path-triggered, one per verified ecosystem): Go (`go.mod`),
Rust (`Cargo.toml`), Java (commit the wrapper),
TypeScript (`tsc --noEmit` as a `typecheck` script), Python (extend
`pytest-conventions` with ruff/mypy setup); new ecosystems get one when
their verification lands.

**Frameworks** (each with a recipe to build, test and smoke-check):
Vite/React, Next.js, Express, Django, FastAPI (extend
`fastapi-conventions`), Spring, Rails, Laravel.

**App building blocks**: `http-api-testing` (the framework's test client,
no real network), `database-basics` (SQLite, migrations, an isolated test
database).

- **Do trusted skills help? (after 0.2.3, option B agreed 2026-11-10).**
  The release check (`docs/benchmark/trusted-skills-bench-0.2.3.md`,
  no worse on Haiku or qwen3.8) can't tell: only the small `npm` skill
  fits the bundled tasks. Measure on tasks where substantial skills fire: tasks naming a
  framework or tool a trusted skill covers, or the milestone samples,
  with the Author's other skill repositories added to the sources.
  First list which skills fit which task (`certo skills suggest`), so
  the arms really differ. Also decide the default
  `CERTO_TRUSTED_SKILLS_TOKENS` from it. Done when a benchmark shows
  whether they help, on a local and a cloud model.

## Smaller bugs

- **Measure the slow-test note** (0.2.5: when one of the agent's test
  runs takes a tenth of the budget or more, Certo tells it once to run
  only the tests for what it changed and the full suite once at the end;
  from a user's milestone project, 2026-11-14, a 9-minute browser suite
  run repeatedly in a 30-minute budget). Bench it as two arms,
  `slow_test_note: false` and the default, on a local and a cloud model:
  `docs/benchmark/bench-0.2.5-slow-tests-cloud.yaml` (Haiku, 15 min per
  milestone) and `-local.yaml` (qwen3.8, 20 min, a night slot), on
  `app-tasks/job-runner`, whose starter suite takes about 2.5 minutes.
  Measured 2026-11-22 (`docs/benchmark/slow-tests-0.2.5.md`): no time
  saved, no harm, budget never short; Haiku narrows by itself, qwen3.8
  narrowed to the one slow file. Kept on (the Author). Next: a task
  whose suite eats the budget (or a shorter budget per milestone), and
  maybe say "narrow by test name". Not yet tried: a built-in skill on test
  speed (short default timeouts, run a browser project only where it
  matters). Done when the bench shows less of the budget spent on
  repeated full runs and no milestone `budget_exhausted` for that
  reason, or the note is dropped.
- **Measure the scratch folder where stray files appear** (0.2.5: the
  agent is told to keep logs and throwaway scripts in `.certo/scratch/`).
  Measured 2026-12-05 (`docs/benchmark/scratch-folder-0.2.6.md`): no
  harm on Haiku (6/6 both arms, same time and cost), but no run in any
  arm left a stray file, so the tasks can't show a gain; the folder was
  never used. Next: a task that makes the agent save output (a browser
  suite, a server to start, as in the user's project of 2026-11-14 with
  its 38 logs). Done when it shows fewer files left at the project's
  top, or the instruction is dropped.
- **Plugins with safeguards** (agreed 2026-10-24, after the independent
  tests bench arm; DECISIONS.md "Plugins: chosen by Certo, copied into the
  project"). Steps: (1) verify-first: that hooks can't fire during
  Certo's checks (they run outside the conversation), and how plugins
  load under `--execution docker`. (2) `certo plugins add|list|remove`,
  a library apart from `~/.agents/plugins`, pinned by source and hash,
  with `copy_regular_files`; on `add`, show the parts; skills, commands
  and agents install directly, hooks and MCP servers need `--allow-code`
  after their commands are printed. (3) Chosen per project and copied
  into its `.agents/plugins/`, so the SDK loads them as the project's
  own and the current check keeps refusing everything else; hashes
  checked before each run; names, hashes and parts in the run summary
  and metadata. (4) The independent-tests writer reads a copy without
  `.agents/plugins`, so no hook fires there. (5) A bench arm with and
  without, local and cloud, before claiming plugins improve results.
  Reference catalog: `plugins/` in OpenHands/extensions (skills,
  commands, Actions scripts; no hooks or MCP today). Done when a chosen
  plugin runs in a project with the safeguards tested, and the user
  folders are still refused.
- **Third-party skills: narrow license detection, `SKILL.md` only.** Eight
  permissive licenses are recognised; anything else is `unknown` and needs
  acknowledgement. Legacy single-file upstream skills can't be installed.
  Fine for now; revisit if people use the feature.
