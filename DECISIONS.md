# Decisions log

Why key choices were made: each entry is the decision plus the
load-bearing reason, so a future session doesn't re-litigate or
rediscover it. Append-only: a later decision that changes an earlier one
says so ("supersedes ...") rather than editing it away.

> **Full history:** every entry through 2026-09-20 is a compressed
> summary. The complete narrative (alternatives considered,
> live-verification transcripts, exact quotes) lives in
> `docs/history/ROADMAP.txt` (a frozen snapshot) and in git history.

Each entry is the decision plus the load-bearing reason. Full alternatives
considered and live-verification detail: `docs/history/ROADMAP.txt`.

- **Acceptance criteria: `file_exists`/`file_contains` only, no
  command-exec kind.** An unauthenticated server caller triggering
  harness-run commands would be a strictly worse surface than the agent's
  own gated terminal tool. Own path-containment impl (mirrors
  `resolve_project_dir`, kept separate — different error-message
  contracts). 1MB read cap on `file_contains`. New `"acceptance_failed"`
  state applied once at the end of `stream_task`, not retried, not on
  `/v1/chat/completions` (no field for it there).
- **Global task budget: wall-clock (`CERTO_MAX_TASK_SECONDS`), not
  iteration counting.** The SDK resets its iteration counter on every
  `conversation.run()` call (confirmed in source) and exposes no way to
  read back consumed iterations; event-counting is provably inexact (a
  plain-text finish produces no `ActionEvent`). Checked in
  `_run_with_confirmation()` before every `.run()` call, and once at entry
  to both retry-loop functions. Default `1800`s, on by default (a safety
  backstop, not a behavior fork).
- **`--require-verification`: opt-in, default unchanged.** Flipping the
  default (`inconclusive` exits `0`) would break existing scripts/CI.
  Threaded through CLI + native REST/WS, not `/v1/chat/completions` (no
  `verification_state` field there to act on).
- **`resolve_project_dir()` closed a real security bug**, not just added
  hardening: `os.path.join(a, b)` silently discards `a` when `b` is
  absolute, so `--project /etc/cron.d` (or the same field in an
  unauthenticated `POST /tasks`) redirected the whole workspace to an
  arbitrary host path; `..` had the same effect. Fixed with string-level
  rejection *and* a resolved-path (`realpath`) containment check — the
  second layer is needed because a plain name with no `..` can still be a
  symlink escaping `projects_dir` (verified live with a real symlink).
  Deliberately doesn't defend against a TOCTOU race (no realistic threat
  here).
- **`CERTO_CONFIRM_MODE=always`**: mechanics (`AlwaysConfirm`,
  `get_unmatched_actions`, `reject_pending_actions`) verified against SDK
  source before wiring. `_run_with_confirmation()` wraps all three
  `conversation.run()` call sites. No handler (server mode) rejects once
  and returns a new `"confirmation_required"` state rather than
  auto-approving or looping. Known accepted gap: each resumed `run()` call
  gets a fresh iteration budget from the SDK.
- **Task-tracker completion enforcement reads live `conversation.state.events`,
  not the tool's `TASKS.json`** — confirmed the harness's `Conversation(...)`
  call never enables persistence, so that file is never written in normal
  operation. New `"incomplete"` state short-circuits *before* project
  verification (an unresolved tracker means completion was never
  established). Reuses `cfg.max_verify_retries` rather than a new knob. An
  unused or already-`done` tracker is not a violation.
- **Pinned `openhands-sdk`/`openhands-tools` to `==1.47.0` exactly**, not a
  range — this project's verify-first posture depends on not trusting SDK
  symbols we haven't re-checked; a floating range would silently
  reintroduce that risk on a routine install.
- **Docker execution: custom Dockerfile**, not the SDK's `DockerDevWorkspace`
  (scoped to the SDK's own dev environment) or a raw pass-through
  (`register_tool()` only affects the calling process, not the container's
  separate agent-server process).
- **Server mode: both async submit+poll and WS streaming** — a single
  blocking `POST` forces clients to hold an unbounded connection open. Both
  share one background-thread+callback pattern.
- **Skills: two separate mechanisms, not one "smart" one.** Rejected an
  LLM-based skill picker — the SDK's own `KeywordTrigger`/`PathTrigger`
  matching already does this deterministically for free. Kept the shared
  catalog (reusable expertise) and per-project `AGENTS.md` (one project's
  facts) as genuinely different concerns.
- **CLI `task` stays one positional with content-sniffing** (URL/file/literal),
  deliberately not extended to the server — a CLI user benefits from
  avoiding shell tricks; a REST/WS caller is already writing code and can
  fetch content itself.
- **Per-request LLM override on the OpenAI adapter uses separate
  `llm_model`/`llm_api_key`/`llm_base_url` fields**, not the wire-mandated
  `model` field — a strict client may set `model` to an arbitrary
  non-LiteLLM string. `TaskRequest` uses plain `model`/`api_key`/`base_url`
  directly. Both end in one shared `config.override_llm()`.
- **Autonomous-behavior fixes are `system_message_suffix` policies, not
  `runner.py` control flow** — a control-flow "auto-continue" treats the
  symptom (the run stopped) without the cause (model uncertainty), and
  would likely just loop into another clarifying question.
- **Per-project `README.md` requirement is a prompt instruction
  (`_README_SUFFIX`), not a harness-generated template** — the harness has
  no idea what's about to be built; the agent is the only party that knows.
  No harness-side check that a README was actually written (soft
  instruction, like the autonomous fix).
- **Harness-side test verification was built together with its prompt fix**,
  unlike the other autonomy fixes — this symptom (an invented, plausible
  wrong diagnosis) is the model being factually wrong about its own state,
  which a "please verify" prompt cannot fix; only re-running the code can.
  Reuses the SDK's `send_message()`-then-`run()` re-entry (confirmed this
  resets `FINISHED`/`STUCK` back to `IDLE`) so retries keep prior context.
  Bounded by `CERTO_MAX_VERIFY_RETRIES` (default `2`).
- **Five SDLC skills were downloaded, not authored**, from
  `addyosmani/agent-skills`, per explicit instruction to source real
  content — each renamed (dir + frontmatter) to satisfy the SDK's
  strict-mode validation. **Superseded** by the 8-skill lifecycle set below.
- **`run_tests` v1 generalization: detect pytest vs. Node `npm run build`**,
  not a full test-runner-detection rewrite — `npm run build` catches
  "doesn't compile" bugs a project's actual test runner might not cover,
  with no per-framework parsing needed. Defaults to pytest when neither
  marker is found, to avoid changing behavior for this repo's own tests.
- **Verification loop rework: five-state model + `CompletionContract` +
  `TaskOutcome`/`TaskResult`**, not another incremental patch — needed to
  represent `"inconclusive"` as distinct from `"verified"` (no tests ≠
  proof of correctness) and to aggregate multiple checks. `TaskResult`
  subclasses `list` so every existing caller keeps working unchanged.
  `"failed"` is a transient internal state only, never a final
  `verification_state`. Surfaced through CLI exit codes and server
  TaskRecord/WS, deliberately not `/v1/chat/completions`. Lint/typecheck/
  npm-test are opt-in by project config, never invented; a configured-but-
  not-installed tool is a limitation, not a failure.
- **Language-neutral verification (4 stages + `CheckOutcome` enum)**
  replaces a hardcoded 2-outcome tuple, because "checkable but tool not
  installed" is the *common* case for 3 of 6 languages, not an edge case.
  `timed_out` is a genuinely new terminal state, retried like a failure but
  distinguished from `retry_exhausted` if still timing out after retries.
  Go/Rust/Java got unconditional standard commands only where the
  ecosystem has one true convention; Java has no secondary checks (no one
  standard lint/typecheck tool). Java is honestly detection-only here and
  in the Docker image.
- **Lifecycle skills (8, legacy `triggers:`/`paths:` format) replace the
  earlier 5 downloaded `SKILL.md` skills** — legacy format was required
  because `SKILL.md` has no trigger frontmatter at all (confirmed in
  source: it's always menu-listed, `invoke_skill` is the only access
  path), and a legacy skill with a trigger is *also* still menu-listed, so
  switching cost nothing on discoverability while adding real triggering.
  Content authored fresh, not downloaded, because it states this harness's
  own architecture directly (AGENTS.md mechanism, sibling skill names,
  this project's `TaskOutcome` vocabulary) — no external generic skill
  could state these correctly; the "download, don't invent" rule applies
  to generic reusable expertise, not project-specific facts. Old `SKILL.md`
  dirs for the 4 overlapping names were deleted, not left alongside —
  confirmed live that leaving both caused `load_skill_catalog()`'s
  dict-merge to silently drop the new content. Known limitation:
  `KeywordTrigger` matching is approximate (relevant-but-unworded tasks
  miss the trigger; broad shared words fire incidentally).
- **`no_progress` detection compares structured verification output across
  retries**, not the agent's own message text — no reliable cheap way
  exists to score "does this text still make sense," and output comparison
  also catches a *coherent* agent stuck on an ineffective fix. Fires after
  exactly one no-progress retry (given the default budget of 2, requiring
  two would be nearly vacuous). New terminal state, not folded into
  `retry_exhausted` — "kept changing" and "provably changed nothing" are
  differently-actionable signals.
- **Entry-point checks: both a static AST check and a real smoke-run**
  (user's explicit choice) — static-only misses non-ordering startup
  crashes; smoke-run-only can't see *why* it crashed and (stdin closed)
  can't even reach an interactive branch. Explicitly rejected guessing
  input to drive the interactive session — no general safe way to guess
  what an arbitrary generated program expects. `CheckSpec.precomputed`
  added as a general, reusable extension, not a one-off bypass.
  `stdin=DEVNULL` made the default for every check, closing a latent hang
  risk globally. Entry-point discovery was later made recursive, reusing
  `detect_project()`'s own `_SKIP_DIRS`/depth-limit walk plus one new
  `tests`/`test`-excluding set (a test file's own `__main__` guard isn't
  the program's real entry point).
- **`reasoning_effort` added as a 5th per-request override field**, reusing
  `override_llm()` — the SDK's own field is documented provider-neutral and
  forward-compatible, unlike the other reasoning knobs considered
  (OpenAI-specific, or legacy-Anthropic-only). Deliberately not validated
  against a fixed choice list (the field is intentionally open-ended).
  `build_llm()` only passes it when set, since an explicit `None` would
  silently override the SDK's own `"high"` default.
- **Task-store persistence: pluggable `TaskStore` ABC, 5 backends**, not
  just a TTL purge — scope expanded per user request. SQLAlchemy Core for
  all 3 SQL backends (one shared implementation, upsert via
  try-UPDATE-then-INSERT). Delete-by-project exposed via both REST and CLI
  (different callers need different access). Redis uses native per-key
  TTL, not a purge sweep. `MemoryTaskStore` deep-copies on save/get (a real
  bug self-caught once the coarse lock was replaced by per-backend
  locking). `create_app()` builds the store once at startup — deliberate
  fail-fast over a broken `.env` silently 500ing on first request.
  mysql/postgres verified live against real Docker containers but excluded
  from the automated suite (too heavy a CI requirement); sqlite/redis are
  tested for real.
- **Monorepo ambiguity: new `"ambiguous"` `ProjectDetection` state**,
  fixing a real bug — `detect_project()`'s claimed "shallowest wins" wasn't
  actually true across different DFS branches (`os.walk` fully explores a
  first-visited branch before a shallower sibling). Fixed by grouping
  matches by depth during one walk. The workspace root (depth 0) is always
  returned immediately and never "ambiguous" — an explicit `--project`
  already told the harness what the project is. Resolves to the same
  synthetic `"unavailable"` shape already used for `"unknown"` — no
  `runner.py`/`CompletionContract` changes needed.
- **Interactive mode (`CERTO_INTERACTIVE`): checkpoint wraps only the
  initial run**, not the task_tracker/verify retry loops — the smallest
  change covering the two failure modes already on record, without the
  real design question of how a human reply should interleave with the
  harness's own automated retry follow-ups. `CERTO_MAX_TASK_SECONDS` is
  paused (not spent) while blocked on a human reply. No new suffix added —
  only `_AUTONOMOUS_SUFFIX` is dropped when interactive. Has no effect
  without a caller-supplied callback (`server.py` never supplies one).
- **Deterministic auto model selection (`CERTO_MODEL_SELECTION=auto`)**:
  deterministic weighted scoring, not an LLM router — no extra model call,
  consistent with the earlier skills decision. One static ranked list
  computed once per task, walked forward under failure, never re-scored
  (the resulting caveat — fallback picks next-best-fit, not necessarily
  more capable — is documented, not solved). Real API keys live directly
  in `models.yaml` (gitignored like `.env`). Visibility:
  `MODEL_DECISIONS.md` in the project workspace plus
  `TaskOutcome.model_decisions`. Docker gets the initial pick but not
  mid-task fallback — `RemoteConversation`'s Python client doesn't expose
  `switch_llm` even though the remote agent-server's REST API does;
  documented rather than built against private SDK internals. The
  retriable exception type is the SDK's own `LLMError` hierarchy — took two
  rounds of live verification to find (not `litellm.exceptions.APIError`,
  not `openai.OpenAIError`, both invisible once the SDK wraps LLM-call
  failures itself). `write_model_decisions()` runs in the whole task's
  `finally` block after a live-caught bug: an exhausted fallback chain
  previously raised before the file was ever written.
- **Per-run artifacts directory (`CERTO_ARTIFACTS_DIR`): a separate
  sibling top-level directory**, not nested inside each project — mirrors
  `CERTO_PROJECTS_DIR`'s shape. `conversation.conversation_stats`/
  `usage_to_metrics` (confirmed in SDK source) gives a full per-model
  cost/token breakdown for free, since model-selection candidates already
  have distinct `usage_id`s. `MODEL_DECISIONS.md` stays put (not moved
  here). A run ID is minted by `stream_task` when none is given;
  `server.py` passes its own `TaskRecord.id` instead. A live-caught bug:
  artifact-writing was moved into the same `finally` block as
  `write_model_decisions()` after an exhausted model chain was found to
  raise before anything was written.
- **`models.yaml` gained a per-model `activated` (bool, default `true`)
  field**, filtered in `rank_candidates()` (not at load time, so a
  deactivated entry still gets schema validation and the duplicate-name
  check). Raises a specific error if every model ends up deactivated.
- **Excluded the 3 third-party `SKILL.md` directories** (`frontend-design`/
  `webapp-testing`/`web-artifacts-builder`) via `.gitignore` + `git rm
  --cached` (untracked, not deleted) — each actually carries Apache-2.0,
  not MIT as MANUAL.md had claimed (fixed in the same change). Scoped only
  to the 3 directories with their own `LICENSE.txt` — the lifecycle/git/
  python-web/testing skills are authored for this project.
- **Project renamed ARICode → Certo, deep and final** (supersedes the
  earlier `coding-agent-harness` → ARICode rename, which deliberately
  changed branding only and kept `import certo`/`CERTO_*`/
  `certo-admin`). This one renames the brand (docs, `pyproject.toml`
  name, `server.py` title/`owned_by`, Docker image tag
  `certo/agent-server:local`) and links (GitHub redirects the old repo URL).
  Console scripts are `certo`/`certo-server`/`certo-admin`; the old
  `harness*` aliases were later removed (see the entry below).
  The package moved `src/harness/` → `src/certo/` (`import certo`,
  `python -m certo`, Docker `--import-modules certo.custom_tools` with
  `OH_EXTRA_PYTHON_PATH=/certo_src`); no import shim for `harness` — the
  package was never published, so nothing outside this repo imports it.
  Env vars `HARNESS_*` → `CERTO_*`, all read through `config._read()`:
  a non-blank `CERTO_` value wins, else a non-blank `HARNESS_` value is used
  with one `logging` warning per variable per process. Blank = unset on
  both sides, so blank `CERTO_` lines from a fresh `.env.example` can't
  mask an old setting. Error messages quote the variable actually read.
  Storage names: sqlite default `certo_tasks.db`, table `certo_tasks`,
  Redis prefix `certo:`, mysql/postgres default DB `certo`, LLM `usage_id`
  `certo`/`certo:<model>`, and agent-facing notices say `Certo …:`. Compat
  reads exist only where a user may have data: legacy sqlite default file
  (only when the path is the default), legacy table (used as-is, never
  auto-renamed — that's the operator's call), legacy Redis keys (read
  fallback, migrated on save). No fallback for the DB name: a wrong DB
  fails loudly and the fix is one env var. `usage_id` changes are
  unversioned, since they're only per-run telemetry keys. The
  third-party skills lockfile never carried the old name.
  The GitHub repo is renamed (`alessioricco/certo`) and Certo is on PyPI
  since 0.1.0; `docs/launch/github-rename.md` is the historical checklist. `docs/history/ROADMAP.txt` is a
  frozen snapshot, so it keeps the old names on purpose.
- **Live entrypoint-ordering/smoke-run test built its own throwaway
  `tmp_path` fixture, not `projects/hanoi/` or anything under `projects/`**
  — that directory is user-managed runtime state the harness must stay
  agnostic to, not a stable test fixture (a standing project convention,
  not new to this change). The task explicitly instructs the agent not to
  touch the pre-planted buggy `app.py`, so the test's decisive assertion
  (`retries_used >= 1`) reliably comes from the harness's own automated
  verification catching it, not from the agent noticing it unprompted.
  Verified live: the agent left the fixture untouched, the harness's
  post-hoc verification caught the entrypoint-ordering failure (pytest
  alone had already passed), sent the automated follow-up, and the agent
  fixed it — final state `verified` after exactly 1 retry.
- **Third-party skills: own lockfile + SDK fetch, not the SDK's
  `InstallationManager`.** The SDK manager marks a new install
  `enabled=True`, and its `discover_untracked()` auto-enables any directory
  dropped into the install root. Both contradict the explicit-opt-in rule.
  It also records no license or integrity. Its
  `fetch_skill_with_resolution` (subpath containment, SHA resolution, full
  clone for a pinned SHA) and `Skill.load` are reused as-is. Enablement is
  enforced twice: at `enable` (CLI) and again at load (the lockfile is
  hand-editable). `update` disables on any content/license change. `sync`
  refuses a hash mismatch. Commands live under `certo-admin skills`,
  the existing argparse subcommand CLI, rather than a new entry point. The
  lockfile is JSON beside the gitignored dir, not in it, so it can be
  committed for reproducibility. Existing hand-placed
  `skills/frontend-design/` etc. are deliberately left loading as before
  (no silent behavior change); `install` refuses those names instead.
- **Run summary uses per-`usage_id` metrics, not the SDK's combined
  metrics** — the combined entry's model is `"default"`; each per-usage
  entry carries the real model name. Always computed (not gated on
  `CERTO_ARTIFACTS_DIR`), and read defensively in the `finally` so a
  metrics failure can't mask the run's own outcome or exception.
- **sdist is an explicit allowlist (`src/certo`, `tests`, the Dockerfile,
  README/MANUAL/LICENSE, `.env.example`, `bench.yaml.example`; the model
  examples ship inside `src/certo/examples/` since 0.1.10) plus
  explicit secret/state/cache excludes on both targets** — hatchling's
  default sdist relied on `.gitignore` alone to keep `.env`/`models.yaml`/
  `projects/` out, and shipped dev-only files (`.claude/`, `CLAUDE.md`,
  `todo.md`, `docs/`, `uv.lock`). Verified by building a copy with no
  `.gitignore` and planted decoys: none shipped. `tests/test_packaging.py`
  enforces the allowlist and the forbidden patterns.
- **First-party skills moved into the package (`src/certo/builtin_skills/`)
  and always load; `CERTO_SKILLS_DIR` (still `./skills`) became an
  additive user catalog that overrides built-ins by name.** A clean-venv
  wheel install proved the old cwd-relative `./skills` default loaded zero
  skills outside a repo checkout (nothing outside `src/certo` is in the
  wheel). Named `builtin_skills`, not `skills`, so it doesn't sit beside
  `skills.py`. Additive rather than "one dir replaces the other" so the
  README's drop-a-file workflow and hand-placed `skills/frontend-design/`
  copies keep working unchanged. `tests/test_packaging.py` builds the real
  sdist→wheel and checks the catalog ships.
- **`harness`/`harness-server`/`harness-admin` console aliases removed
  before the first PyPI release** (supersedes "they cost nothing" in the
  rename entry). There are no external users, and a globally installed
  `harness` could shadow another tool on a user's PATH. The `HARNESS_*`
  env-var fallback and legacy storage reads are unaffected — those protect
  local data, not command names. `tests/test_cli.py` asserts the declared
  and installed scripts are exactly the three `certo*` commands.
- **Release workflow: `verify` → `build` → `publish` jobs, trusted
  publishing only.** A PyPI version can never be reused, so the tag must
  equal `pyproject.toml`'s version and the suite must pass before anything
  is built; only the `publish` job (environment `pypi`) gets `id-token:
  write`, and it uploads exactly the artifact the `build` job checked with
  `twine check`. No ruff gate yet: `main` currently has lint/format
  findings. Tests asserting a tool is *absent* (`mvn`, `mypy`) now skip
  when it's installed, since GitHub's Ubuntu runner ships Maven.
- **`sqlalchemy` is in the `dev` extra, not `importorskip`-guarded** — the
  sqlite `SQLTaskStore` tests are the only automated coverage of the code
  path shared with mysql/postgres, so a plain `.[dev]` install must run
  them rather than silently skip them.
- **An unset reasoning effort means none for Ollama models; `none`/`off`
  pass an explicit `None`.** The SDK default `"high"` reaches Ollama as
  `think: true`, and Ollama rejects it for any model without a thinking
  mode (`qwen3-coder:30b`, the README quickstart model), failing the first
  call. Passing the string `"none"` through still sends `think: false`, so
  it becomes `None`, which the SDK's chat options skip entirely. That
  gives up OpenAI's literal `reasoning_effort="none"`: that request now
  gets the API's own default instead (accepted, per the user's request).
  Matched on the `ollama`/`ollama_chat` model prefix: only the default
  changes, never the provider. `tests/test_llm.py` asserts the wire request
  against a local fake Ollama that returns the real 400. The bug reproduces
  there with the old `build_llm`.
- **A Python project gets its own environment, shared by the agent's
  terminal and verification; Certo's own environment is never used.**
  Verification used `sys.executable`, which only had pytest in the dev
  venv (see "confident but wrong" #9). An existing environment is always
  reused before one is created: `uv.lock` through `uv run`, then
  `.venv`/`venv`. Only Certo-made venvs (marker file) are ever rebuilt; a
  broken user venv makes pytest `unavailable`, never deleted. pytest is
  auto-installed into the project environment only when test files exist,
  and a failed install is `unavailable`, not `failed`: a missing runner is
  a limitation, not a test failure. ruff/mypy are not auto-installed. They
  count only when installed in the project environment, since one on PATH
  says nothing about the project's own config. An empty workspace gets an
  environment up front only if the task names Python: creating one for
  every empty workspace would litter Node/Go projects.
- **Under `--execution docker`, verification runs inside the container
  (user's choice), not on the host.** A venv is tied to the OS that made
  it (interpreter symlinks, binary format), and the agent installs
  dependencies into the container's. Host-side verification could never
  see them: it already used Certo's own host interpreter before this
  change, so Docker verification of any project with dependencies was
  broken. Rejected: a separate host venv (same blindness) and local-only
  (leaves Docker broken). Detection/planning still read files on the host
  via the bind mount; commands go through `WorkspaceRunner` →
  `execute_command`. **Not run against a real container yet**: the Docker
  daemon wasn't usable in the session that built it. Covered by fake-
  workspace unit tests only.
- **`certo verify` is dispatched on `argv[0] == "verify"` exactly, before
  argparse** (user-approved). Subparsers would make a task positional and
  a subcommand compete, and argparse would reject or misroute existing
  task invocations. A task is one argument, so "verify the login flow"
  can't match. The only input whose meaning changed is the one-word task
  `verify`, still reachable as `certo -- verify`. It lives in `certo`, not
  `certo-admin`, because it's the user-facing check, not store
  maintenance.
- **Release check installs the wheel like a user (`scripts/release_check.sh`)
  and gates publishing on it**, because the pytest suite runs inside the dev
  venv and structurally can't see "works only in the dev venv" bugs. Bash,
  not Python: it must not run inside any Certo-related interpreter. It runs
  in the release workflow's `build` job against the exact `dist/*.whl`
  that `publish` uploads. There is no pull-request CI workflow to attach it
  to yet. The dependency fixture asserts its package is *not* importable
  from Certo's tool env, so a pass can't come from Certo's own packages.
  Since 0.1.4 it also runs `certo init --yes --no-check` (provider keys
  unset) and checks the files, the overwrite refusal, `certo check`'s
  missing-key message and the no-terminal `.env`: `init` reads package
  data, which only an installed wheel proves is shipped. Since 0.1.5 the
  whole script runs with a throwaway `XDG_CONFIG_HOME`; `init --yes` must
  write the user file and `certo check` from another folder must name it
  as the source, and `init --yes --local` covers `FOLDER/.env`.
- **Versioning: every feature bumps the third digit, in the same commit**
  (user's rule; full text in CLAUDE.md). The first two digits move only on
  the user's decision. The version is written literally in
  `pyproject.toml` and `certo/__init__.py`, not read from installed
  metadata, because the Docker image imports `certo` from source with no
  dist-info. `tests/test_version.py` keeps those two and `uv.lock` equal.
  `--version` is on all three commands. `certo-server` parses its
  arguments before importing uvicorn, so `--version` works without the
  `server` extra. `--version` was the first feature under this rule
  (0.1.1 → 0.1.2), and the `CERTO_LLM_` rename made it 0.1.3. 0.1.2 was
  never published on its own.
- **LLM settings renamed `LLM_*` → `CERTO_LLM_*`, with no fallback** (user's
  choice, 0.1.3). The bare names are generic, and other tools set them too.
  Unlike the `HARNESS_*` rename, the old names are never read, because a
  fallback would still let another app's `LLM_MODEL` leak in. They are only
  named, never echoed, in the "required" `ConfigError`s
  (`config._old_llm_names_hint`), so a 0.1.0/0.1.1 setup gets told what to
  rename. The SDK itself never reads `LLM_*` (checked: no reference in
  `openhands/`), so `config.py` is the only reader.
- **`certo init` is interactive, with no `--api-key` flag, and keeps model
  defaults in one data file** (0.1.4). Most first-run failures were model
  setup (wrong address, missing key, a rejected setting), so init asks only
  what `.env` needs and ends with a real tool call, which is what the agent
  needs; a plain text reply would pass a model that then stalls the agent.
  The check goes through `make_llm_completion`, the agent's own call, so
  Responses vs Chat Completions and prompt-based tool calling match a run.
  A key comes from `getpass` or the provider's own exported variable, never
  argv (shell history), and an exported key is written as `${VAR}` rather
  than copied. Without a TTY nothing is asked, so scripts and CI never hang.
  Defaults live only in `starter/providers.toml`, each with its `source`
  and `checked` date. They were picked from each provider's model page and
  confirmed in LiteLLM's model map; re-check both before each release. All
  three cloud defaults need LiteLLM >= 1.105 for pricing, which a fresh
  install gets. The dev lock (1.100.1) runs them with an unknown cost.
  `init` and `check` dispatch on `argv[0]` exactly, like `verify`.
- **`LITELLM_MODE` defaults to `PRODUCTION`** (0.1.4). LiteLLM's import
  calls `load_dotenv()` with no path when it is `DEV`, and python-dotenv
  then searches upward from LiteLLM's own install folder: a venv inside the
  checkout loaded the repo's `.env` from any directory, and a tool install
  can load `~/.env`. Those values beat `./.env`, which config.py loads
  without overriding. Found when `certo check` passed in an empty folder.
  The variable gates nothing else in LiteLLM (checked).
- **`check-llm` lives in `certo-admin`, not the `certo` CLI** — `certo`
  requires a task positional, while `certo-admin` is already the
  subcommand-based maintenance CLI. There's no `--api-key` flag, so a key
  never lands in shell history; use `CERTO_LLM_API_KEY=... certo-admin check-llm`.
  Retries are disabled so a bad key/endpoint fails in seconds, not after
  the SDK's 5 backoff retries.
- **A user-level settings file, `$XDG_CONFIG_HOME/certo/.env`** (0.1.5).
  Without it, working one project at a time meant copying a `.env` with
  the key into every project, which is how keys end up committed, or
  exporting variables in every terminal. XDG with a `~/.config` fallback
  on every platform, not each OS's own config folder, so there is one
  path to document and to type. `certo init` saves there by default and
  `--yes` picks it; without a terminal it still writes `FOLDER/.env`, as
  before.
- **Precedence: environment, then `./.env`, then the user file, each
  variable on its own** (0.1.5). Specific beats general, so one project
  can change only `CERTO_LLM_MODEL` and keep the shared key. Implemented
  as fill-only (a source never replaces a value an earlier one set),
  which is also `load_dotenv(override=False)`'s rule, so nothing can
  silently win over a higher source. A blank value counts as unset, as in
  `_read`: `init` writes `CERTO_LLM_API_KEY=` as a placeholder, and that
  mustn't hide the user file's key. Tests set `XDG_CONFIG_HOME` in
  `conftest.py` at import time (some modules call `load_config()` at
  collection) and restore `os.environ` after each test, since loading
  writes to it.
- **The "existing folder" warning never blocks or asks** (0.1.5). It runs
  before every CLI task, including scripts and CI where nobody can
  answer, and a question there would hang or fail a run that was fine.
  The decision to commit first is the user's; Certo only says when there's
  no way back. Only changes under the task's folder count. Certo-created
  `--project` folders are listed beside the projects, in
  `CERTO_PROJECTS_DIR/.certo-created-projects`, rather than marked inside
  them, so a generated project carries no Certo file. Silenced with
  `CERTO_NO_WORKTREE_WARNING`, a setting rather than a flag, so the user
  file can turn it off everywhere.
- **User docs moved from one `MANUAL.md` to a `docs/` folder in the repo,
  not a GitHub wiki.** The manual had grown to ~2,300 lines mixing three
  readers: newcomers, people looking up a flag, and maintainers. A wiki is
  versioned apart from the code, can't be changed in the same commit as
  the behaviour it describes, and can't be tested; `docs/` can. Structure:
  one getting-started path, task guides, exact reference pages, and
  concept pages, kept separate so each page has one reader (a
  "Diátaxis"-style split), plus troubleshooting written as symptom →
  cause → fix. Plain GitHub Markdown, no site generator yet. Staleness:
  `tests/test_docs.py` derives the lists from the code (settings recorded
  while `load_config()` runs, argparse parsers walked for every flag and
  subcommand, `VERIFICATION_STATES` and `_FAILING_STATES` for the verdict
  table) and fails on a missing entry or a broken relative link or
  heading anchor; prose correctness is still a review duty (CLAUDE.md).
  Maintainer-only notes ("verified live", SDK line references) stay here,
  not in `docs/`. `MANUAL.md` became a redirect table so old links and
  code comments that name a manual section still lead somewhere.
- **The model-call timeout is a setting: `CERTO_LLM_TIMEOUT_SECONDS`
  and per-entry `timeout_seconds` in `models.yaml`, both default 300**
  (0.1.8, user request: local models went past 300 s). It is the SDK's own
  `LLM.timeout` (default 300, `None` = no limit, which `0` maps to). It
  matters more than it looks: the SDK retries `litellm.Timeout` (in
  `LLM_RETRY_EXCEPTIONS`, `num_retries=5`) and each retry restarts the
  generation, so a model needing 400 s per answer never gets one and spends
  ~30 min, the whole default task budget. A catalog entry doesn't inherit
  the `.env` value (entries are complete specs, like `api_key`). The
  verification checks' own 300-second limit is unrelated and unchanged.
  `certo check`/`check-llm` keep their short timeout.
- **Command-line resume state lives in the project's `.certo/`, built on
  the SDK's own conversation persistence** (0.1.7, user's choice of
  location). The task store was server-only, so an interrupted CLI run
  lost the agent's context whatever backend was configured. Reusing
  `Conversation(persistence_dir=, conversation_id=)` (golden rule 1)
  gives exact context back; verified in-session that a second
  `Conversation` with the same id reloads the events, accepts a different
  model, and writes no API key (secrets are redacted without a cipher).
  `STATUS.md` is written by Certo, not the agent, so it is trustworthy and
  doubles as the fallback memory when the conversation can't be reopened.
  Supersedes, for this one folder, the 0.1.5 "a generated project carries
  no Certo file" rule: `.certo/` holds a `.gitignore` of `*`, so git (and
  the worktree warning, which also skips it when checking for an empty
  folder) ignores it without editing the user's `.gitignore`. Only the
  last run is kept (each conversation can be megabytes; artifacts keep
  history). The server keeps its `TaskStore`: concurrent tasks, queries
  and TTLs need a real store, not Markdown files. Not done: a resume
  after a kill mid-tool-call relies on the SDK handling the unmatched
  action; not exercised against a live model.
- **Escalation (0.1.9): start cheap, climb only when verification fails.**
  Per task, not per step: the signal is Certo's own verdict, which only
  exists at the end of a run. Opt-in (`--escalate`,
  `CERTO_MODEL_SELECTION=escalate`, server `escalate`); single-model runs
  and `--auto-model` ranking are untouched (working agreement 2).
  `--escalate` with `--auto-model`, `--model` or `--resume` is an error:
  the ladder decides the models, and resume continues one conversation.
- **`activated: false` means never used, everywhere** (0.1.9, supersedes
  the bench entry below that ignored it): not in `--auto-model` (already
  so), escalation or `certo bench`. A bench arm naming an inactive model
  is an error with how to reactivate; a ladder rung on one is skipped with
  a warning; a ladder left empty is an error.
- **Ladders are explicit or derived.** Explicit (`escalation.ladders`)
  always wins; `--escalate` with no name uses `default`, else derives.
  Derived: capability = the plain sum of a model's ratings except the cost
  axis (`cost`, configurable), i.e. reasoning + precision + code with the
  usual axes; capped at `max_rungs` (default 3, minimum 2) by
  floor(j(n-1)/(k-1)+0.5), which keeps the first and last kept model
  and spreads the rest. Deterministic, printed, written to
  MODEL_DECISIONS.md.
- **Derived ladders start from the best of the cheapest, not the weakest**
  (0.1.11, user's call; supersedes "ascending capability, ties to the
  higher cost rating" from 0.1.9). Weakest-first put a model on the first
  rung that another one beat at the same price (a real catalog: devstral 5
  ahead of qwen3.8 8, both free, and the 3-rung spread then cut qwen3.8
  entirely). Now: cheapest cost rating first, most capable within it, then
  keep a model only if it beats every model kept before it (the Pareto
  front of cost against capability); the beaten ones go in
  `ResolvedLadder.skipped` with the model that beats them, shown by
  `certo check` and before a run. No cost rating = most expensive; no cost
  rating anywhere = the old capability order (no price to compare, else
  only one rung would be left). Speed was considered for the first rung
  but the catalog has no speed data, and a `speed` rating would count as
  capability. Changes the derived ladder of a bench `escalate` arm with no
  `models:`. **Not benchmarked** on a local and a cloud model yet
  (working agreement 2): no session with both has run it.
- **Bench plan prices a derived escalate arm on its real ladder, and adds
  a "likely" cost** (0.1.12, user's question). The plan priced every
  active model for a derived arm (`Arm.models` holds them all), while a run
  uses only `derive_ladder()`'s ≤ `max_rungs` rungs: $58.95 shown against
  $24.30 worst case on a real file. The plan now derives the ladder;
  `Arm.models` is unchanged because it feeds the `--resume` fingerprint.
  "At most" stays (every rung runs), since it is the safe bound. "Likely"
  = Σ rung cost × P(reaching it), the climb rates taken from earlier
  results under the same parent folder: single-arm runs and escalation
  rungs, an escalating verdict or an error/provider failure counting as a
  climb, matched by name *and* model id. Shown only when every rung but
  the last has history, rather than guessing. Token counts per run are
  still the fixed 500k/20k guess (see the backlog item on recorded cost).
- **Bench records its real cost per model, beside the estimate** (0.1.13,
  user request). Per-run and per-arm cost already existed; missing were a
  total, a per-model split and a comparison. `bench_report.cost_summary`
  builds them from the run records alone (escalation split by rung via
  each rung's own `cost`), written to `results.md` (## Cost), a new
  `cost.json`, and printed at the end. The plan's estimate is stored in
  `meta.json` (`estimate`) when the folder is created, outside
  `config`, so the `--resume` fingerprint is unaffected; older folders
  simply have none.
- **Bench keeps each run's conversation** (0.1.15, user request): the
  fooled run behind `unchanged` couldn't be explained, since bench passed
  no `on_message` and set no `CERTO_ARTIFACTS_DIR`. `execute_run` wraps the
  stream to collect messages (strategies unchanged) and writes
  `runs/transcripts/<run_id>.json` before grading, also when the strategy
  raises. A subfolder, not `runs/<id>.transcript.json`, because
  `load_records` globs `runs/*.json`. Not artifacts (`write_run_artifacts`):
  that adds per-rung folders and metadata the run record already holds.
- **A `verified` run that changed no file becomes `unchanged`, after one
  follow-up** (0.1.14, user's choice among: always `inconclusive`, always
  a failure, follow-up only). The checks then only prove the starting
  folder passed, which was true before the agent ran ("confident but
  wrong" #10). Certo can't tell "nothing to do" from a lazy or misdirected
  model, so it asks once (cheap, catches stopping early and edits written
  outside the folder, and the message names the folder), then refuses to
  take the agent's reason as proof (golden rule 7). Not `inconclusive`:
  that never climbs, and "nothing to check" differs from "did nothing".
  Not a failure: "check the tests pass" is a legitimate no-change task, so
  it exits 0 like `inconclusive` (`runner.UNPROVEN_STATES`, which
  `--require-verification` / `require_verification` fail). Escalation
  climbs on it, but two consecutive `unchanged` rungs stop the climb: two
  models agreeing is evidence, and climbing on would send a genuine
  no-change task to the most expensive model. Only after `verified` (every
  other verdict already isn't success); never on `--resume` (changes may
  predate the session). A change is the escalation before/after listing
  (`workspace_listing`, which now also skips `target`/`.gradle`, written
  by verification itself) minus `MODEL_DECISIONS.md`. The follow-up counts
  as one fix attempt in `retries_used`. A Rust project with no
  `Cargo.lock` gets one from `cargo test`, which counts as a change: a
  miss toward the old behaviour, accepted.
- **A local model's cost is zero, not unknown** (2026-10-18, found by the
  first complete benchmark: every total said "+ unknown" because the local
  arm's 27 runs had tokens and no price). `run_summary.ModelUsage.cost_known`
  is true for an id with a local prefix (`model_pricing.is_local_model_id`,
  the prefixes `is_local` already used); the metrics carry only the model
  id, so an `openai/` model on a local `base_url` is still "unknown".
  `bench_report` applies the same rule to older records, so a regenerated
  report is right. Same day: `meta.json` gained `ladders` (a derived
  escalate arm's real ladder, outside `config` so the `--resume`
  fingerprint is unchanged), shown in the Models column instead of every
  active model.
- **The model catalog is split from personal settings (0.1.10, user's
  design):** `models_list.yaml` (model ids, descriptions, ratings,
  `reasoning_effort`, `timeout_seconds`, task profiles, escalation
  ladders) and `models.yaml` (by name: `api_key`, `base_url`,
  `activated`, overrides of ratings per axis, `reasoning_effort`,
  `timeout_seconds`, `description`). So the catalog can be shared and
  updated without touching keys. Both ship only as `.example` files in
  the package and are never read from there: a release must never
  overwrite a user's customised list, and using the example silently
  would hide that the user has no keys configured. `models.yaml` may only
  name models the list has; new models go into the list. Personal fields
  in the list and the old single-file `models.yaml` are errors that say
  what to move (no compatibility reader: the user migrates by hand).
  Lookup mirrors `.env` (project folder before user folder) but takes the
  first file found whole rather than merging entries, so what runs is one
  file you can open. Tests never look in the repository root
  (`conftest.py`), where a developer's real `models.yaml` lives.
- **Capability ignores task profiles** (changed before release, user's
  call, with `models.yaml.example`'s rating comments as the source of
  truth). The brief first had the matched profile's weighted sum; the
  ratings are now anchored to cross-provider benchmarks, and a ladder
  climbs by general capability, so the same ladder serves every task and
  the ladder printed by `certo check` is the one a run uses. The sum is
  over every axis but the cost axis (not hard-coded to the three names),
  so a catalog with other axis names still orders; a cost rating under
  another name must be named by `escalation.cost_axis`.
- **What climbs:** `retry_exhausted`, `no_progress`, `timed_out`,
  `incomplete`, `stuck`, `unchanged` (0.1.14, see below);
  `acceptance_failed` only when the ladder opts in.
  Never `inconclusive` (no signal: a stronger model faces the same blank),
  `budget_exhausted` or `confirmation_required` (the user's limits). A
  provider failure climbs too, recorded as such; on the last rung it is
  raised like in a single-model run.
- **A fresh conversation per rung, same workspace, handoff from facts.**
  Replaying the previous conversation would cost money and add noise (a
  real local run sent 344k input tokens for hello-world). The next rung
  gets the files, the task, the bounded failing-check output Certo sends
  on a retry, and a note Certo writes from recorded facts (model, verdict,
  fix attempts, files from a before/after listing, failing checks). The
  listing is used rather than `git status`, because it is exact to the
  rung even when the folder already had uncommitted changes. Continue-only
  for now (restart is in the backlog).
- **Budgets:** `CERTO_MAX_TASK_SECONDS` spans every rung; each rung has its
  own `retries` (default `CERTO_MAX_VERIFY_RETRIES`). New
  `CERTO_MAX_TASK_COST` (USD, unset) is checked before each rung against
  the recorded per-model cost; unknown prices count as 0 and are named. It
  applies to escalation only.
- **Escalation under Docker is supported.** Each rung is a new
  `Conversation` on the same `DockerWorkspace` (public API: the SDK opens
  a new conversation on the same agent-server, same container and bind
  mount). The remote conversation wraps every failure in a server error,
  so under Docker any `ConversationRunError` ends the rung ("provider or
  run failure"); locally only the SDK's `LLMError` does, and any other
  error is raised at once.
- **One consistency check for `models.yaml`** (`catalog_check.py`), shared
  by every command that reads it, so `certo check` reports exactly what a
  run would refuse. Two readings of the brief: a "duplicate rung" is the
  same model with the same settings (the same model at another
  `reasoning_effort` is a legitimate rung); an unknown `cost_axis` is an
  error only when written explicitly, since the default `cost` must not
  break catalogs without cost ratings.
- **`certo check --models` builds each model's config from its entry
  alone** (nothing from `.env`), as runs do, and rewrites
  `llm_check.explain()`'s `.env` field names into the `models.yaml` ones.
- **Server rungs in the SQL store: a nullable `rungs` column added on
  startup** with `ALTER TABLE ... ADD COLUMN` when missing (user's choice
  over hiding it in `completion_contract` or leaving SQL stores without
  it). Old rows read as `None`.
- **Bench `strategy: escalate`:** `models: [...]` (at least two, active, no
  repeats) or derived; `escalation.ladders` in `models.yaml` are
  not used (in `models_list.yaml` since 0.1.10), so an arm states its
  ladder in `bench.yaml`. "Cost per solved
  task" is added for every arm (also meaningful for `single`); rung
  shares only for escalate arms; existing columns unchanged.
- **`certo bench` grades with hidden tests, takes models from
  `models.yaml` by name (since 0.1.10 the ratings are in `models_list.yaml`), and puts strategies in a registry** (0.1.6).
  Hidden tests, because the agent's own tests share its misunderstandings
  (the Hanoi and Wordle cases): only tests it never saw can show whether
  Certo was fooled, which is the number Certo exists to keep at zero.
  `models.yaml` names, not `.env`: `.env` holds one model by design,
  while a benchmark compares several; the catalog already holds keys,
  gitignored, so `bench.yaml` stays key-free and committable, and each arm
  says exactly which model runs (no `--auto-model` ranking; `activated`
  was ignored until 0.1.9, superseded above). A registry, because the next strategies (`cascade`,
  `best_of`) must be measurable the moment they exist: each is one class
  that parses its own arm keys and runs one task, and the runner, grader
  and report never change. "Caught" follows the spec literally (agent
  finished, not `verified`); `unconfirmed_pass` is recorded beside it
  because a correct project with no tests also lands there. Runs are
  repeat-major so a stopped benchmark has some of every arm and task.
- **An `inconclusive` rung that changed no file climbs** (0.1.16; refines
  "`inconclusive` never climbs", 0.1.9). In the 0.1.15 local benchmark,
  models that wrote their tool calls as text ended with an empty folder
  (qwen3.8 once, qwen3.6 14 of 27 times), and a ladder stopped on rung 1.
  "A stronger model would face the same blank" holds only when files were
  written and none can be checked. `RungResult.did_no_work` (`unchanged`,
  or `inconclusive` with an empty `FileChanges`) both climbs and drives
  the stop rule, which is now "two rungs in a row that did no work",
  whatever their verdicts. The facts come from the rung's own before/after
  listing, never from the model. The handoff tells the next model that no
  file was written.
- **`bench.yaml.example` ships in the wheel, in `certo/examples/`**
  (0.1.17; supersedes the sdist-only copy at the repo root). After a pip
  install the docs had to send users to a download URL. Now a missing
  `bench.yaml` prints the `cp` command for the installed example, as the
  model files do since 0.1.10, and the sdist allowlist no longer lists
  it. The examples (and the example `models.yaml`) name
  `qwen3.8-27b-local` instead of `qwen3.6-35b-local`, which scored 0/27 in
  the 0.1.15 local benchmark.
- **Run history goes in `.certo/RUNS.md`, appended by the CLI** (0.1.19).
  `STATUS.md` keeps only the last run, so "which model built this?" had no
  answer a few runs later (a user's `asteroids.2`). The history stays
  inside the self-ignoring `.certo/` rather than at the project root: Certo
  adds no file to the user's project, and nothing new can look like an
  agent change. Written by `cli.py`, which alone knows the run was a CLI
  run with state saving on; server and bench never write it.
  The one exception to "no file in the user's project": a marked note in
  `README.md` naming the models, the Author's request, written only in a
  folder Certo created, so it never edits a README the user brought.
- **`.certo/` stays created at the start; the agent is told to keep it**
  (0.1.19). It makes a new project folder non-empty, which broke
  `npm create vite .` live (cancelled, exit 0) and whose `--overwrite`
  deletes it. Creating it later was rejected: the SDK saves the
  conversation there from the first step, and `--resume` after a Ctrl-C
  needs it. Instead `agent._CERTO_STATE_SUFFIX` tells every model to
  leave `.certo/` alone and scaffold into a subfolder. Not gated by tier:
  it is a fact about the folder, not a strategy for weaker models.
- **The local default is `ollama/qwen3.8:27b`, not `qwen3-coder:30b`**
  (0.1.19). Measured, not assumed: in `baseline-0.1.18-local.md` (27 runs
  each, same Ollama server) qwen3.8 passed 27/27 hidden tests and fooled
  Certo 0 times; qwen3-coder 18/27 and 3. Supersedes the earlier choice of
  qwen3-coder, which had never been benchmarked. `certo init` also offers
  the recommended model first when it is installed, before any "coder"
  model. `qwen2.5-coder:7b` stays the small-machine suggestion, marked
  unmeasured. Catalog ratings were left unchanged: they drive
  `--auto-model` and derived ladders, so changing them needs its own
  benchmark.
- **Task profiles match whole words in the task's first line** (after
  0.1.19). Whole-text substring matching sent 12 of 14 bundled tasks to
  `debugging`, because a spec says "raise ValueError" or "fix all build
  failures"; checked with the shipped example catalog, no model call. The
  title says what kind of work a task is; its body is the spec. Whole
  words (plus a plain `s`/`es` plural) match how skill triggers work.
  `MODEL_DECISIONS.md` now names the matched word. Supersedes the
  substring rule of the original auto-model design.
- **A task profile can pin one model (`model:`), not a list** (0.1.20).
  The Author's request: say "debugging runs on Sonnet" directly instead
  of tuning weights until it wins. The pinned model runs first only when
  enabled; the weights order the fallbacks, so a failure still has
  somewhere to go. A single name, not a list: an ordered list would be a
  second kind of ladder; add one only if someone needs it.
- **Task profiles and ladders get their own files** (0.1.20), the Author's
  call: `task_profiles.yaml` (`--auto-model`) and `escalation.yaml`
  (`--escalate`, bench), each optional and found like the other two. One
  file per mode, so `models_list.yaml` holds only model data that a
  release can update without touching the user's choices. Supersedes the
  TODO idea of a single `model_policy.yaml`. Same top-level key as the old
  section, so moving is cut and paste. The old sections are still read,
  with a warning, rather than an error or an automatic rewrite: nothing
  breaks, and Certo never edits a user's file. When both exist, the file
  wins.
- **A step-limit stop is checked, and failing checks switch model**
  (0.1.20), the Author's option (a). Using all of `CERTO_MAX_ITERATIONS`
  isn't a failure in itself: twice on 2026-10-19 Haiku stopped there, once
  with all 116 tests passing. So the checks run first; failing checks go
  through the normal fix loop, where `--auto-model` already moves to the
  next model, and escalation climbs once the rung's fix attempts are used.
  Nothing to check stays `stuck`. The next model is the next by weights,
  not necessarily a stronger one (option (b), "only to a model at least as
  capable", was not chosen: one rule for every failed attempt). Runaway
  loops stay bounded by the per-run step limit, the finite model list,
  the time budget and the cost cap.
- **Ruff's rules are named, not inherited** (2026-10-20). Ruff 0.16 raised
  its default rule set from 59 rules to 413, and with no `select` the
  project silently inherited them (13 findings, all style). `select` pins
  the pre-0.16 defaults (`E4`, `E7`, `E9`, `F`) so an upgrade can't change
  what is checked; widening it is a separate, deliberate change. Markdown
  is left out of `ruff format` (0.17 formats code blocks in `.md`), so
  docs samples stay as written. The release workflow now runs both checks,
  so a lint failure blocks a release.
- **A run is quiet by default** (0.1.21). The system prompt and the task
  with its skills are one line each, the SDK's INFO logs are hidden, and
  Certo's notices print as they happen; `--verbose` / `CERTO_VERBOSE`
  restores the full output. The first Wordle run of a new user printed
  2,949 lines with Certo's own lines lost in them; the same run now
  prints 1,021, every agent step still shown. Done by subclassing the
  SDK's default visualizer (only `on_event`), not by replacing it, so the
  agent's steps keep the SDK's rendering. The CLI no longer reprints the
  agent's last message at the end: the visualizer already printed it,
  and it was the duplicate.
- **API keys live only in the settings file** (2026-10-20, the Author).
  `models.yaml` refers to a key as `${VAR}` (for example
  `${ANTHROPIC_API_KEY}`) instead of holding a copy, so each key is in
  one place and `certo init` never writes a key into a second file
  (`${VAR}` expansion added in 0.1.21; an unset variable leaves the model
  out instead of sending the literal text). A secret manager may replace the settings file later (TODO.md).
- **Python environment paths follow the execution platform.** Local
  Windows environments use `Scripts/python.exe`, `pip.exe` and a semicolon
  on PATH. Docker keeps Linux paths and a colon even on a Windows host.
  Existing Windows layouts can also be identified from their interpreter
  file, so portable tests exercise both layouts without replacing `os.name`.
  The test helper uses Python's installation scheme to locate site-packages.
- **A run that ends after its time budget is still checked** (0.1.22,
  the Author). The budget is checked only between runs, so the last run
  can end past it; the checks need no model, so they run once, with no
  fix attempt, and passing work is `verified` (with a limitation line).
  Failing or missing checks stay `budget_exhausted`, now with the check
  results; a run that ended in an error, or with checks off, is not
  checked. The task-list gate leaves a late finish with no open items to
  the checks. Why: three runs in the 0.1.15 local benchmark passed the
  hidden tests and were reported `budget_exhausted` unchecked.
- **An `inconclusive` rung climbs** (0.1.22, the Author; supersedes the
  0.1.17 rule that it climbs only when the rung changed no file). A model
  that wrote code but no tests (in the 0.1.17 escalation run, its test
  file was a tool call written as text) leaves the next model something
  to finish; the handoff asks it to add the missing tests. Of the two
  options (just climb, or climb and ask for tests first), the simpler was
  chosen; the handoff note covers the second. Two `inconclusive` rungs in
  a row stop the climb, so a project with nothing to check doesn't pay
  for every rung.
- **CLI LLM flags are checked after they are applied** (issue #11).
  `load_config()` used to require a model (and a key unless a base URL was
  set) before `override_llm()` saw `--model` / `--base-url`, so the flags
  alone could not start a run. `defer_llm_check()` skips those checks for
  the load; `ensure_llm_configured()` then checks the final values after
  `override_llm()`. Validation stays out of `override_llm` itself so
  catalog swaps that clear a key can still set a base URL in the same
  call. No flag and no setting still yields the same error as before.
- **Skills: official and third-party kept apart, managed by `certo
  skills`** (2026-10-22, the Author; supersedes `CERTO_SKILLS_DIR` and
  `./third_party_skills/` as places to keep skills). Official skills are
  Certo's own guidance, shipped in the package and checked with the
  benchmark; third-party skills are the user's choice, written or
  downloaded. They live in separate folders, and third-party ones only
  where git never sees them: `~/.config/certo/skills/` or
  `<project>/.certo/skills/`, not `.agents/skills/`, which a project may
  commit. Why: skills kept in folders relative to where `certo` runs ended
  up inside repositories (three downloaded skills in Certo's own `./skills`),
  protected only by `.gitignore` lines. `add` and `remove` need
  `--global` or `--project`: a skill landing in the wrong scope is easy
  to miss. A third-party skill may still replace an official one of the
  same name (that is how a project adapts `pytest-conventions`), but never
  silently. Skills are never suggested or installed by a model or
  automatically: a downloaded skill is untrusted text that goes into the
  agent's instructions, and each one that fires costs a local model
  context; selection at run time stays the SDK's deterministic matching.
- **The reasoning effort is shown as configured, `default` when unset**
  (0.1.22). Not the value the SDK ends up sending (`high` for most
  providers, nothing for Ollama), because that depends on the provider
  and on LiteLLM, and a guessed value in a record would be worse than an
  honest "default". Two rungs of one model at two efforts are told apart
  by the effort, so it is part of the merge key in the run summary and
  the benchmark's cost table. Results written before 0.1.22 say `not
  recorded`, never `default`.
- **`certo skills`: how a third-party folder is laid out** (0.1.22).
  Skills sit at the folder's top level only (`<name>.md`,
  `<name>/SKILL.md`) and are loaded item by item: the SDK's
  `load_skills_from_dir` `rglob`s, and the git cache in the same folder
  holds whole repositories. A skill added from a file or folder is on at
  once (the user chose it, as with the old `./skills`); one from git keeps
  the old rules, off until enabled, in the folder's own
  `skills.lock.json`. Both kinds are treated as untrusted text (inline
  commands escaped, `.mcp.json` ignored). `--project NAME` means a project
  in `CERTO_PROJECTS_DIR`, as for a run. The old folders are read between
  the official skills and the global ones, as before; a downloaded skill
  there still can't replace an official one.
- **`certo skills --project .` is the current folder** (the Author,
  2026-10-22): the folder a run without `--project` works in
  (`CERTO_WORKSPACE`), so its `.certo/skills/` can be managed too. Any
  other name is still a project in `CERTO_PROJECTS_DIR`.
- **Select a project path before checking configuration; create it only
  after the checks pass** (issue #26). Model files may live in an existing
  project folder. Deferring creation avoids rollback and leaves existing
  folders and the Certo-created registry untouched on configuration errors.
- **The old skill folders are gone, their settings warn** (after 0.1.22,
  as announced in its release notes; supersedes "the old folders are
  read" above). `./skills`, `./third_party_skills/` and `certo-admin
  skills` are removed. A `CERTO_`/`HARNESS_` setting for them that is
  still set logs one warning naming it, so a user's skills don't drop out
  of a run unnoticed; the folders themselves aren't looked for, since a
  project's own `./skills` may be unrelated. `.gitignore` still ignores
  both folders (the Author, 2026-10-23): users may still drop skills
  there, and the rule from "Skills: official and third-party kept apart"
  stands, that only the official skills in `builtin_skills/` are ever in
  git.
- **Benchmark grading for Go, Rust and Node with packages** (0.1.23,
  Phase 1.1 of the plan). The language comes from the hidden test files'
  names, as before. Go hidden tests are a package of their own in
  `.certo_hidden_tests/`, importing the solution by module path: black-box,
  and no clash with the agent's test names. Rust ones must sit in
  `tests/` (Cargo finds test targets nowhere else), so they are copied
  there with a `certo_hidden_` prefix. Only hidden tests run, so the
  agent's own failing tests never change the score. A package install
  that fails, and hidden tests that run nothing, are `error` (could not
  grade), as a failed pytest install already was: a network outage must
  not read as the model's failure.
- **Task set version 2 grows in place** (2026-10-23, Phase 1.2). The
  larger tasks join the nine small ones in `benchmark_tasks/`, and
  `VERSION` went to 2 with the first of them, `ledger-transfers`; the
  set's hash pins its exact content until baseline v2. Version-1
  baselines are reproduced by listing their nine tasks, not by keeping
  a second folder. A larger task is original code written for the
  benchmark (no copied repository, so no license question), and its
  hidden tests are checked against wrong variants of the reference
  before it ships.
- **A program that stops with its usage line has started** (2026-10-23,
  found by the `ledger-transfers` cloud run). The no-argument run of each
  Python entry point passes on exit 2 with a line starting `usage:`
  (argparse, click). Only that check allows it, and only that pair: exit
  1, or exit 2 with no usage line, still fails. Why: the check proves the
  program starts; failing a correct CLI made the fix attempt change
  correct behaviour, the opposite of golden rule 6's intent.
- **The Rust v2 task uses the standard library only** (2026-10-23). The
  plan's "Rust CLI with subcommands" is `todo-deps`, with no crates: the
  agent's run and the grading stay offline and deterministic, and Rust
  1.58 (the oldest toolchain it is checked on) builds it. Its hidden
  tests run only the built binary (`CARGO_BIN_EXE_todo`) with their own
  `TODO_FILE`, so they don't constrain the code's structure. Tasks that
  need packages (React, Go with SQLite) come later, when grading's
  network use is decided.
- **Task set v2: one networked task, the rest offline** (the Author,
  2026-10-23). Of the last two v2 tasks, React + API uses packages, with
  a lock file in the starter so grading installs exact versions
  (`npm ci`); the Go REST API uses the standard library only. Why: one
  realistic task with packages, while most of the set stays offline and
  deterministic. A failed download is a grading `error`, never the
  model's failure.
- **`room-bookings`: React without JSX, two pinned packages** (2026-10-23).
  `react` and `react-dom` 19.0.0 only (three packages with `scheduler`,
  none with install scripts), in a lock file with integrity hashes;
  components use `React.createElement`, so there is no build step and no
  Babel, Vite or jsdom tree of hundreds of packages. Hidden tests render
  with `react-dom/server` and call the API on `127.0.0.1`. The lock file
  was made in a throwaway `node:22.11.0-alpine` container with
  `--ignore-scripts`, mounting only a scratch folder.
- **Go and Rust: zero tests is `skipped`, by counting** (2026-10-23, found
  building `todo-deps`). Unlike `node --test` (PR #28: one zero-test
  summary line), "no tests" is a fact about the whole output: `go test`
  prints a line per package, and `[no test files]` next to an `ok` line
  is normal (`cmd/server`); `cargo test` prints a result line per target.
  So `CheckSpec.count_tests` counts what ran, packages with an `ok` line
  for Go and passed + failed over every `test result:` line for Cargo,
  and 0 makes a successful run `skipped`. Kept apart from #28's
  `no_work_markers` (and away from its lines) so both merge.
- **A baseline per release is optional** (the Author, 2026-10-23;
  supersedes "a baseline for every release" in ROADMAP and the project
  review). A full baseline takes hours on a local model, so the Author
  decides per release whether to run it, and minor releases may skip it.
  Unchanged: working agreement 2 in CLAUDE.md, so a change aimed at weaker
  models is still benchmarked on a local and a cloud model before
  release; a session never starts a long or costly benchmark run without
  the Author's go-ahead.
- **Windows portability follows the execution platform** (2026-10-24,
  PR #29). Local Java verification uses `mvnw.cmd` and `gradlew.bat`;
  Docker keeps the Unix wrappers. A failed run on another Windows drive prints an absolute
  status path when a relative one cannot be formed. Tests compare native
  paths, read UTF-8 reports explicitly, and control tool availability when
  testing plan discovery. Symlink tests skip only Windows privilege error
  1314; directory-containment checks also exercise Windows junctions. Unix
  mode assertions stay on macOS/Linux because `chmod` does not set Windows
  ACLs; the docs now state that limit instead of promising mode `600` there.
- **Claude Code skills for developing Certo come from `anthropics/skills`,
  pinned, by a script** (2026-10-24). `scripts/fetch_claude_skills.py`
  (in git) lists the skills and a commit; the downloaded files go to
  `.claude/skills/` (git-ignored), so contributors get the same skills
  and the repo carries no third-party skill copies. Only skills the
  current work needs: `skill-creator` (built-in skills) and
  `webapp-testing` (web tasks, run-the-app verification); `mcp-builder`
  waits for the MCP server. Separate from Certo's own built-in skills.
- **When a full baseline is worth it, and running it in slices** (the
  Author, 2026-10-24; refines "a baseline per release is optional"). A
  full baseline when something changes how the agent works in general:
  prompts or built-in skills, verification rules, escalation, a new model
  or SDK version, a new task set version. Otherwise a targeted run (the
  tasks the change touches, one or two repeats, a cost cap) is enough,
  including for working agreement 2. The 0.1.23 baseline took 3h10m in
  the cloud and about 10-11 hours locally, so a full one is run in
  slices, one night each: the same benchmark file and `--out`, stopped
  in the morning and continued with `--resume`, so one report covers
  every night.
- **A generated project's agent files are only the ones inside its
  folder** (the Author, 2026-10-24). Certo's own `CLAUDE.md` and skills
  are for developing Certo; a generated project gets the skills Certo
  chooses and copies into it. So for a workspace inside
  `CERTO_PROJECTS_DIR`, the `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`,
  `.cursorrules` and skill folders the SDK finds at the root of a git
  repository around it are turned off (`disabled_skills`); its own files
  still count. An existing folder outside `CERTO_PROJECTS_DIR` keeps the
  SDK's behaviour: there the repository's files describe the code being
  worked on (as other coding agents read them).

- **A downloaded skill's links: skip the ones inside, refuse the ones
  that leave** (the Author, 2026-10-24). Every link used to be refused,
  which blocked most of OpenHands' catalog (`.claude-plugin` and
  `.codex-plugin` link to the skill's own `.plugin`). A link that resolves
  inside the skill folder adds nothing (its target is copied on its own),
  so it is skipped and named; one that resolves outside could pull in
  files the user never saw, so it still stops the install. Installed
  skills still contain no links, so the integrity check is unchanged.
- **Independent tests (Phase 1.5), first version** (the Author,
  2026-10-24). Opt-in (`--independent-tests`, `CERTO_INDEPENDENT_TESTS`).
  Written **before the build**, from the task text only, by a separate
  short conversation in an empty scratch folder (file editor only): it
  can't copy the builder's mistakes. **The same model** as the builder
  writes them by default (rung 1 with `--escalate`; one set judges every
  rung); an option names another. The writer tests only what the task
  states and writes nothing when the task names no interface or no
  language, so vague tasks report "none" instead of false alarms. The
  tests stay outside the project during the build (the run folder, not
  `.certo/`, which the agent can read); after the verdict they are copied
  in, run with the bench graders (Python, Node, Go, Rust; other languages
  "not available"), and removed. **Report only:** a line under the
  verdict and the run record; verdict and exit code unchanged (the
  2026-10-22 rule). Measured by a bench arm option against hidden tests:
  catch rate on runs that fooled Certo, false alarms on correct ones,
  cloud no worse (Phase 1's exit).
- **OpenHands plugins: check and stop, not filter** (the Author,
  2026-10-24). The SDK loads ambient plugins (skills, MCP, hooks) into
  every local conversation with no switch. Filtering would mean patching
  an SDK function; warning would leave hooks running. So Certo calls the
  SDK's own discovery before a local run (CLI, server, bench) and doesn't
  start on a user plugin (`~/.agents/plugins`, `~/.openhands/plugins`,
  installed) or a project plugin from outside a generated project's
  folder. An existing folder keeps its repository's plugins, as it keeps
  its `AGENTS.md`. Docker runs aren't checked (no user plugins in the
  container). Cost: a user of OpenHands' own plugins moves them aside
  while using Certo.
- **The independent-tests writer also reads the project before the build**
  (the Author, 2026-10-24; supersedes "from the task text only" in the
  Phase 1.5 entry). Seen live: on `ledger-transfers`, a writer with the
  task text alone rightly refused (the task refers to existing code it
  couldn't see). It now gets a read-only copy of the project as it is
  before the builder starts (`project_before/`: no `.git`, environments,
  packages, build output or `.certo/`; 200 KB per file, 5 MB in all),
  which keeps it independent of the builder's work. Absolute paths in
  its instructions: with a relative `tests/` it wrote into the copy's own
  `tests/` folder. First live result with `claude-haiku-5-5`: 15 tests,
  15/15 on the reference solution, failing on the starter, $0.014.
- **Independent tests in runs: what a first version leaves out** (2026-10-24,
  within the Phase 1.5 decisions). Not on `--resume` (the project already
  holds earlier work, so it isn't "before the build"); not under Docker
  (the tests run on this computer); not in server mode (a stored task
  result has no field for it: five storage backends). Failing tests are
  named under the report line, and with `CERTO_ARTIFACTS_DIR` the tests
  are kept in the run's records folder, never in the project, where a
  later task's agent could read them. Both came from the first live runs:
  two false alarms nobody could have checked otherwise.
- **Plugins: chosen by Certo, copied into the project** (the Author,
  2026-10-24; plan, not built yet; extends "Certo doesn't start while
  OpenHands plugins would load"). Plugins come in through Certo's own
  library, like third-party skills, never from ambient folders: pinned
  by source and hash, copied into the project's `.agents/plugins/`,
  where the SDK already loads them as the project's own, so there's no
  SDK patch and the existing check still refuses the rest. Guidance
  parts (skills, commands, agents) install directly; parts that run code
  (hooks: shell commands on agent events; `.mcp.json`: started server
  processes) need explicit consent at install. No blanket "trust my
  user plugins" setting: the SDK reads those folders for every run and
  they can't be scoped or pinned. Each run names the plugins and hashes
  that shaped it.
- **Independent tests are measured by replaying saved bench projects**
  (2026-10-24; replaces the planned bench arm as the first measurement).
  Fooled runs are rare (0 in 78 in the 0.1.23 baseline), so new builds
  would mostly measure false alarms. The writer writes from task and
  starter as in a real run; its tests run on every saved project whose
  hidden-test result is known (379), plus reference and starter. Only
  writing costs (Haiku, 39 sets: $0.32). Result: wrong tests appear in
  one set of three, real bugs in all three, so the next step is voting
  over three sets, not one set's verdict.
- **Independent tests: three sets, 2 of 3 to fail** (the Author asked for
  three writers, 2026-10-24; from the replay). Default
  `CERTO_INDEPENDENT_TESTS_SETS=3` (1 to 5); `failed` needs most sets,
  one failing set of three is `split`, a set that can't run doesn't count
  as failing. Writers run at the same time for a cloud model, one by one
  for a local one (a local server answers one request at a time). Still
  report only: a live `ledger-transfers` run showed all three sets
  sharing one misreading invited by the task's wording, so the vote
  removes random wrong tests, not shared ones.
- **`ledger-transfers`: the sign alone decides the side** (the Author,
  2026-10-25). The task's sentence "the outgoing amount is negative" led
  most independent-test writers to treat "outgoing" as a role given by
  name. The rule is unchanged, so the task set stays version 2; its hash
  changes, so runs from before this aren't compared with later ones
  automatically.
- **The budget stops a run in progress** (2026-10-25, from the 0.1.23
  baseline's 2h53m run). A watcher thread pauses the conversation at the
  deadline and sets the SDK's own foreground terminal cap
  (`OH_RUNTIME_IDLE_TIMEOUT_SECONDS`) to the time left, instead of
  wrapping the terminal tool: no copy of SDK code, and the SDK already
  tells the agent how to work under the cap. A bug fix, so no version
  bump; the cap is process-wide, so concurrent server runs share the
  nearest deadline (stricter, never looser).
- **Changed check files are reported, not judged** (2026-10-25, from a
  Reddit comment that `verified` overstates what passing checks show).
  Kept the name `verified` (exit codes, scripts, reports) and closed the
  gap instead: test files and check settings are copied before the run,
  and a `verified` run lists those the agent changed or deleted, with
  lines removed and added. New files aren't listed. The verdict stays,
  because tasks often ask for test changes; deciding when a change
  should downgrade it needs bench numbers first.
- **Changed check files stay report only, with rewritten lines counted
  apart** (2026-10-25, from the count on 379 saved bench runs). No run
  removed a test line or deleted a test; the 8 fooled runs changed no
  check file. 30 `inventory-fix` runs showed "1 line removed" only
  because they extended the test file's import, so a line rewritten in
  place is now "changed", and "removed" means lines really gone.
- **`certo bench --stop-at` takes a local clock time** (2026-10-25).
  `--stop-at HH:MM` (24-hour; tomorrow if already past today) stops
  starting new runs, and the run in progress finishes. A clock time
  fits the use (a baseline in nightly slices with `--resume`) better
  than a duration or a run count, and killing the run in progress
  would waste it.
- **Phase 1's live measurement is one cloud arm; local arms run at night**
  (2026-10-25, the Author). The catch rate of independent tests rests on
  the replay over saved projects (7 of 8 fooled runs, from five models).
  A new `qwen3.8` arm would add almost nothing: 2 fooled in 154 saved
  runs, 0 of 39 on task set v2, and it would write its own tests, which
  is high-effort work it's kept off. `qwen3-coder` is dropped. The live
  run is Haiku with independent tests on, 13 tasks × 3, for extra time,
  cost and false alarms on live builds. Local models are slow: their
  runs go into night slots (`--stop-at`, `--resume`), never the day.
- **Independent tests change the verdict only when asked** (the Author,
  2026-10-25, from the 0.1.24 numbers: 7 of 8 fooled runs caught on saved
  projects, 1 of 38 right live runs failed by a wrong test). Default
  stays report only; `--independent-tests-strict`
  (`CERTO_INDEPENDENT_TESTS_STRICT`, turns the tests on) makes a
  `verified` run with a `failed` result (most sets) end
  `independent_failed`, exit 1. A new verdict, not `failed` or
  `acceptance_failed`, so scripts can tell it apart. `split`, `none` and
  errors never change it. Applied last, after the acceptance checks.
  Not sent back to the agent as a fix attempt: that would show the
  builder the tests, and a wrong test would push it to break right work.
  With `--escalate` it doesn't climb (the tests run once, after the last
  rung).
- **The model call is capped at the time left** (2026-10-25; finishes
  "The budget stops a run in progress"). The SDK reads `LLM.timeout` on
  every attempt, so the deadline watcher lowers it to the time left
  (plus one second) and, past the deadline, sets a `retry_listener` that
  re-raises, ending the SDK's retries. Mutating the conversation's own
  LLM (restored after) instead of wrapping its calls: no copy of SDK
  code. A call cut this way past the deadline is the budget's doing, not
  a provider failure: it ends the run without a model switch, and the
  work is still checked once (`verified` or `budget_exhausted`, never
  `stuck`). A bug fix, no version bump.
- **Checkpoints: Certo's own git repository in `.certo/checkpoints/`,
  rollback by hand only** (the Author, 2026-10-25; Phase 2.3). A
  repository whose work tree is the project, with its own index and no
  global or system git config, works in any folder and never touches the
  user's repository (no commit, branch, stash or index change), which a
  ref inside the user's repository couldn't promise. Snapshots before the
  agent, at every check run (the `on_verification` hook, so every fix
  attempt and rung) and at the end, skipped when nothing changed; the
  project's `.gitignore`, environments, caches and files over 10 MB are
  left out, so a snapshot stays small. Only when the run keeps state
  (CLI), like the rest of `.certo/`. `certo rollback N` snapshots the
  current files first, so it can be undone. No automatic rollback and
  no restart mode yet: both change agent behaviour and need benchmark
  numbers first.
- **Certo learns the context window, from Ollama itself when needed**
  (2026-10-25, Phase 2.4). LiteLLM reports no window for an Ollama model
  (verified: `None` for `ollama/qwen3.8:27b`, though `/api/show` says
  262,144), and Ollama cuts an overlong prompt silently, so neither the
  SDK's 16K check nor its token-based condensing could work locally.
  Certo loads the model with an empty `/api/generate` and reads
  `context_length` from `/api/ps` (the window the server really gives,
  131,072 on the benchmark machine), cached 10 minutes.
  `CERTO_LLM_CONTEXT_TOKENS` / `context_tokens` set it instead; for
  Ollama it is sent as `litellm_extra_body={"options": {"num_ctx": N}}`
  (verified live: the server loaded the model at that size), so a user
  needn't restart Ollama. The SDK gets `max_input_tokens` = the window
  less a quarter (at least 4,096) for the answer, never under 16,384.
- **The SDK's condenser, for every model, only near the window**
  (2026-10-25, Phase 2.4). `LLMSummarizingCondenser` with the agent's own
  LLM (as the SDK's presets do, so its cost is counted), `keep_first=4`
  and `max_size` out of reach, so only its token trigger (the SDK's
  `max_input_tokens`) and a provider's context-exceeded error make it
  summarize. A run that fits keeps its whole history: nothing changes on
  a cloud model with room to spare, which is why it isn't gated by tier.
  The SDK allows a changed condenser on resume (only removed tools
  break it). Each condensation is announced and counted in the run
  summary and the bench record. `CERTO_CONDENSE=no` turns it off.
- **`npm test` that ran no tests is `skipped`, read from its summary**
  (2026-10-25, #23). The same `count_tests` hook as Go and Cargo:
  `# tests N` / `ℹ tests N` (`node --test`, TAP and spec reporters) and
  Jest's or Vitest's `No tests found, exiting with code 0`. Output it
  doesn't recognise returns -1, so the exit code decides as before: a
  custom script is never turned into "no tests" by a guess.
- **`CERTO_MAX_TASK_COST` limits every run, during the run, ending
  `cost_exhausted`** (2026-10-25). The Author chose to reuse the
  escalation setting (one limit, not two near-duplicates), a new verdict
  (a script can tell money from time; escalation doesn't climb on it) and
  a watcher during the run rather than a check between retries (one long
  agent run could otherwise spend without bound). `cost_limit.py` reads
  the conversation's SDK metrics every 2 s and calls `pause()`, like
  `deadline.py`; the call under way is paid, so it is let finish (overshoot:
  the calls since the last reading; live, $0.0065 on a $0.004 limit). The limit counts the independent tests and earlier
  rungs; a resume starts from the conversation's own spent cost, so it
  gets a fresh limit, like the time budget. Checks still run once after
  it, as after the time budget: they cost nothing.
- **A bench `auto` strategy, the Phase 1.3 hold lifted** (2026-10-25,
  the Author). It runs `stream_task` with `model_selection="auto"` and the
  benchmark's own catalog, narrowed to the arm's `models` (a new
  `model_catalog` argument, so the files aren't read again and an arm can
  limit the candidates). The plan's likely cost counts only the model
  each task's profile ranks first. `ModelDecisionRecord` gained
  `chosen_name` (the plain catalog name; `chosen` is a label with the
  effort), because the benchmark looks the model up.
- **Milestone mode: the Author's three decisions** (2026-10-25, before
  the design). (1) Who splits: both. Milestones written in the task file
  are used as they are; otherwise Certo plans them. With `--interactive`
  it shows the plan and asks; without it, Certo decides alone (as
  `--auto-model` does), saves the plan in `.certo/` beside `STATUS.md`,
  and `--resume` continues that plan. The task-file form is built first.
  (2) Each milestone passes the project's checks plus the acceptance
  checks written in it; independent tests per milestone only with
  `--independent-tests`. (3) A failed milestone gets the usual fix
  attempts, then escalation when a ladder is set, then stops; earlier
  milestones are kept, `--resume` continues, and the failed milestone's
  changes stay in the folder with a checkpoint before it, so
  `certo rollback` can undo them by hand (manual rollback, as decided
  for checkpoints).
- **Escalation restart mode is a setting, off by default**
  (2026-10-25). `CERTO_ESCALATION_HANDOFF=continue|restart`, and
  `handoff:` on a bench escalate arm, so the two can be compared before
  either becomes a per-ladder option or the default (unmeasured). Restart
  takes an `always` "before the agent" checkpoint even when checkpoints
  are off (library, bench), then before each later rung that changed
  files calls `checkpoints.rollback`, which keeps the previous rung's work
  as "before rollback". The handoff note still lists what the previous
  model did and its failing output, marked as undone. Without git it
  continues, with a notice. Bench workspaces leave out
  `.certo/checkpoints`.
- **Bench arms can set `max_task_seconds`** (2026-10-26). Any strategy;
  an escalate arm's budget covers all its rungs, as
  `CERTO_MAX_TASK_SECONDS` does. Left out of params at the default, for
  `--resume`. Needed to give a slow local arm more time than the cloud
  arms in one benchmark (Phase 2 exit proof).
- **The test writer writes calculations, not computed numbers**
  (2026-10-26). One rule in `WRITER_INSTRUCTIONS`, measured on a replay
  (`writer-arithmetic-0.1.25.md`): wrong sets 11/65 → 0/65, no real catch
  lost. Its example must not be any bundled task's answer: the first
  version used `2 * 3600 + 5 * 60 + 10` (`duration-parser`'s) and every
  set copied it, so that run was discarded; the example is now
  `12 * 4 + 3`. Behaviour changes only with `--independent-tests`.
- **A small context window is a warning set by the user**
  (2026-10-26, the Author). `CERTO_CONTEXT_WARN_TOKENS` (default 32768,
  the window the context benchmark ran well at with condensing; `0` =
  off): a notice at the start of a run and of each rung when the known
  window (set, or asked from Ollama) is smaller; the run goes on. Certo
  can't tell a task's size in advance, so a threshold the user sets is
  more honest than a guess. Cloud windows aren't checked (unknown to
  Certo, and far larger). The 16,384 refusal stays (the SDK's minimum).
- **Tool calls written as text get a reminder, on by default**
  (2026-10-27). When a run FINISHES on a text message that is a call to
  one of the agent's tools, Certo sends it back (`CERTO_TOOL_CALL_REMINDERS`,
  default 3, `0` = off; bench arm option `tool_call_reminders`). Gated by
  the model's own behaviour rather than a tier: the detector, replayed on
  every saved transcript, fires on 68 final messages, all from qwen3.8,
  qwen3.6 and devstral, and on none of 178 cloud runs, so a model that
  makes real calls never pays for it. Chosen over the SDK's prompt-based
  tool calling (`LLM.native_tool_calling=False`), which would change every
  call of a model that mostly makes real ones, and add tool examples to
  a 32K context. Cause not settled (Ollama's template or parser vs the
  model): the reminder works either way. Benchmark before release: a
  local arm with and without, and a cloud check.
- **Old `task_profiles:` / `escalation:` sections in `models_list.yaml`
  are refused, not ignored** (2026-10-27, as planned at 0.1.20: read with
  a warning "a version or two"). Ignoring them would silently change a
  user's ladders and profiles; an error names the file to move them to.
  Refused even when the section's own file exists, so there is one place
  for each.
- **Bench arms can turn official skills off (`skills_off`), with no
  setting** (2026-10-27). Every new skill must be measured on a local
  and a cloud model, and nothing could run "without it" before. Names
  are checked against the official catalog (a typo would silently
  measure nothing). Only the official layer is filtered: a third-party
  skill of the same name replaces it and stays. Not a user setting yet:
  turning official skills off for users is a separate TODO item with
  its own design (globally or per project).

- **The tool-call reminder stays on by default, though it saved no run**
  (2026-10-27, after `docs/benchmark/reminders-0.1.26.md`). qwen3.8 made
  one real call after 4 of 6 reminders, then went back to text: both
  runs still ended `inconclusive`, only later. Haiku got none and passed
  13/13. Kept on because it costs a model that makes real calls nothing
  and shows the failure in the conversation; not raised above 3, since
  more reminders only add time. The "works either way" hope in the
  entry above didn't hold for qwen3.8.

- **`testable-interactive-apps` is keyword-triggered, and asks for tests
  the task didn't** (2026-10-27). An interactive program has no path to
  trigger on, and the gap is the agent's: qwen3.8 solved `hangman-cli`
  3/3 but wrote no tests, so 0/3 `verified`. Asking for tests is what
  "verifiable" needs (golden rule 7). Triggers kept to six words; on the
  bundled set only `wordle-score` matches ("game").

- **Milestone mode: the design** (2026-10-29, the Author chose the four
  open points; builds on the 2026-10-25 entry above).
  - *Form, opt-in:* `certo --milestones task.md`. Each `## Milestone N:
    title` heading starts a milestone; text before the first is shared
    context. A milestone may hold one fenced `acceptance` block with the
    same JSON as `--acceptance-checks`. Without the flag a task file is
    sent as it is, so no existing task changes meaning. A file with no
    milestone heading, or a malformed block, is refused before any model
    call.
  - *A fresh conversation per milestone:* the agent gets the shared
    context, the titles of the milestones done, and the current one in
    full. Keeps a 32K local model's context small; the agent reads the
    files for the rest.
  - *Limits per milestone:* `CERTO_MAX_TASK_SECONDS`, `CERTO_MAX_TASK_COST`
    and `CERTO_MAX_ITERATIONS` apply to each milestone, as to a task
    today. The run summary gives the total.
  - *Checks:* each milestone runs the project's checks plus the
    acceptance checks of every milestone so far (file checks are cheap;
    an earlier one breaking is a regression). `--acceptance-checks`
    applies to the last milestone.
  - *Order of a milestone:* checkpoint "before milestone N", the run with
    the usual fix attempts, verdict. Only `verified` starts the next
    one. Any other verdict stops the task with that verdict and exit
    code, reported as "milestone N of M"; earlier work is kept and
    nothing is rolled back.
  - *State:* `.certo/milestones.json` keeps the plan (parsed from the
    file at the start) and each milestone's verdict; `run.json` stays
    the current milestone's run; `STATUS.md` gains a milestones list.
    `--resume` continues the first milestone not `verified`, from its
    saved conversation, using the saved plan: an edited task file doesn't
    change a plan in progress (start again to change it).
  - *Verdict of the task:* `verified` only when every milestone is; no
    new verdict or exit code.
  - *Later steps, before Phase 3 counts as done:* escalation per
    milestone (today `--resume` refuses `--escalate`); independent tests
    per milestone; a bench arm option so one task runs as milestones
    against the same task in one go. Certo planning the milestones
    itself (decision 1) comes after the task-file form. Server mode: not
    now.

- **Milestone plan file keeps no milestone text or checks** (2026-10-29,
  the Author's choice after a live Haiku run read `.certo/milestones.json`
  and reasoned from its acceptance checks). The file holds the task
  file's path, a fingerprint, titles and verdicts; `--resume` reads the
  task file again and refuses it when gone or edited. Supersedes the
  "keeps the plan" line of the design entry above. So `--milestones`
  needs a local file (no text, no URL). The loop lives in the CLI, one
  `run_task` per milestone, so the runner stays unchanged.

- **Milestones with a ladder and independent tests** (2026-10-29, the
  Author's three choices). Each milestone starts on rung 1 (climb only
  when that milestone needs it). `--resume --escalate` is allowed after
  `--milestones`: the milestone restarts on rung 1 in a fresh
  conversation with `STATUS.md`'s record, since a resume continues one
  model's conversation and can't climb; a single run's resume still
  refuses `--escalate`. Independent tests are written per milestone from
  its text; earlier milestones' sets aren't re-run (they'd need keeping);
  a resumed milestone gets none, as any resume.

- **A new milestone gets what the last one left** (2026-10-30). Each
  milestone after the first gets the project's file list with sizes
  (Certo's) and the agent's last `finish` summary (marked not checked),
  instead of only the titles. Reason: in the 64K local benchmark, new
  milestones spent their 40 minutes reading the folder and planning
  again (docs/benchmark/milestones-64k-0.1.27.md). Deterministic and
  free (no model call to summarize); a fresh conversation stays, so the
  context doesn't grow with each milestone. On by default in milestone
  mode, which is experimental; measured on a cloud and a local model
  before release (working agreement 2).

- **A newer version is announced in one line, never asked about**
  (2026-10-31). `certo` prints "Certo X is out (you have Y). To update:
  <command>" at the end of a command, with the command for how it was
  installed (`uv tool`, `pipx`, `pip`); it doesn't offer to update.
  Reason: a question would block unattended runs, and Certo can't know
  for sure which installer to run (pip does the same). At most one
  PyPI request a day, in the background, only on a terminal, not in CI
  or `certo bench`; `CERTO_UPDATE_CHECK=0` turns it off.

- **`python-environment` by keyword, `node-project-setup` by path**
  (2026-10-31, the Author's call to add both now, before a task shows
  their gap). The Python rules matter before any file is edited (the
  first `pip install`), so they fire on packaging words in the task;
  the words chosen match none of the bundled benchmark tasks
  ("dependencies" left out: three Node tasks say "no dependencies").
  The Node rules are about `package.json` itself, so they fire when the
  agent touches it, which the Node benchmark tasks do. Both are measured
  with a `skills_off` arm on a local and a cloud model before 0.1.27 is
  released (working agreement 2).

- **The MCP server: every command, on a shared core** (the Author,
  2026-10-31; built in 0.2, after the Phase 3 exit). Supersedes the
  one-line "MCP server for editors" idea. The design:
  1. **A shared core first (step 0).** A `certo.api` layer: one function
     per command, a typed request in, a typed result out, no printing
     and no prompts. The CLI, `certo-server` and the MCP server become
     thin layers over it. Reason: `cli.main` mixes flag parsing, logic
     and printing, and `server.py` has its own run path; an MCP server
     on top would either parse terminal text or be a third copy.
  2. **One result format, also as `certo --json`.** A versioned JSON
     result (verdict, checks, failing tests, files changed, cost,
     models, milestone states) returned by MCP, REST and a new `--json`
     flag. Reason: a wrapper, a CI script or the GitHub Action can use
     the CLI without MCP, and the three never disagree.
  3. **Two tool sets.** `certo-mcp --tools core` (run a task, run
     status, verify, check) and `--tools all` (every command, for
     wrappers). Reason: a client puts every tool's description in its
     model's context; ~25 tools crowd an editor's model, local ones
     most. Every tool carries MCP's read-only/destructive hints, so a
     client confirms `rollback`, `delete_project` and `purge`.
  4. **Long commands are runs.** `run_task`, `verify` and `bench` return
     a run id at once; `run_status`, `run_events` (since a cursor) and
     `run_cancel` follow it, with progress also as MCP notifications
     (polling always works). Cancel stops the agent cleanly and keeps
     the checkpoint, so `--resume` works after it. One run per project
     folder at a time (a lock), different folders in parallel, one
     `bench` at a time.
  5. **What is read is a resource, not a tool.** A project's
     `STATUS.md`, `RUNS.md`, run transcripts and bench `results.md` as
     MCP resources (`certo://projects/<name>/status`), which clients
     can show and watch.
  6. **The client limits the folders.** Certo works only inside the
     client's MCP roots (or `CERTO_PROJECTS_DIR` when it sends none).
     Questions Certo asks a person (confirm mode, escalation choice,
     `init`) are arguments or MCP elicitation; a client that can't
     answer gets the default that needs no answer. stdio first; HTTP
     only with authentication, which is the Author's item (server
     authentication).
  7. **Later, to check first: the client's model as Certo's model**,
     through MCP sampling: Certo would run on the editor's model with
     no key of its own. Needs a model adapter beside LiteLLM, and
     sampling with tool calls verified in clients; not in the first
     version.
  Kept from the earlier plan: every command in
  `docs/reference/commands.md` has a tool, and a test fails when one
  doesn't. Verify the MCP Python SDK (and spec features such as
  elicitation, roots and long-running tasks) before use (golden rule 2).

- **`node-project-setup` fires on words, not on `package.json`**
  (2026-10-31; supersedes "by path" in the entry above). Path rules fire
  only when the file editor touches the file (ARCHITECTURE.md), and in 9
  Haiku runs on the Node tasks it never did: the agent read
  `package.json` with `cat`, and `npm init`/`npm install` change it from
  the terminal. Triggers: node, node.js, nodejs, npm, javascript,
  typescript; they match the four Node benchmark tasks and nothing else
  bundled. "node" can also match an unrelated "node" (a tree's); kept,
  since a stray Node rule costs a few hundred tokens.

- **The model files are enough for `--escalate` and `--auto-model`**
  (2026-10-31, the Author's OK; supersedes "`CERTO_LLM_MODEL` must still
  be set" in the model-file docs). In those modes every model and its
  key come from the model files, so the CLI loads the settings with the
  model check deferred and runs it only for a plain run. Found live: a
  user with only model files got a configuration error asking for a
  model the ladder would never use.

- **Phase 3 is closed on the smaller app task** (the Author,
  2026-10-31). The exit was an app-sized task `verified` in milestone
  mode on a local model. Four spreadsheet runs on qwen3.8 got at best
  through milestones 1-3 of 5, so a smaller app was added (`expenses`,
  apps-2: entries, totals, JSON files, a command line; 80 hidden tests):
  `verified` in 2 of 3 runs, 80/80 hidden, no run fooled. The
  spreadsheet on a local model stays open in `TODO.md`. This closes the
  project review's plan; the next release after 0.1.27 is 0.2, which
  starts the MCP server.

- **Tool-call reminders are counted in a row** (the Author, 2026-10-31;
  supersedes "at most N per run" in the 0.1.26 entry). A real tool call
  after a reminder starts the count again. Found in
  `docs/benchmark/expenses-0.1.27.md`: qwen3.8 slipped 4 times in 5 tries
  with a real call between, and the per-conversation count stopped it
  with 31 minutes left. The limit is for a model that never recovers;
  one that recovers keeps going, still bounded by the time, cost and
  step limits. Cloud models never get reminders, so they can't change.

- **The project review is closed** (the Author, 2026-11-01, with the
  0.1.27 release). Its plan is done (Phase 3 closed 2026-10-31). From
  now on `TODO.md` and `ROADMAP.md` lead; the review file is kept only
  as a private record.

- **The MCP server is `certo mcp`, over stdio, with no authentication**
  (the Author, 2026-11-01; supersedes `certo-mcp` in "The MCP server:
  every command, on a shared core"). A subcommand, not a separate script
  and not a mode of `certo-server`: client setups stay simple (`uvx
  certo mcp`), it shows in `certo --help`, and `certo-server` stays
  HTTP. On stdio, stdout belongs to the protocol, so every other line
  (banner, update notice, logs) goes to stderr. stdio needs no
  authentication: the client starts the process as its own user and
  nothing listens on a port (the MCP spec's authorization is for HTTP).
  What it needs instead: work only inside the client's roots, the
  destructive hints, no key in any result, event or resource (tested),
  every run inside its time, cost and step limits, one run per project
  folder. HTTP comes only with authentication (the Author's item),
  likely as `/mcp` inside `certo-server`.

- **0.2 comes in slices** (the Author, 2026-11-01). 0.2.0 is the first
  usable slice: `certo.api` for running a task, `verify`, `check` and a
  run's status; the JSON result and `certo --json`; `certo mcp` with the
  core tools; a guide with a live run to `verified`. Each later 0.2.x
  moves more commands onto `certo.api` and gives them tools, until
  `--tools all` covers every command. Reason: something usable ships
  early, and each step is reviewed on its own, instead of weeks with
  nothing released.

- **The MCP server uses no deprecated MCP feature** (the Author,
  2026-11-01; supersedes the roots, elicitation and sampling parts of
  "The MCP server: every command, on a shared core"). The 2026-07-28
  spec deprecates roots, sampling and logging (SEP-2577), and moves
  questions to the person into multi-round-trip results; `mcp` 2.2.0
  fails `list_roots` on a new connection (ARCHITECTURE.md). So:
  1. The folders are limited by `CERTO_PROJECTS_DIR` and `certo mcp
     --root DIR` (repeatable); every tool takes a project inside them
     and refuses anything outside. The limit sits in the client's server
     setup, where the person sees it.
  2. No question to the person in 0.2: what Certo would ask is a tool
     argument with the default that needs no answer. The new question
     pattern waits until clients support it.
  3. No "client's model through sampling": the spec is removing it.
  4. Logs go to stderr only.
  Reason: nothing then depends on which spec version a client speaks.
  The user guide links the sources (SEP-2577 and the Python SDK's
  deprecated page), so a reader sees why roots aren't used.

- **`certo mcp` 0.2.0: the core tools, `verify` synchronous** (2026-11-01).
  Seven tools: `run_task`, `run_status`, `run_events`, `run_cancel`,
  `list_runs`, `verify`, `check_model` (named so it isn't read as "check
  the project"). `verify` answers in the call instead of being a run: it
  has no agent, so it's usually seconds; it becomes a run if long test
  suites hit clients' call timeouts. A tool needs `project` or `folder`:
  there is no default folder, since the client's working folder is
  unknown and may be the user's home. `run_task` carries the destructive
  hint: the agent can change or delete any file in the folder and run
  commands. Certo's own errors reach the client as tool errors with their
  message; others are hidden by the `mcp` package.

- **`certo mcp`: `verify` is a run; `rollback` needs `confirm`**
  (2026-11-01; supersedes "`verify` synchronous" above). `verify` returns
  a run id like `run_task`, with the same JSON result (verdict, checks), so
  a long suite never hits a client's call timeout; it can't be cancelled
  (each check has its own limit). `rollback` without `confirm: true` only
  lists what it would change, so one tool call can't throw work away even
  in a client that doesn't ask about destructive tools; it is refused while
  a run works in the folder.

- **`model_decisions` go in the JSON result, not a server column**
  (2026-11-01). How `--escalate` and `--auto-model` chose each model
  (what `MODEL_DECISIONS.md` holds) is the result's `model_decisions`, so
  `certo --json`, `GET /tasks/{id}`'s `result` and the MCP server all get
  it from one place; the server stores it in its `result` column. Fixed
  keys (`score`, with `scored_by` saying what the score is) rather than a
  key named after the score.

- **`certo mcp`: the read-only list tools; commands with no tool say why**
  (2026-11-01). `list_projects`, `list_models`, `list_skills` let a client
  pick a project, a model or ladder, and see the skills without a
  terminal. Commands that ask a person questions (`init`, `models
  update`), download or turn on code (`skills add/update/sync/enable`),
  run for hours (`bench`), or belong to `certo-server`/`certo-admin` get
  no tool: `NO_TOOL` in mcp_server.py says why, and a test fails when a
  command in commands.md is in neither list. `skills remove/disable` are
  "not yet", not "never".

- **A turn that ends on a sentence of plans gets the tool-call reminder's
  treatment** (2026-11-01). When the agent's last message only announces
  its next step (plain, or inside `{"type": "text"|"message"|"thinking"}`
  written as text), Certo sends `NEXT_STEP_REMINDER` and goes on, sharing
  `CERTO_TOOL_CALL_REMINDERS` (no new setting). Not gated by model tier:
  a replay of every saved ending found it in 4 local endings and in none
  of 210 cloud ones, so it is structurally a local-model failure. The
  last sentence must be the plan, so "Now let me check... All pass." and
  "let me know" don't count.

- **Task records are listed by `certo-admin`, not yet over REST**
  (2026-11-03). `certo-admin list` runs where the store's settings are,
  so it shows nothing a person couldn't already read there. `GET /tasks`
  would show every client's tasks to anyone who can reach the server,
  which has no login yet; it waits for server authentication. The list
  reads `TaskSummary` (no messages or result), so a large store lists
  cheaply; Redis finds all ids with a SCAN, a project's from its sets.

- **A Markdown report for every run, from the JSON result** (2026-11-03,
  the Author's choice of format, timing and place). One page per run in
  `.certo/reports/<start time>.md`, written whenever the run keeps state
  (`RUNS.md`'s rule, so server mode and bench never write it), and linked
  from `RUNS.md`. Built only from `run_result()`, so it can't disagree
  with `certo --json`; the name comes from the start time, so every
  milestone's `RUNS.md` entry links the one report before it exists. No
  HTML: it can be made from the same data later.

- **The skills commands that download or turn on code never get an MCP
  tool** (2026-11-03; supersedes their "not yet" in `NO_TOOL`).
  `certo skills add`, `update` and `sync` have a license a person
  accepts, and `enable` runs third-party code: over MCP, an agent would
  decide either for you, or Certo would need elicitation, which it
  doesn't use. `remove` and `disable` only take skills away, so they can
  get a tool with a confirm step, when someone asks.

- **`certo mcp` has one tool set; `--tools core` / `--tools all` is
  dropped** (the Author, 2026-11-03; supersedes point 3 of "The MCP
  server: every command, on a shared core"). The split was for ~25
  tools crowding a client model's context. There are 13, and their
  definitions are 11,029 characters (about 2,800 tokens; the core four
  would be about 1,100), small next to a client's own tools, and
  clients can turn single MCP tools off. Reopen it if someone reports
  a crowded context. The descriptions are only 4,128 of those
  characters, the rest is the generated input schemas and hints, so
  shortening descriptions would save little; they stay as they are.

- **`certo skills add` from a local file or folder may get an MCP
  tool** (2026-11-03; narrows the entry above about the skills
  commands). It downloads nothing and accepts no license: it is a skill
  the person wrote, so a tool is safe if it refuses git sources and
  confirms before replacing a skill. On request only. `add` from git
  still never gets one.

- **The live progress view is a line, not a status bar** (the Author,
  2026-11-04). A `Progress:` line every `CERTO_PROGRESS_SECONDS` (120)
  while the agent works, and after each check run and fix attempt. A bar
  pinned to the bottom would fight the SDK's own colored output and break
  in logs, CI and some Windows terminals; a line works everywhere and
  stays in the scrollback. Terminal runs only: the server, MCP and bench
  have their own records. No step count: the events log isn't safe to
  read from the watcher thread.

- **No "lower effort first" ladder for cloud models** (2026-11-05,
  `docs/benchmark/effort-0.2.2.md`). On Haiku, `low` was twice as fast
  and half the cost of `high`, but 4 of 78 low-effort runs fooled
  Certo's checks (none of 39 at `high`), and a ladder can't climb past
  checks that pass: low then high never reached the high rung. Local
  models stay open: thinking off first looked better on `qwen3.8`, from
  one repeat (TODO.md).

- **A bench file that names its own `models_file` doesn't look up
  ladders or profiles** (2026-11-06). Personal `escalation.yaml` and
  `task_profiles.yaml` name personal models, so next to a published
  file's own models they can only fail; it uses the ones it names.
  Without its own `models_file` it still looks them up, as before.

- **No "thinking off first" ladder for local models either** (2026-11-07,
  `docs/benchmark/effort-0.2.2.md`; closes what the entry above left
  open). On `qwen3.8`, 3 more repeats overturned the single one: thinking
  off then on was faster (median 3m 52s against 6m 13s) but was fooled 4
  times in 39 against 1, three of them on the thinking-off rung, where
  passing checks stop the climb. Over all four repeats both arms passed
  43/52. One effort per model stays; a hand-written ladder can still
  name the same model twice with two efforts.

- **`certo init` offers more models, default No, only for all-projects
  settings** (2026-11-07, 0.2.3). Users didn't find `certo init models`.
  The default stays one model so the first run stays short. "This folder
  only" isn't offered: `certo init models` reads and writes the user
  settings file, and the new folder's `.env` isn't loaded from where
  `init` runs.

- **A task in a Certo workspace gets its own project folder, named by
  rule** (2026-11-07). A run without `--project` in the folder that holds
  every project made that folder the agent's root: the agent picked a
  subfolder itself, read the others, and the checks were ambiguous
  (`stuck`). The name comes from the task file, title or first words,
  never a model call (as "No LLM-based router"); an existing folder gets
  `-2` rather than being reused, so a new task never edits an old
  project by accident. Other folders keep working in place.

- **A root guard that blocks, not warns, and is heuristic** (2026-11-07).
  The Author: the project root "must be respected". Actions reaching
  outside it are blocked before they run (a rejection the agent reads,
  and the run goes on), in local mode only. Terminal commands are judged
  by their words, so it is a guard rail, not a sandbox; Docker stays the
  sandbox. System and tool folders are allowed for commands, but never
  the root's parent, its siblings or the folders above it, even when the
  project itself sits in an allowed folder such as `/tmp`. No switch to
  turn it off: a task that needs `../shared` runs from the folder that
  holds both.

- **Trusted skill repositories: listing a repo plus a `usable` verdict is
  the opt-in; classification by rules** (2026-11-07, the Author's choice;
  supersedes "downloaded is not on" for listed repositories only). A
  skill from a repo in `skill_sources.yaml` needs no `enable` when
  `certo skills assess` rated it `usable` (license known, no scripts,
  inline commands or MCP config, at most 8,000 tokens, has a trigger);
  `needs review` skills still need a person. `assess` classifies by fixed
  word lists and trigger kinds, no model call; a model-assisted pass may
  come later, recorded in the index, and the run-time choice stays
  rule-based ("No LLM-based router" holds). Each scope (global, project)
  has its own sources file and index; the project's wins at run time.

- **A run adds fitting trusted skills whole, as always-on context, within
  a token budget** (2026-11-07). The skills `skill_match` picks are added
  as copies with no trigger, so the SDK puts their content in the system
  prompt for that run; the skill's own trigger alone would often never
  fire (a `uv` skill picked for a project's `uv.lock`). Picked per run and
  per milestone, so "the best skill for the step" is per step. Names a
  run already has win; slash-command skills come in only when the task
  names the command (their authors meant them to be asked for); the
  total is capped by `CERTO_TRUSTED_SKILLS_TOKENS` (4000 by default, a
  guess until the benchmark; 0 turns it off) so a 32K local model keeps
  its context. `suggest` shows the very same choice.

- **A task file written in milestones runs in milestones without the
  flag** (2026-11-07, the Author's request; supersedes "without the flag
  a task file is sent as it is" in the milestone-mode design of
  2026-10-29). Sent whole, such a file showed its acceptance blocks to the
  agent as plain text and never checked them: a trap for anyone who
  forgot the flag. Detection is strict so an ordinary file keeps its
  meaning: a file only (not text or a URL), two or more `## Milestone N`
  headings outside code fences, numbered 1, 2, 3... in order. Certo says
  so before the run; `--no-milestones` restores the old behaviour; a file
  that has the headings but doesn't parse is refused (before, it ran
  whole). CLI only: MCP and the server keep their explicit option.

- **`--auto-model` classifies each milestone by its own title first, and
  the example profiles gain `build`** (2026-11-07, the Author's request,
  after a Sky Hopper run where all four milestones were `default`). Each
  milestone was already ranked afresh, but every milestone prompt starts
  with the task's title, so all of them matched the same profile. Now the
  milestone's title is tried first and the task's title only when it has
  no trigger word. Still titles only, never the text under them (whole-text
  matching made 12 of 14 tasks `debugging`, 2026-10-19). `build` (build,
  implement, app, application, game, website, feature; code 3, cost 3,
  reasoning and precision 0.5) gives app and game builds a profile that
  weighs code, where `default` weighed cost alone: Haiku built all three
  milestone samples verified, so a cheap strong coder first is right.
  Declared after the other profiles, so "fix" or "refactor" in the same
  title wins. Rejected for now: classifying with a model call (costs a
  call per run, and less predictable).

- **The example list's `cost` is worked out from the price, to one
  decimal** (2026-11-07, the Author's request; supersedes the price bands
  of the rating rubric). The bands ($3-10 → 2) rated Opus 5.5 ($8
  blended) as cheap as Sonnet 5.5 ($4), so `build` ranked Opus above
  Sonnet. `cost = 4 − log2(p)/2`, kept within 1-4.9, 5 for local: a log
  scale because prices span 100×, and a straight scale would bunch every
  cheap model at the top. The rated price is the first "$X in / $Y out"
  in the description; a test checks every cloud model, so a price change
  can't leave a stale rating. The capability axes stay whole numbers:
  their benchmarks aren't precise enough for decimals.

- **`certo models check` checks prices only, offline, against the
  installed LiteLLM's price list** (2026-11-07, the Author's request).
  Prices and ids can be checked mechanically; the capability ratings
  can't (leaderboards that don't load, vendor vs independent numbers, a
  changed index scale), so they follow a written procedure in
  CONTRIBUTING.md instead. No network: LiteLLM ships its price list,
  and a check that fetches pages would break in CI and offline. A price
  that differs is reported, never "fixed": either side can be the stale
  one, so only `cost` (derived from the description's price) is written
  by `--fix`.

- **Estimates come from a CSV of measured runs in the user's Certo
  folder** (2026-11-08, the Author's request: "simple and fast"; partly
  supersedes the fixed 500k/20k guess, which stays as the fallback).
  One append-only `run_stats.csv` (model, kind, profile, verdict, time,
  tokens, cost, the estimate given), not a database and not the bench's
  results folders: every kind of run feeds it, it is read in
  milliseconds, and a user can open or delete it. Median of the last 20
  runs of the same model and kind (and profile when it has 3+), range =
  min-max: robust to the long tails local runs have, no fitting. Kinds
  are kept apart because a bench task costs ~$0.02 and a milestone
  sample ~$0.30 on the same model. Runs that end on an error aren't
  recorded (an unreachable server would add zero-cost rows). The
  estimate given is stored per row so the error of the estimates can be
  tracked (`certo check`).

- **`--auto-model` falls back to the next-best fit, not a stronger
  model** (2026-11-08, the Author's decision). When a model's work fails
  the checks, the next model in the profile's ranking takes over, as for
  a provider failure. Auto-model means "the best fit for this kind of
  task"; climbing by capability is what `--escalate` is for, and the
  docs point there. Keeps the two modes distinct.

- **The project-root sentence stays in every run's prompt** (2026-11-09).
  Benchmarked with and without it (`docs/benchmark/root-0.2.3.md`):
  Haiku kept 39/39 with far fewer tries to leave the root (2 runs vs 9)
  and 11% fewer input tokens; qwen3.8 never tried to leave in either
  arm, and its 3-run gap (20/26 vs 23/26, p ≈ 0.47) came from the time
  budget and tool calls as text, not the sentence. No opt-out setting.
- **A run cut short and verified says so, and `--resume` continues it**
  (0.2.3, 2026-11-10). Live: a plan of several milestones, sent as one
  task ("go ahead"), used all 50 steps, passed its checks and was recorded
  "finished, verdict `verified`", so a bare `certo --resume` did nothing.
  The verdict stays `verified` (the 0.1.20 step-limit decision holds: the
  checks are the judge), but a run the step limit, the time budget or the
  cost limit stopped carries a "may be unfinished" note, `STATUS.md` says
  it stopped at a limit, and `--resume` with no task continues it.
  Agent behaviour is unchanged, so no benchmark. A new verdict
  (`unfinished`) was not chosen: it would turn every such run into a
  failure, including the 0.1.20 case where all 116 tests passed.
- **Milestone headings in more shapes, numbered from 0 or 1** (0.2.3,
  2026-11-10). Live: a task file with `## M0 — Plan ...` to `## M9 —
  ...` ran as one task, on one budget of steps, because only
  `## Milestone N:` from 1 was read. Now `## M1`, and `-`, `—`, `–`, `.`
  after the number, count too, and numbering may start at 0. Certo still
  numbers the milestones 1..N inside (state, messages, resume), and the
  title keeps the written name (`M0 — Plan`). The short form needs a
  separator or nothing after the number ("## M16 rifle" is not one), and
  automatic detection still needs two headings in order. A level-1
  heading after the milestones (`# Definition of done`) still belongs to
  the last milestone: left as it is for now (superseded 2026-11-19, below).
- **A bench run that couldn't reach the model server isn't counted**
  (0.2.3, 2026-11-10). The Ollama machine shut down at 23:00 and the 14
  runs after it failed in 2.5 minutes each, counted as failed hidden
  tests (5/12 vs 4/12 instead of 5/5 vs 4/5), and `--resume` skipped
  them as recorded. Now such a run (connection refused, name not
  resolved: `bench_report.unreachable`) is left out of the summary and
  `results.md`, kept in `results.csv`, run again by `--resume`, and 3 in
  a row stop the benchmark. Other errors (a crash, a rejected key) still
  count as failures: they can be the arm's fault. `--pause-between` is
  a flag, not a bench.yaml setting: it depends on the machine, not on
  what is compared.
- **A milestones file run again continues; `--from-milestone N` to
  choose** (0.2.3, 2026-11-10). Live (a user's milestone project): the file run again
  started over from milestone 1 and wiped three `verified` verdicts. Now
  a new run of the same, unedited file (same path, fingerprint and
  titles) goes on from the first milestone not verified, in a fresh
  conversation told how its last try ended (not the saved one: a new
  command is a new start), and says so; an edited file starts from 1, as
  before. `--from-milestone N` (Certo's numbering, 1..N) is saved as the
  plan's start, so a later `--resume` doesn't go back. Found with it: a
  new plan fingerprinted the raw file and a resume the stripped one, so
  every resume of a file ending with a newline was refused; both now
  strip, and old raw fingerprints are still accepted.
- **`--auto-model` refuses to run without task profiles; the user picks
  the model per profile** (the Author, 2026-11-11). Live: no
  `task_profiles.yaml`, so every milestone got `weights: {}`, every model
  scored 0, and the first in models_list.yaml (local models, in the
  daytime) took M4, which ended `stuck`. Supersedes the silent fallback
  to Certo's empty-weights profile when no profiles file exists (a file
  without a `default` profile still falls back to it for unmatched
  tasks). Not a built-in default either: the user must be able to choose
  their models. `certo init models --profiles` (also after choosing
  `auto` in `certo init models`) pins a model per profile (`model:`,
  which already went first with the weights ordering the fallbacks),
  editing only those lines so comments stay, and can turn the local
  models off. `certo bench` is unaffected: its auto arms load their own
  catalog.
- **Out of time with unfinished task items: the checks still run, the
  verdict stays exhausted** (0.2.3, 2026-11-11). Live (a user's milestone project, M5):
  the time ran out with 3 of 4 items done ("Run all gates" in progress)
  and the task-tracker gate returned `budget_exhausted` before any check,
  so nobody could tell a near-finish from a broken build. Checks need no
  model and cost nothing, so they now run whenever the run didn't end in
  an error; unfinished items keep the verdict `budget_exhausted` /
  `cost_exhausted` (the agent itself said it wasn't done), with the
  items named in the limitations.
- **A milestone out of time after changing files goes on in a fresh
  conversation** (0.2.3, 2026-11-11). Live (a user's milestone project, M5, gpt-6.1-sol):
  30 minutes of real work and 21M input tokens in one conversation, then
  the whole sequence stopped. `CERTO_MILESTONE_TIME_RETRIES` (default 1)
  continues it with a note of how it ended (limitations, unfinished task
  items, check results), its own time budget, and the folder as handover.
  Fresh, not resumed: the old conversation's history is what made each
  step expensive. Only `budget_exhausted` and only after a file changed
  (no change = no progress); `cost_exhausted` stops, since the cost cap
  is the user's spending limit. Not in `certo bench`: its milestone arms
  keep measuring one try per milestone. The 30-minute default stays for
  single tasks; `--max-time MINUTES` raises it per run.
- **Trusted skills ship on, at the default 4000-token budget** (0.2.3,
  2026-11-14). The release check (`docs/benchmark/trusted-skills-bench-0.2.3.md`)
  found no harm: Haiku 20/20 with and without, qwen3.8 11/12 with against
  10/12 without. It can't show benefit (only `npm`, ~56 tokens, fits the
  bundled tasks), so the 4000 default stays a guess until the "Do trusted
  skills help?" benchmark; this does not settle that.
- **`--auto-model` asks a local model's server before using it, and skips
  it when down** (0.2.3, 2026-11-14, the Author's request after a long milestone run).
  A switched-off Ollama machine otherwise fails a run only after LiteLLM's
  retries (about 2.5 minutes each in the bench). Local models only: asking
  a cloud provider would be a paid call, and a refusing provider fails at
  once anyway. The last candidate is kept even when down, so the run fails
  as before instead of with no model. Not in `--escalate` yet (TODO).
- **An opt-in router mode may choose models by reading the request**
  (2026-11-14, the Author's decision; supersedes "No LLM-based router" for
  that mode only). Keyword triggers read only titles and the 1-5 ratings
  are coarse; a cheap model reading the whole task can do better. Off by
  default and experimental until a benchmark on a local and a cloud model
  shows it no worse than the rules on score and cost; the rules stay the
  default and take over when the router fails. Plan: TODO "Model
  configuration you can trust", step 5b.
- **`certo models update --online` fetches from the latest release tag,
  not `main`** (2026-11-14, the Author's decision). Only lists that went
  through the release checks reach users; newer prices wait for a release.
- **`certo models secure` keeps no backup of `models.yaml`, and never
  reuses a variable holding another key** (0.2.3, 2026-11-14). A `.bak`
  would be a second file of keys; instead the settings file is written
  first and the new `models.yaml` is checked to read back the same. The
  environment wins over the settings file, so a variable set in the shell
  to a different key sends it to a numbered name (OPENAI_API_KEY_2), shared
  by every model with that key. A key found only
  in the shell is still written to the file, so runs started elsewhere
  find it. No MCP tool: an agent doesn't move keys.
- **A project's model choice is `certo-models.yaml` at its top, read from
  the `--project` folder** (0.2.3, 2026-11-14, the Author's choices). One
  visible file, names only (shareable; keys stay in the user's
  `models.yaml`), holding `use`, `strategy` and the proposed profiles and
  ladder. Read from the `--project` folder first, because a project run
  from a workspace never saw files in its own folder (lookup was the
  current folder only). Its strategy applies unless a flag or
  `CERTO_MODEL_SELECTION` chooses. `certo models choose` proposes both
  strategies: profiles with `cost` above the other weights together
  (cheaper first), the derived ladder, and recommends escalation when the
  ladder starts 2+ `cost` points cheaper than it ends. The proposal uses
  the 1-5 ratings until step 4 brings real numbers.
- **Auto-model picks by fit: the least costly of the models that meet the
  task's needs** (2026-11-14, the Author; supersedes cost-first weights
  for profiles that use `needs:`). A weighted sum always crowns one axis:
  with `cost` heavy a local model wins everything, with reasoning heavy
  the frontier model does. A profile instead states minimums
  (`needs:`) and whether slowness is acceptable; cost decides only
  among models that fit; the fallback climbs in capability. `weights:`
  profiles keep the old rule. Benchmarked before release.
- **Ratings are computed, not hand-written** (2026-11-14, the Author;
  supersedes TODO steps 3 and 4 of the configuration plan). Raw data
  (benchmarks, prices, speed) in a release-attached file, the user's
  measured local speed and own results, fixed formulas to an absolute
  1-5 scale; recomputed per user and folder by `certo models refresh`.
  User and project `ratings:` overrides always win.
- **Model files are layered by name, project over user** (2026-11-14,
  the Author; supersedes "the first one found is used whole"). A project
  changes only what it names; `replace: true` keeps the old whole-file
  behaviour. Every command respects `--project`, and `certo check` says
  where each value came from.
- **Certo's own model list and task profiles are the lowest layer, read
  from the package** (2026-11-14, the Author; supersedes "Certo ships the
  model files only as examples and never reads them"). Users' copies
  drifted from Certo's and missed new axes, and keeping ratings is not
  the user's job. A user or project file now holds only exceptions; a
  file a setting names is still read alone (benchmarks stay pinned).
  `certo models update` slims an old full copy to the user's own edits.
- **The agent is told the acceptance checks, and warned before the time
  budget ends** (0.2.3, 2026-11-14, the Author). Acceptance checks are the
  user's own requirements, not hidden tests: hiding them (they were taken
  out of the milestone text) made closing steps easy to forget and the
  first thing a deadline cut. They are now appended to the task in plain
  words, and one wrap-up message goes a margin before the deadline (15%
  of the budget, 2 to 10 minutes) naming the required checks not yet met.
  Independent tests stay hidden. Messages are generic templates: only the
  task's own paths and texts fill them in.
- **A resume keeps how its run chose models** (0.2.3, 2026-11-14). Live:
  a milestone run with `--auto-model`, resumed without the flag, ran on
  `CERTO_LLM_MODEL` and wrote no decisions. The run record stores
  `model_selection` and the ladder; a resume, or a milestone file run
  again, reuses them unless a flag (`--model` included),
  `CERTO_MODEL_SELECTION` or a project's `certo-models.yaml` chooses.
  Shown in one line, so the choice is never silent.
- **Official skills can be limited to one language** (0.2.3, 2026-11-14).
  `pytest-conventions` fired on "test" and reached JavaScript projects.
  Its triggers are now Python-only words, and `OFFICIAL_LANGUAGES` leaves
  it out when the project folder is clearly another language (a new,
  empty folder keeps it: triggers decide). A table in code, not a new
  frontmatter key, so skill files stay in the SDK's format.
- **Certo stops the processes a run left running, at its end** (0.2.3,
  2026-11-14). An agent's background test run and preview servers
  outlived a run by minutes. At the end of each local run Certo stops
  processes started during it that work inside the project (cwd or a path
  argument), and names them. Not mid-run (the agent's terminal would be
  one), never a tmux server (shared with the user's sessions) or the
  terminal shell itself. A user process started inside the project folder
  during a run would be stopped too: rare, and the notice names it.
- **A resume keeps its run's budgets and reports only its own usage**
  (0.2.3, 2026-11-14). Like the model mode: the record stores the time
  budget and step limit; flags and settings win. The resumed
  conversation's earlier usage is subtracted from the summary, as the cost
  limit already did.
- **Certo credits itself in the projects it creates** (0.2.3, 2026-11-14,
  the Author). A README closing line and a `<meta name="generator">` tag
  in index.html, with the GitHub URL. Only in projects Certo created from
  scratch (never an existing project), on by default, `CERTO_CREDITS=no`
  to turn off. Added by Certo before the checks, not asked of the agent:
  always the same, no tokens, no change in agent behaviour (no bench).
- **The root guard blocks deletes it can't see the end of** (0.2.3,
  2026-11-15). After an agent deleted the user's temporary folder with
  `rm -rf "$(...)"`: a delete whose target is a run-time value, or a
  folder holding more than the project (root, a parent, home, a system or
  tool folder, the temp folder), is blocked. The guard follows the
  terminal's variables (written-out values, `mktemp` folders, the
  inherited environment) so the common `F=/tmp/x; rm -f $F` still runs:
  replay over 7,541 bench commands went from 134 false blocks (words
  only) to 3, all real problems. Not a sandbox: scripts and `xargs` still
  get through; Docker is the sandbox.
- **An open task_tracker item no longer escalates or ends `incomplete`**
  (0.2.3, 2026-11-15; supersedes the earlier "incomplete short-circuits
  verification" choice). A milestone whose every check passed climbed
  three models to its cost limit over one item left `in_progress`. The
  follow-ups stay on the same model; the checks decide; a pass with
  items open is `verified` with a "may be unfinished" note and
  `cut_short` (bare --resume continues). Only failing checks escalate.
- **The scratch-file note names only scratch-named files** (0.2.3,
  2026-11-16). A fix message points out a file created in the run that a
  failing check names only when its name says scratch (tmp, smoke, try,
  .new ...), and never a test, a file the task names or one an
  acceptance check asks for. "Any created file" was the first draft; a
  replay of 62 recorded fix messages named the task's own module in 11
  (a new project creates its real work in the run), which would tell a
  model to delete its work. Shipped on the replay (no recorded message
  changes) without a live bench where it fires: the Author's call.
- **`certo report` gathers, it records nothing new** (0.2.4, 2026-11-16).
  The file is built from `.certo/` after the run (run.json, the report
  page, the SDK's saved error events); the only new record is the
  result's `notices`, which the report page shows too. It writes a local
  file and never sends it: the user reads it before sharing (it holds
  the task and check output). Keys are hidden by value (settings files,
  `models.yaml`) and by shape, never by trusting that none got in. No
  MCP tool: a file for a person to read first. The reports aren't read
  by any run: they improve Certo releases, not a project.
- **Certo's own model list lives in `certo/data/`** (0.2.4, 2026-11-16).
  Since 0.2.3 it is every user's lowest layer, so "example" misled. The
  file keeps its plain name (`models_list.yaml`, `task_profiles.yaml`):
  the packaging excludes and `.gitignore` that keep a user's copies out
  of a release stay as they are, and these two files are put back by
  exact path (`force-include`), checked by tests/test_packaging.py.
- **Certo writes the milestones: the task as context, the planner's
  milestones after it** (0.2.4, 2026-11-16; the Author's flag,
  2026-11-10). `--make-milestones` asks a model for the milestone
  sections only and saves the user's task, unchanged, before them in
  `.certo/milestones.md`: the task is every milestone's context, so a
  rewrite can't drop a requirement, and the file runs and resumes as any
  milestone file. Planner model, never named in code:
  `CERTO_PLANNER_MODEL` (a models.yaml name), else the `planning`
  profile (`reasoning` 4+, no triggers) only when the run already lets
  Certo choose models (auto/escalate), else the run's own: a manual run
  never silently plans on another model. A failed call, an unreadable
  plan or one milestone runs the task as one, as it is; acceptance
  blocks the planner writes are dropped (unmeasured). Opt-in and
  experimental until the three-arm bench (TODO).
- **`certo ask` reads its own version's docs, picked by table of
  contents** (0.2.4, 2026-11-16; design agreed 2026-11-14). The docs
  come from the checkout, else `docs.zip` on the version's GitHub
  Release (user pages only), cached in `~/.cache/certo/docs/<version>/`;
  never `main`, which documents unreleased flags. A first call picks up
  to 5 sections from the headings (~5K tokens), keyword hits add exact
  names (flags, `CERTO_*`); no embeddings (same model at build and
  question time, a heavy dependency, ~550 sections). A second call
  answers only from those sections, citing `[S12]`; an answer citing
  nothing is shown with a warning, not hidden. No MCP tool: it calls a
  model, and an editor's agent has its own.
- **The interactive session is inline, on prompt_toolkit, and opens only
  in a terminal** (0.2.4, 2026-11-16; the Author's choices: `certo` alone
  opens it, inline not full-screen, three switches). Laid out as
  coding-agent terminals are (header, `/` commands, status line), but
  the transcript stays in the scrollback and no library is added
  (prompt_toolkit was already one). A message is a task and the next
  ones are `--resume` in its project, so the session adds no new run
  path: each run goes through `_run_task_command` as the command line
  does. Without a terminal or with `--json`, nothing changes, so scripts
  and CI keep the plain run. Effort is on Ctrl+O: Ctrl+E is "end of
  line" in terminals.
- **The session's run works in a thread; the prompt stays** (0.2.4,
  2026-11-16; the Author agreed: commands that start no run work during
  one, one message waits, the model working now first on the line).
  Answering the run's questions at the same prompt avoids two readers
  of the terminal; a typed message waits instead of interrupting,
  since a run can't take a message mid-step. Stopping reuses the MCP
  server's cancel token (between steps), not a signal: a thread can't
  get SIGINT. A stopped run drops the waiting message and says so: Ctrl-C
  means "I want control back". The session sets no periodic progress
  line: the status line shows the same facts live.
- **Ratings come from LMArena, Epoch AI and LiteLLM** (2026-11-16, the
  Author: "leverage third-party" to keep upkeep low; supersedes the
  hand-kept benchmark anchors). All three are free to fetch and
  redistribute (CC-BY-4.0, CC-BY-4.0, MIT) and cover frontier and
  open-weight models: LMArena for code, precision and writing, Epoch
  for reasoning and a second code signal, LiteLLM for cost. Rejected:
  Artificial Analysis (free tier forbids redistribution), OpenRouter
  (passes AA's numbers on, terms forbid reuse), Aider and SWE-bench
  boards (no longer updated), LiveBench, Vals, SEAL (no data feed).
  Formulas: anchors with straight lines between them, one decimal, a
  truly absolute scale (anchors fixed, capped at 5); own results shrink
  in, capped at ±1. LMArena's Elo is relative, so its anchors are fixed
  Elo points, checked each release.
- **`speed` is only cloud or local** (2026-11-16, the Author: "we can't
  measure speed"): cloud 4, local 2 (a model with no price). No
  redistributable speed data exists, and measuring it isn't worth it;
  `needs: {speed: 4}` means "any cloud model".
- **Ratings and the generated files are separate steps, in one project
  file** (2026-11-16, the Author). `certo models refresh` updates the
  ratings any time and touches no project file; `certo models choose`
  writes the ladder and profiles into `certo-models.yaml`, next to `use`
  and `strategy`. One file, not separate `escalation.yaml` /
  `task_profiles.yaml` in the project: the choice and what it generates
  can't drift apart, and a third place for "which ladder wins" is
  avoided. A fingerprint of the generated sections lets `choose` rewrite
  them freely unless the author edited them.
- **The anchors, the cost rule and the scale** (2026-11-16, the Author,
  from today's data against the hand ratings). 1-5 with one decimal
  stays: 0-10 adds steps the data's noise (about ±0.2) can't fill, and
  would break every `needs:` and override. One source per axis, fixed
  anchors with straight lines: code from LMArena webdev Elo (1350-1750,
  100 per point), reasoning from Epoch's ECI (135, 145, 155, 162, 168;
  GPQA no longer separates models), precision from LMArena factuality
  Elo, low confidence, the fooled rate corrects it (1350-1510), writing
  from LMArena creative writing (1350-1550). Cost from the median $ per
  agent task (LMArena) where known, `3 − log2($)/2`, since token use
  differs up to 4× between models of similar list price; else the list
  price formula. Models no source rates are marked "no data" and keep
  their hand ratings. The data file covers every model the sources
  rate, not only Certo's list: users run others.
- **`writing` stays derived: the mean of reasoning and precision**
  (2026-11-16, the Author; supersedes LMArena creative writing in the
  anchors entry above). The creative-writing arena put GPT-6 Luna at 1.2
  and GPT-6.1 Sol at 2.4 against Opus 5.5 at 4.6, and the general text
  arena shows the same gap: voters judge chat answers and stories, not
  READMEs. No source measures the writing Certo needs, so one rule
  beats guessed anchors.
- **Refreshed ratings live in the user's `ratings.yaml`, read as a layer
  on Certo's list** (2026-11-16; the Author: "update the model rating
  every time we want"). Not computed at every load: runs keep the hand
  ratings until the user refreshes, so auto-model and ladders change only
  when asked, and the numbers can be read in one file. The layer sits on
  Certo's list only: the user's own list layers and `models.yaml` win
  axis by axis, and a list a setting names (a benchmark's) is read as
  written. Own results move only `code` for now (verified share): a run
  outside the benchmark can't tell real work from work that fooled the
  checks, and Certo's tasks are a different size from LMArena's for
  cost. The data comes from the latest Release's `model_data.json` when
  newer than the package's.
- **Own results shrink in as `n / (n + 20)`, and count only verdicts
  that judge the work** (2026-11-16, the Author; supersedes `n/(n+5)` in
  the formulas above). On the Author's machine `n/(n+5)` let one
  `no_progress` run take Sonnet 5.5's code from 5 to 4.3 and five easy
  milestones lift GPT-6 Luna into `build`; with 20, one run moves 0.2
  and 150 Haiku runs still reach the one-point cap. Hitting the time or
  cost limit, an interrupt or `inconclusive` say nothing about the
  model's code, so they don't count at all.
- **The interactive session is full screen** (2026-11-16, the Author:
  "looks better and is the standard"; supersedes "inline, not
  full-screen" above). Still prompt_toolkit, no new library: one
  Application with the transcript pane, an input box and the status
  line. Everything printed goes to the pane (stdout, stderr, logging
  handlers), and every `input()` is asked in the input box, since a
  second reader of the terminal would break the screen; commands run in
  a thread like runs. The pane keeps color codes and drops other
  terminal control codes (a shell's `ESC[?2004l` printed as text). The
  Author's choices: the transcript is printed to the terminal on exit,
  so the scrollback keeps it; the mouse is captured (wheel scrolls;
  selecting text needs Shift/Option).

- **A listed local model takes the tasks it fits, computed ratings
  included** (2026-11-17). The ratings benchmark
  (docs/benchmark/ratings-0.2.4.md) moved 11 of 13 bundled tasks from
  Haiku to `qwen3.8` (code 3.4 fits `default`'s 3; free goes first):
  12/13 instead of 13/13, a third of the cost, about 7x slower. The
  Author kept it: listing a local model means wanting it used; leaving
  it out of `models.yaml`/`use`, or `speed: 4` in a profile, keeps it
  off. No speed need added to `default`.

- **`--escalate` asks local rungs once, before the first rung**
  (2026-11-17). Not before each rung: the independent-test writer and
  the ladder printed at the start use the first rung, so the ladder must
  be final before it; a server that goes down mid-run fails as before.
  The last rung is kept when none answers, as `--auto-model` keeps its
  last candidate. Local execution only.

- **Bench `make_milestones`: the planner gets the task without its
  milestones; the acceptance checks go to the last planned milestone**
  (2026-11-17). The hand-written split must not leak into the planned
  one (headings and acceptance blocks out, the texts kept in order).
  The planned milestones differ from the task's, so its per-milestone
  checks can't be mapped; at the end they are all due, as for a one-go
  arm. The planner's cost counts in the run's cost (its tokens aren't
  recorded: `plan_milestones` returns only the cost).

- **The session asks the model questions of `--interactive`** (the
  Author, 2026-11-17: "always in the session"). The auto-model choice,
  each escalation climb and the `--make-milestones` plan are asked at the
  session's prompt; the run waits for the answer. Not the continuation
  question, and the agent's prompt keeps "nobody is available": in the
  session the next message continues the task. The runner now asks
  whenever cli.py passes a handler (no `cfg.interactive` check of its
  own); cli.py passes one under `--interactive` or in the session.
- **`?QUESTION` is `certo ask`, at any `_ask_line` prompt and in the
  session** (2026-11-17). Answered, then the same question is asked
  again; a bare `?` stays an answer. A failing ask prints one line and
  never stops the run.

- **`?` in the setup menus is a key, then a typed question** (2026-11-17).
  Arrow menus have nothing to type into, so `?` leaves the menu, asks
  for the question, answers it, and draws the menu again with its
  cursor and ticks. A secret prompt never reads `?` as a question (a key
  could start with one). With no model set up (the first `certo init`),
  the docs link instead of a configuration error.

- **`--make-milestones` stays opt-in after its first benchmark**
  (2026-11-17, `docs/benchmark/make-milestones-0.2.4.md`). On the two app
  tasks, Haiku solved 6/6 in one go and with its own milestones but 4/6
  with planned ones (two spreadsheet runs fooled thin checks); qwen3.8
  was 3/3 planned, 3/3 whole, 1/3 hand-written, too few runs to tell
  apart. No loss-free gain, so no default on (working agreement 2).

- **`certo bench --resume` reads the benchmark file from `meta.json`**
  (2026-11-18). With no `--config`, `--resume` takes `bench_file` from
  the results folder, so the "continue with" hint is right as printed
  (it sent the Author to a missing `bench.yaml`). A moved or deleted file
  is an error asking for `--config`, never a silent fallback.

- **Each escalation rung gets half of the time left; running out of it
  climbs** (the Author, 2026-11-18). One budget for the whole ladder let
  a slow local first rung spend all of it (qwen3.8 on Go/Rust in
  `ratings-0.2.4.md`), and `budget_exhausted` never climbed, so a ladder
  couldn't help exactly where it should. Now every rung but the last
  stops at half of the time left (`RUNG_TIME_SHARE`), and a
  `budget_exhausted` rung with run time left climbs; the whole budget
  running out still stops. Half, not an equal split: the first rung is
  the cheap one and should get the most time. Supersedes the "one budget
  for every rung" part of the escalation entries.

- **`--interactive` asks between milestones** (2026-11-18; a user's task
  of 2026-11-10 said "STOP and wait for my approval"). After each
  verified milestone with another after it: Enter goes on, text is a
  note added to the next milestone's task, `s` stops with the plan kept
  for `--resume`. Asked under `--interactive` and in the session (the
  "always in the session" rule for `--interactive` questions); never in
  a plain run, over MCP or in `certo bench`. A stop leaves the last
  verdict (`verified`) and exit 0, with the continue hint.

- **Between milestones only the pause asks** (the Author, 2026-11-18).
  Under `--interactive` the agent's "Your reply" question came right
  before the milestone pause, and before the checks. Now a milestone
  with another after it gets no continuation handler; the pause, after
  the checks, takes a note for the next milestone instead. The last
  milestone keeps "Your reply".
- **`certo ask --mine` sends the user's setup as cited sections, not a
  separate tool** (0.2.4, 2026-11-18). What `certo check` prints without
  its model call, the project's `MODEL_DECISIONS.md` and the last run
  report go to both calls as `[Y1]`..`[Y3]`, each cut to 8,000
  characters (three of them keep both calls inside a 32K window), keys
  hidden with `certo report`'s `hide_secrets`. Opt-in because the report
  holds the task and checks' output; Certo lists what it sends before
  the answer. Not in the menus' `?` or the session's `?QUESTION` yet:
  those ask about Certo, mostly before a run exists.
- **In a terminal, `-i` is the session; "Your reply" is
  `CERTO_INTERACTIVE`** (2026-11-18, the Author: docs follow the code).
  Since 6934e48, `certo -i "task"` in a terminal opens the session and
  drops `-i` from the run, so the flag no longer lets the agent ask.
  `CERTO_INTERACTIVE=yes` still does, in a plain run and in the session
  (where the question comes at the session's prompt), which widens the
  "not the continuation question" entry above. Without a terminal or
  with `--json`, `-i` is the setting.
- **A `no data` model still gets computed `cost` and `speed`**
  (2026-11-18, recording what the code does since 4ec3100). The anchors
  entry's "keep their hand ratings" holds for code, reasoning, precision
  and writing only: price and cloud/local are known for every model.
- **`certo ask`'s docs reach MCP as `search_docs`/`read_docs`, with no
  model call** (f03da86, recorded 2026-11-18). Supersedes "No MCP tool"
  in the `certo ask` entry: the editor's agent searches and reads the
  same docs and answers itself, so no tool calls a model.
- **Over MCP, a run takes every `certo` flag but the key, the address and
  `--verbose`** (2026-11-18, the Author: align the MCP server with all the
  options). `mcp_server.RUN_FLAGS` maps each flag to its tool parameters
  or says why there is none, and a test fails on a new flag missing
  from it. `--api-key` and `--base-url` stay out: the editor's agent
  could send the user's key to an address of its choosing. `task_file`
  reads a file inside the allowed folders, or a URL, as `TASK` does.
  `make_milestones` plans in the run's thread (a model call), so
  `run_task` still returns at once; the plan is in `run_events`, and
  nobody is asked about it. `run_resume` now keeps the earlier run's
  model choice and budget, as `certo --resume` does. `run_status`'s
  `passed` is the CLI's exit code as a boolean; the verdict lists moved
  to `result.py` so both read the same ones.
- **The independent tests' writer can be a different model**
  (2026-11-19, 0.2.5). `CERTO_INDEPENDENT_TESTS_MODEL` names it in
  `models.yaml`, as `CERTO_PLANNER_MODEL` does. Why: with a local ladder
  the first rung wrote them, and qwen3.8's tests caught 2 of 8 fooled
  runs where Haiku's caught 7 of 8 (replay, 0.1.24); Haiku's caught the
  ladder's fooled `semver-order` run in a replay (2026-11-19). A setting,
  not a flag: it is a standing choice like the planner's. A wrong name
  refuses the run in `resolve_config`, before the build, since a
  report-only check silently missing would be worse than a stop.
- **`--milestone-count N`: the user may fix the number of milestones**
  (2026-11-19, 0.2.5, the Author). Without it the planner chooses (2 to
  8, or one go). With it the prompt asks for exactly N (2 to 20, above
  the usual 8 because the user asked) and no one-go answer. A plan with
  another number is asked for once more, then runs as written with a
  note (the Author chose this over stopping or running as one task). A
  separate flag, not `--make-milestones N`, so `certo --make-milestones
  task.md` can't read the task file as the number.
- **The planning call runs at reasoning effort `xhigh`** (2026-11-19,
  0.2.5, the Author: "increase the reasoning just for this task", local
  models included, since a better split may matter most for them).
  `CERTO_PLANNER_REASONING_EFFORT`, for the planning call only. `xhigh`
  rather than `max`: measured on the library-loans task, Haiku took 12 s
  / $0.0012 at `high`, 26 s / $0.0027 at `xhigh`, 220 s / $0.0254 at
  `max`; GPT-6 Luna refuses `max`. A refused effort is asked again at the
  model's own, with a note, instead of a list of which provider takes
  what. Plan quality at a higher effort is not measured yet.
- **Sections after the last milestone go to every milestone**
  (2026-11-19, 0.2.5; supersedes "left as it is" in the 0.2.3 headings
  entry). From the first level-1 heading after the last milestone
  heading (outside code fences), the rest of the file is a closing part
  every milestone gets after its own text: a `# Definition of done` is
  about the whole task, not the last milestone. Only after the last
  milestone, so a `#` heading between two milestones (`# Phase two`)
  stays with the one before it and no milestone loses text. An
  acceptance block in the closing part is refused: its milestone would
  be a guess.
- **Logs and throwaway scripts go in `.certo/scratch/`** (2026-11-19,
  0.2.5). Live, an agent left 38 logs such as `m5-e2e.log` at a
  project's top over five milestones, and a scratch script at the top
  broke a project's ESLint run. The agent is told to use
  `.certo/scratch/` (already git-ignored with `.certo/`, inside the root
  guard's folder) and to delete throwaway scripts once used; Certo makes
  the folder. Only in runs that keep their state in `.certo/`, as
  checkpoints: a library or benchmark run leaves no `.certo/`. A
  benchmark arm sets `scratch_folder` to measure it; on by default before
  that measurement because it only says where files go. Not a folder
  outside the project: the root guard blocks the agent there.
- **A note when the agent's own test run is slow** (2026-11-19, 0.2.5;
  from a user's milestone project where a 9-minute suite was run more
  than once per 30-minute milestone). Certo, not the task file, decides:
  it times each terminal command that looks like a test run and, once
  per conversation, when one takes a tenth of the budget or more (at
  least a minute), sends a note between steps. A note rather than a line
  in every first message: it costs nothing on projects with fast tests.
  Once, not on every slow run, so it can't become noise. Dropped after
  the wrap-up, which already says not to start long runs. Matched by
  common test words, not by the detected verification command, so it
  also catches the agent's narrower or differently spelled runs. On by
  default before measurement because it fires only on slow runs; a
  benchmark arm turns it off (`slow_test_note: false`).
- **Official skills can be turned off, globally or per project**
  (2026-11-19, 0.2.5; agreed 2026-10-22). Through the existing
  `certo skills disable`/`enable` with `--global`/`--project`, not new
  commands; the list lives in the same third-party folder
  (`official-off.json`), so a project's goes with its ignored `.certo/`.
  A skill of yours with the same name in that folder is the one the
  command means (it already replaces the official one). Off anywhere
  wins: a project can't turn on what is off globally, so one rule
  explains every case. An unreadable list turns nothing off, so a run
  never stops on it. Each run prints a line per skill that is off.
- **A plan the agent wrote: more headings, and a hint, not a switch**
  (2026-11-19, 0.2.5; the Author chose "read + hint"). `## Step/Phase/Stage
  N` count like `## Milestone N` everywhere: the words say steps of a
  plan. Plain numbered `## 1. Title` headings count only when milestones
  are asked for (`--milestones`, `/milestones`, a resume), never for the
  automatic "written in milestones" check, because ordinary task files
  number their sections and would be split silently. At the end of a
  run Certo names a Markdown plan the agent created or changed and the
  command to run it; it never switches a reply ("go ahead") into
  milestone mode by itself.
- **`job-runner`, a slow suite on purpose** (2026-11-19, `apps-3`). To
  measure the slow-test note, the task starts from a project (`starter/`)
  whose own suite runs real jobs with real sleeps, about 2.5 minutes:
  slow the way a real project's integration suite is, not because the
  task asks for slow tests. The task text never mentions speed (Certo
  decides, not the task). 2.5 minutes is a tenth of the budget or more up
  to 25 minutes per milestone, so the note can fire on cloud (15 min)
  and local (20 min) budgets. Hidden tests are fast, so grading stays
  quick; the starter's behaviour counts as milestone 1 (`test_m1_starter_`).
- **`cli-entry-points`, a keyword skill, on before measurement**
  (2026-11-19, 0.2.5; the Author asked for it). Fires on cli, command
  line, command-line, argparse, exit code; not on "script", "stdout" or
  "terminal" (the last is `testable-interactive-apps`'). Language-neutral
  text with Python's `__main__` as one example, since `todo-deps` (Rust)
  matches. On by default like every official skill; measured with
  `skills_off` as the other arm before the release (TODO).
- **0.2.5 ships the slow-test note on, unproven** (2026-11-22, the
  Author). The bench (`docs/benchmark/slow-tests-0.2.5.md`) showed no
  time saved and no harm on qwen3.8 or Haiku, on a task whose budget was
  never short. Kept on because it targets a suite that eats the budget;
  the TODO stays open for a task that shows it.
- **0.2.5's release check is whole-release, not per change** (2026-11-22).
  Haiku on the 13 bundled tasks ×3 against 0.2.2, and the derived ladder
  (qwen3.8 first) against 0.2.4 (`docs/benchmark/release-check-0.2.5.md`).
  The scratch folder and `cli-entry-points` ship on without their own
  two-arm bench; those measurements wait for 0.2.6 (TODO). Supersedes the
  "measured before the release" note in the `cli-entry-points` entry.
- **`certo mcp --settings FILE` replaces the user settings file, not the
  user folder** (2026-12-05, 0.2.6; the Author's request of 2026-11-19).
  The file takes the user settings file's place in the order
  (environment, the folder's `.env`, then it), and nothing is read from
  the user settings file: "in place of", so a server never inherits a
  model or key the file doesn't name. The model files, ratings and run
  records stay in the user settings folder; moving them too is what
  `XDG_CONFIG_HOME` already does, with its cost for the agent's git and
  uv. A process-wide override rather than a new `CERTO_*` setting: the
  file is chosen where the server is started, and a setting naming a
  settings file could itself sit in a settings file.
- **Two hidden tests brought in line with their tasks** (2026-12-05,
  the Author's OK). `todo-deps`: three unknown-option cases added
  (`done 1 --bogus`, `list --bogus`, `next --bogus`; the task says exit
  code 2). `room-bookings`: an empty body is no longer parsed as JSON,
  so a `204` marked `application/json` passes ("`204` with no body" is
  all the task says). The tasks' text is unchanged, so the task set
  stays version 2; its hash changes, so runs from before this aren't
  compared with later ones automatically. Checked on the four saved
  qwen3.8 `todo-deps` projects of 2026-11-23: three now fail the hidden
  tests, as the replay in `docs/benchmark/cli-entry-points-0.2.6.md`
  found. Earlier `todo-deps` pass rates on qwen3.8 are too high by that.
- **`best_of`: attempts one after the other, in the run's own folder**
  (2026-12-05, 0.2.6, bench only). The first `verified` attempt wins and
  stops the run, so a passing first attempt costs what `single` costs;
  running all N and choosing among several `verified` ones would need a
  second judge, which Certo doesn't have (the hidden tests must not
  choose). With no `verified` attempt the kept one is ranked
  inconclusive/unchanged, then failed, then the rest, the earlier first.
  Every attempt runs in the same folder, with the starting files and the
  best attempt so far set aside, because a Python environment made in a
  copy would hold the copy's path. Each attempt has the whole time
  budget: sharing it would change what one attempt can do, and the arm
  next to it is a `single` run with that budget.
- **The Dockerfile ships in the package; the build context is the
  package folder** (2026-12-05, 0.2.6). Docker execution from a pip
  install failed: the Dockerfile and the paths it copied were relative
  to the repository. Every file the image copies is already in the
  wheel, so the Dockerfile moved to `src/certo/docker/` with paths
  relative to the package. Chosen over publishing an image: no registry
  to keep, and the image always matches the installed code.
- **Node: ESLint and `tsc` run from the project's config, never
  installed by Certo** (2026-12-05, 0.2.6, issue #33). With a config and
  no matching script, `npx --no-install eslint .` and
  `npx --no-install tsc --noEmit` are extra checks; the project's own
  `lint`/`typecheck` script wins. `--no-install` because plain `npx tsc`
  downloads an unrelated package named `tsc` (seen in a real run). Not
  in `node_modules/.bin`: `unavailable`. An ESLint 9+ that finds only a
  legacy `.eslintrc` exits 2 with "couldn't find an eslint.config": also
  `unavailable`, since it says nothing about the code. A monorepo's
  nested configs aren't looked for: only the project's own folder.
- **Docker: the agent server's records stay in the container, its log
  only with `--verbose`** (2026-12-05, 0.2.6, from the first real run).
  The server's `conversations_path` and `bash_events_dir` default to
  `workspace/...` relative to its start folder, which is the mounted
  project, so both appeared among the user's files. The image sets
  `OH_CONVERSATIONS_PATH` and `OH_BASH_EVENTS_DIR` to `/tmp` in the
  container: nothing reads them afterwards (resume under Docker starts
  a new conversation). `DockerWorkspace(detach_logs=...)` streams the
  container log when true (its default); Certo passes `cfg.verbose`.
- **`CERTO_UNDO_WORSE_FIX`: opt-in, by check, with the checks run
  again** (2026-12-05, 0.2.6). Supersedes "manual rollback only" of
  0.1.25 for users who turn it on; the default stays manual until a
  benchmark on a local and a cloud model. "Worse" is more failing or
  timed-out checks than before the attempt (main checks first), not
  more failing tests: Certo doesn't read every runner's counts, and a
  coarse rule that never undoes real progress is safer than a fine one
  that might. After the rollback the checks run again instead of
  reusing the earlier result, so the saved state and the verdict
  describe the files as they are. The agent is told its edits are gone,
  since its conversation still holds them. A run that keeps no state
  (the benchmark) takes checkpoints when the setting is on.
- **`certo models draft-profiles`: a draft file no run reads, checked
  twice** (2026-12-05, 0.2.6; step 5a of "Model configuration you can
  trust"). The model is called once, outside any run, with the user's
  description, the enabled models' names and ratings (never a key) and
  Certo's profiles; it may write only `model`, `needs` and `triggers`,
  never `weights` (the old rule). Certo's own check comes first
  (enabled models, known axes, 1 to 5), one correction round with the
  errors, then the catalog loader reads the result on top of Certo's
  profiles as a run would. Written to `task_profiles.draft.yaml` by
  default, because a model can misread the description and a wrong
  profile silently changes which model runs; `--write` puts it in place
  and never replaces an existing `task_profiles.yaml`. `--with-model`,
  not `--model`, so it can't be mistaken for the model the profiles
  choose.
- **`--auto-model`: a model that uses up half the time hands over; the
  default profile still accepts a slow local model** (2026-12-05, the
  Author's two answers after docs/benchmark/auto-fit-vs-weights-0.2.6.md,
  where qwen3.8 used the whole 30 minutes of `library-loans`). The
  default profile keeps `needs: {code: 3}` with no `speed`, so a local
  model still goes first where it fits: cheaper, and its code passed the
  hidden tests. The cost of a slow model is bounded instead: a candidate
  with another after it gets `RUNG_TIME_SHARE` of the time left, as an
  `--escalate` rung does, and the next one goes on in the same
  conversation (no new conversation or handoff note: the context is
  already there). A cloud model that needs more than half the budget is
  now handed over too; accepted, since the last candidate gets all that
  is left and the same rule already runs under `--escalate`.
  Local execution only.
- **Run-the-app verification: a `CERTO_*` setting, HTTP only, never the
  primary check** (2026-12-05, the Author's yes to the sketch). The
  start command is a setting (`CERTO_APP_START`), not part of the task
  or of the acceptance checks: a caller of the server can't supply a
  command to run (the reason acceptance.py has no command kind), and
  the agent can't write or weaken it. Certo picks the port (`PORT`,
  `{port}`), so runs don't collide and nothing the user already serves
  is touched; an app on a fixed port fails, on purpose, and the agent is
  told the rule. One GET, status below 400: enough to catch an app that
  doesn't start, which tests miss; anything deeper belongs in tests.
  Not primary: a start alone never gives `verified`. A failed start is
  `failed`, not `timed_out`, so it gets fix attempts with the app's
  output. The `python <file>` run of the same program is skipped: a
  server would hold it for its whole time limit. Local execution only
  for now.

- **`certo init` offers MiniMax, with M3.1 Flash as default, not M4
  (2026-12-05).** The Author asked for MiniMax. M4 is the stronger coder
  but isn't in LiteLLM's price list: a first run would show no cost and
  `CERTO_MAX_TASK_COST` couldn't stop it. M3.1 Flash is priced, cheap
  ($0.15 / $0.60) and a fair coder; its low precision is in its ratings.
  Switch the default to M4 when LiteLLM prices it (TODO.md, same item).

- **Ollama default in `certo init`: Qwen4 35B-A3B, then qwen3.8 27B, then
  qwen2.5-coder 7B (2026-12-06, the Author).** Qwen4 passed 10 of 13
  bundled tasks against 8 for qwen3.8 on the same night
  (docs/benchmark/qwen4-vs-qwen38-0.2.6.md). It needs ~40 GB free against
  ~20 GB, so qwen3.8 stays the next suggestion: init preselects the first
  of the three that is installed, and the pull hints say each one's
  memory. `small_model` became `smaller_models`, an ordered list.

- **`--model` takes a `models.yaml` name as well as a LiteLLM id
  (2026-12-06, 0.2.7).** The Author wanted `/model` in the session to
  offer only their models, to avoid mistakes. `--model NAME` used to be
  taken as a raw id with `.env`'s key and address, so a list name failed
  at run time and an Ollama id went to the wrong server. Now a name
  brings its whole entry (as `--auto-model` and `CERTO_PLANNER_MODEL`
  already did), a name that isn't enabled is refused with the closest
  one, and a value with a `/` stays a raw id for one-off tries (the
  Author chose this over names only). Without a models.yaml, any value
  is still an id, so setups without model files keep working. The
  session reads the list once at start; a models.yaml edited during a
  session shows at the next session.

- **A model is set up where the user is, not only by `certo init`
  (2026-12-08, 0.2.7).** The Author: the setup is tricky; `certo` should
  work as the common agent terminals do, typed in a project folder.
  Decided while the Author was away (their word: "take the decisions"):
  with no model, the session runs a short setup in its input box, and
  `certo "task"` in a terminal offers it (quick_setup.py). It offers
  first what the computer has: a provider key exported in the shell
  (never copied: the file names the variable), then an Ollama server on
  this computer with a model. Nothing is used without the user choosing
  it: a key in the environment is not consent to spend on it, so there
  is no silent default, and a script or pipe still gets the error. It
  always saves for all projects (the question `certo init` asks about
  scope is the one new users can't answer), replaces only the model's
  lines of an existing settings file, and asks before replacing a saved
  model. The sample folder and several models stay in `certo init`.
  Settings files are read once per process into the environment, so
  `forget_settings_files` exists for the session to read them again.

- **In the interactive session, a message that changes no file is
  `unchanged` at once (2026-12-09, 0.2.7).** Seen in a live session: a
  plain question got Certo's follow-up pressing the agent to change
  something, then `unchanged` with a line that read as a fault. The
  follow-up exists for runs nobody watches (a model that stops early);
  in the session the user reads the answer and says what they wanted.
  So `Config.ask_for_change` (not a setting; the session turns it off)
  skips the follow-up, and an `unchanged` rung doesn't climb an
  escalation ladder there. The verdict stays `unchanged`, never
  `verified`: nothing about the rule "checks that passed before prove
  nothing" changes. Not done: guessing which messages are questions (no
  LLM router, and a guess would decide whether work is checked), and a
  read-only mode with a shorter prompt; both are in TODO.md.

- **The session's `/undo` undoes only a task of the same session
  (2026-12-09).** A run that starts on unchanged files takes no "before"
  checkpoint (a checkpoint equal to the last is skipped), so a run's
  start can't be found from the labels alone. The session counts the
  checkpoints before each run and derives the start (`run_start`).
  `/diff` before the first task falls back to the last labelled start
  and says which checkpoint it compares with; `/undo` refuses instead,
  since a guess could put back more than one run's work.

- **Colors only for Certo's own lines, and only on a terminal
  (2026-12-09).** The Author asked for better graphics. The header got
  a logo and the facts a user checks first; the banner and the verdict
  got colors (`style.py`). The words didn't change, so docs, tests and
  scripts that read the output stay true; `NO_COLOR`, `TERM=dumb`, a
  pipe and `--json` give plain text.

- **`certo explain`: questions about the project read only, with tools
  that can't change anything (2026-12-12).** A question sent as a task
  got the whole agent (terminal, editor, skills, checks). The Author
  chose an explicit command over a guess at which messages are
  questions, and the name `/explain` (`?` already asks Certo's docs,
  `/ask` is `certo ask`). Read-only is enforced by the tool set, not a
  prompt: list, search and read, each kept inside the project, and no
  terminal or editor. `.env` files are refused, since their text would
  go to the model. No verdict, because nothing was done to check; the
  answer says so. Certo's own short system prompt instead of the SDK's
  coding one. No MCP tool: an editor's agent reads files itself.
- **`--auto-model` hands `inconclusive` work to the next model
  (2026-12-14).** In the 0.2.8 fit bench, Qwen4 left `room-bookings`
  with no tests: `inconclusive`, hidden tests failed, and the run stayed
  on it while Luna was free. The Author chose to hand it over, as
  escalation climbs on `inconclusive`. Only when the model changed files
  (a model that changed none had nothing to check), with time left and a
  next model; the next model is told nothing could check the work and
  asked to finish it and add tests. Its own result is verified as usual,
  with its own fix attempts. Not under Docker (no model switch there).
- **A local model gets its own step limit, 150 (2026-12-14).** The
  Author asked to raise the 50-step limit for local models, which take
  more, smaller steps at no cost; cloud models keep 50 (no extra spend).
  New setting `CERTO_MAX_ITERATIONS_LOCAL`; `--max-steps N` sets both.
  Local = the model id's provider is a local server or its address is
  private (`is_local_model`, as for prices). The SDK reads the limit at
  each run, so an `--auto-model` switch sets the new model's limit. No
  saved bench run had hit 50 steps (82 logs), so this guards future
  larger tasks rather than fixing a measured loss; the 30-minute budget
  still bounds a slow model.
- **The GitHub Action: label to run, a pull request only for verified
  work, no secret the agent can read (2026-12-28).** The Author chose
  the Action as the next feature and agreed this design: an Action in
  Certo's repository plus a workflow file to copy; started by the label
  `certo` (only triage/write access can label, so strangers can't start
  paid runs); model in a repository variable, key in a secret, a cost
  cap per issue (default $2); `verified` work opens a pull request that
  closes the issue, other work with changes a draft, no changes only a
  comment. The issue text is untrusted and the agent has a shell, so:
  no GitHub token in the agent's step (checkout without stored
  credentials, the Action also removes any), and the key reaches Certo
  through `--api-key-file`, deleted before the agent starts. Not through
  the environment or `--api-key`: a process's starting environment and
  command line stay readable by its children on Linux even after
  `os.environ` is cleared. One model for now (model files with keys for
  `--escalate` would need the same care). Goes into 0.2.8, unreleased.
- **A program that stops with its usage line may exit 1 too**
  (2027-01-01, supersedes the exit-2-only part of "A program that stops
  with its usage line has started"). In the GitHub Action's trial a
  correct hand-written tool printed `usage:` and exited 1; the check
  failed it and the fix attempt went after correct code, the harm the
  first decision was about. Exit 1 or 2 with a line starting `usage:`
  passes; a Python traceback in the output fails it, so a crash after a
  usage line is still a crash.

- **Next (0.3): the models in one JSON file, keys where the user wants
  them (2027-01-01, the `next` branch only; supersedes there the
  2026-12-08 entry's "saved in the user settings file").** The Author
  wants one simple JSON file with everything in it, and keys for servers
  with no standard variable (Ollama, Basalt) need a place. The file is
  `~/.config/certo/config.json`: `model` in use and `models` by LiteLLM
  id, each with `base_url`, `api_key`, `timeout_seconds` when needed. A
  provider with a standard key variable (`OPENAI_API_KEY`, ...) keeps no
  key in the file; that variable is read. Any other key is written in the
  file (owner-only) or named as `${NAME}`, replaced when the file is
  read: the user's choice. The file feeds the same `CERTO_LLM_*`
  settings, between the folder's `.env` and the old user settings file;
  when it exists, the old file's four model lines are ignored, so a key
  is never paired with another model. The environment still comes first,
  for scripts and the Action. A server at an address gets `hosted_vllm/`,
  never `openai/`, so an OpenAI key is never sent to it.
- **Next (0.3): the interactive session never reads the folder's `.env`**
  (2027-01-01, the Author; the `next` branch). The folder is now the
  user's project, and its `.env` holds the app's settings and secrets.
  Read as Certo's settings, every line entered Certo's process, a
  `CERTO_LLM_MODEL` there beat `config.json`, and an app's
  `OPENAI_API_KEY` could become Certo's key. The session turns the
  folder source off for its whole life; `certo "task"`, scripts, the
  GitHub Action and the MCP server still read it, so nothing that works
  today breaks. A project's own Certo settings, if needed later, go in a
  file of Certo's, never in the project's `.env`.
- **Next (0.3): the setup lists the provider's own models** (2027-01-01,
  the Author: "tell it I have ChatGPT and it shows the available
  models"). One menu of cloud providers, exported keys first; the chosen
  provider's list endpoint (in `providers.toml`) is read with the key,
  so the choice is what that key can really use, and a refused key shows
  up before anything is saved. The list keeps only chat models LiteLLM's
  installed price list marks as calling tools: a model Certo can't drive,
  or one LiteLLM doesn't know, isn't offered; "Another model" still
  takes any id. Reading a list costs nothing.
- **Next (0.3): menus drawn as Claude Code draws them, and several
  answers where several make sense** (2027-01-01, the Author). One menu
  (`menus.Pick`) for the session and the terminal: `❯` on the current
  line, numbers, a number key answers a one-answer menu, Space ticks in
  a many-answer one, Esc leaves. In the session it is drawn above the
  input box, whose typing is off while it waits; the answer stays in the
  transcript as one line. It replaces prompt_toolkit's `choice()` for
  `certo init`'s questions too, so both look the same. The setup ticks
  several providers and several models per provider; a refused key
  leaves that provider out instead of bringing the menu back.
- **Next (0.3): local models by address, not by id; the setup edits what
  is there; `/model` is a menu** (2027-01-01, the Author: "not everyone
  knows their model id"). The setup's one menu lists the cloud
  providers, Ollama (address only, Enter keeps localhost), a model server
  at an address, and "another provider" (the only place an id is typed).
  Enter skips every typed question. With a `config.json`, the setup first
  shows its models, ticks their lines and models, reuses saved keys, and
  writes the whole list back: unticked models are removed, only added
  ones are tested, and unticking everything leaves the file as it was.
  `/model` opens a menu of the file's models; the pick is saved as the
  model in use (the shell's `CERTO_LLM_MODEL` still wins, so then it is
  for the session only), and its last line opens the setup.
- **Next (0.3): a provider's models newest first, with dates; other
  versions folded; long menus scroll and filter** (2027-01-02, the
  Author: OpenAI listed 54 models). The provider's own order is kept
  (OpenAI and Anthropic date each model); the recommended model is
  marked and ticked, no longer moved to the top. Dated copies whose
  plain name is also listed, and ids with a single-use word (audio,
  search, realtime, transcribe, tts, healthcare, latest), sit behind one
  "N more versions" line: on the live list, 25 main and 26 folded.
  Menus longer than 12 lines scroll and filter as you type (digits
  filter there too, so `6.1` works; in short menus a digit still jumps).
  Each menu shows the first menu's picks above it, so the user knows
  which provider it is for.
- **Next (0.3): the setup offers models too new for LiteLLM's price
  list** (2027-01-02, the Author agreed). Anthropic's two newest models
  were missing from the menu because no price list knew them. An
  unknown id is shown, marked "new: no price yet", when it differs from
  a model Certo can drive only in its numbers; picking it says that its
  cost is unknown and a cost limit can't stop it. Certo's own model list
  still refuses unpriced ids (the MiniMax M4 item in TODO.md): there the
  choice is Certo's, here it is the user's, with the warning.
