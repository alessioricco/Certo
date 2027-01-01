# Verification by language

What Certo checks for each kind of project, and which files decide the
project type. It is for looking things up. Certo only runs commands that
the project itself sets up; it never invents one.

## How Certo finds the project

Certo looks for these files in the folder, then in subfolders up to four
levels down, skipping folders such as `node_modules`, `.git`, `.venv`,
`venv`, `dist` and hidden folders:

| Project type | Files |
|---|---|
| Python | `pyproject.toml`, `setup.py`, `setup.cfg` |
| Node / JavaScript / TypeScript | `package.json` |
| Go | `go.mod` |
| Rust | `Cargo.toml` |
| Java with Maven | `pom.xml` |
| Java with Gradle | `build.gradle`, `build.gradle.kts`, `settings.gradle`, `settings.gradle.kts` |

- A file in the folder itself always wins. If one folder has several (for
  example `pyproject.toml` and `package.json`), the first row of the table
  wins.
- Otherwise the shallowest match wins. If two different folders match at
  the same depth (for example `frontend/` and `backend/`), the project is
  **ambiguous**: nothing is checked, the verdict is `inconclusive`, and the
  note names every candidate. Run Certo from the sub-project instead.
- With none of these files, a folder with `.py` files is treated as
  Python. The checks run from the folder that holds every folder with
  `.py` files: for a `game/` package and a `tests/` folder side by side,
  that is the folder above them.
- Otherwise the type is **unknown**: nothing is checked and the verdict is
  `inconclusive`. The note lists the files found.

## What runs

The main check decides `verified`. The other checks can only turn a pass
into a failure, never a failure into a pass.

| Project type | Main check | Other checks |
|---|---|---|
| Python | `pytest -q` | `ruff check .`, if ruff is configured; `mypy .`, if mypy is configured; for every program with an `if __name__ == "__main__":` block: the entry-point order check and `python <file>` |
| Node | `npm run build` if a `build` script exists, else `npm test` if a real `test` script exists | `npm test`, `npm run lint`, `npm run typecheck` (or `type-check`): each one only if the script exists and is not the main check; `eslint .`, if ESLint is configured and there is no `lint` script; `tsc --noEmit`, if there is a `tsconfig.json` and no type-check script |
| Go | `go test ./...` | `go vet ./...` |
| Rust | `cargo test` | `cargo check`, `cargo clippy` |
| Java (Maven) | `./mvnw test` (`mvnw.cmd test` on Windows) if the wrapper exists, else `mvn test` | none |
| Java (Gradle) | `./gradlew test` (`gradlew.bat test` on Windows) if the wrapper exists, else `gradle test` | none |

A missing optional tool makes its check `unavailable`, never `failed`:
for example `cargo clippy` without the clippy component. The note under the
verdict names it.

Every check runs with no input (standard input closed) and a 300-second
time limit. A command that waits for input fails at once instead of
hanging.

## Python in detail

**Environment.** Every Python command runs with the project's own
interpreter, never Certo's. Certo uses the project's `uv.lock` (through
`uv run`) or a working `.venv/` or `venv/`, and creates `.venv` if there is
none. If there are test files (`test_*.py` or `*_test.py`) but no pytest,
Certo installs pytest into the project environment (5-minute limit). If
that fails, pytest is `unavailable`. See
[Work on an existing project](../guides/work-on-an-existing-project.md#python-projects-get-their-own-environment).

Virtual environments use `Scripts/python.exe` on Windows and `bin/python`
on macOS and Linux. Docker uses the container's Linux layout regardless of
the host OS.

**Configured** means:

- ruff: a `[tool.ruff]` section in `pyproject.toml`, or a `ruff.toml` or
  `.ruff.toml` file;
- mypy: a `[tool.mypy]` section in `pyproject.toml`, or a `mypy.ini` or
  `.mypy.ini` file.

ruff and mypy count only when installed in the project environment. Certo
doesn't install them. A configured but missing tool is a limitation, not a
failure. Other tools (flake8, pylint, pyright) are not run.

**Entry points.** Certo finds every `.py` file with a top-level
`if __name__ == "__main__":` block, up to four levels down, skipping
`tests/` and `test/` folders. For each one:

- **Entry-point order** (no command runs; Certo reads the file): the
  `__main__` block must be the last thing in the file. A function or class
  defined after it doesn't exist yet when the program runs, even though
  tests that import the file see it. This check exists because of a real
  bug; see [Why agents lie](../concepts/why-agents-lie.md).
- **`python <file>`** runs the program with no input. A file inside a
  package (a folder with `__init__.py`) runs as a module instead, the way
  such code is meant to run: `game/__main__.py` runs as `python -m game`,
  `game/cli.py` as `python -m game.cli`. It proves the
  program starts without crashing. It can't test menus or prompts, because
  nobody types anything. A program that crashes when input ends (an
  uncaught `EOFError`) fails this check. A command-line program that
  needs arguments passes when it stops with its usage line (a line that
  starts with `usage:`) and exit code 2, as `argparse` and `click` do, or
  exit code 1, as many hand-written tools do: it started, and asked for
  arguments. A Python traceback in the output still fails it.

## Node in detail

A `test` script that is npm's placeholder (`echo "Error: no test
specified" && exit 1`) doesn't count. `npm test`, `lint` and `typecheck`
run with `CI=true`, so test runners don't start in watch mode. Certo runs
the scripts as they are; it doesn't read jest or vitest settings.

If `package.json` has neither a `build` nor a real `test` script, the main
check is `unavailable` and the verdict is `inconclusive`.

**ESLint and TypeScript without a script.** A project can configure
ESLint or TypeScript and have no script for it. Certo then runs the tool
itself, as it runs ruff for a Python project:

- `eslint .` when the project's folder has an ESLint config
  (`eslint.config.js` and its `.mjs`, `.cjs`, `.ts`, `.mts`, `.cts`
  forms, `.eslintrc`, `.eslintrc.js`, `.cjs`, `.json`, `.yaml`, `.yml`,
  or `eslintConfig` in `package.json`) and `package.json` has no `lint`
  script;
- `tsc --noEmit` when it has a `tsconfig.json` and `package.json` has no
  `typecheck` or `type-check` script.

The project's own script always wins. Each tool runs from the project's
`node_modules` (`npx --no-install`), with `CI=true`; Certo never
installs it. A tool that is configured but not installed makes its
check `unavailable`, never `failed`, and so does an ESLint that no
longer reads the project's `.eslintrc` file (ESLint 9 and later read
only `eslint.config.*`). From a real run, with ESLint and TypeScript
installed and an error for each (paths shortened):

```text
--- eslint . output ---

/project/bad.js
  1:7  error  'unused' is assigned a value but never used  no-unused-vars

✖ 1 problem (1 error, 0 warnings)

--- tsc --noEmit output ---
src/b.ts(1,14): error TS2322: Type 'string' is not assignable to type 'number'.

Verification: failed
```

And with a `tsconfig.json` but TypeScript not installed:

```text
  passed      npm test  (npm test)
  unavailable tsc --noEmit

Verification: verified
  - tsc --noEmit: tsc is configured but not installed in the project (node_modules); type checking was not verified
```

**No tests.** A test script can succeed without running a test:
`node --test` with no test files, Mocha with an empty test file
(`0 passing`), or any runner when every test is skipped. Certo reads how
many tests `npm test` ran, passed plus failed, from the summary of the
runner it recognises:

| Runner | Summary Certo reads |
|---|---|
| `node --test` | `# pass 2` and `# fail 0` (or `ℹ pass 2` with the spec reporter) |
| Jest | `Tests:       1 failed, 1 skipped, 1 passed, 3 total` |
| Vitest | `Tests  1 failed \| 1 passed \| 1 skipped (3)` |
| Mocha | `2 passing`, `1 failing` |

Skipped and pending tests don't count, and Jest's or Vitest's
`No tests found, exiting with code 0` counts as none. None makes the
check `skipped` and the verdict `inconclusive`, not `verified`. From a
real `certo verify` on a project whose `package.json` has
`"test": "node --test"` and no test file (the path to `npm` is
shortened):

```text
  skipped     npm test  (npm test)
Verification: inconclusive
```

A test runner whose output Certo doesn't recognise is judged by its exit
code alone, as before.

## Any language: the app starts (opt-in)

With `CERTO_APP_START` set, one more check runs after the ones above,
whatever the language: `app start`. Certo runs your command from the
project folder with a free port in the `PORT` environment variable,
asks `CERTO_APP_URL` (default `/`) on that port until it answers with a
status below 400, and stops the app. The app ending first, no answer
within `CERTO_APP_READY_SECONDS` (default 30), or only error statuses,
fail the check. It is never the main check: it can make the verdict
`failed`, and can't make it `verified` without passing tests or a build.
In a Python project, the `python <file>` run of the program your command
starts is `skipped`, because a server never ends. Under `--execution
docker` the check is `unavailable`. See
[Check that the app starts](../guides/check-that-the-app-starts.md).

## Missing tools

When the tool for a project type isn't installed (`npm`, `go`, `cargo`,
`mvn` or `gradle`), its checks are `unavailable` and the verdict is
`inconclusive`. Install the tool, or run in an environment that has it.

## Go, Rust and Java: no tests

`go test ./...`, `cargo test`, `mvn test` and `gradle test` succeed when
the project has no tests. Certo reads what they ran, and when it was
nothing, the check is `skipped` and the verdict `inconclusive`, not
`verified`:

- **Go:** no package with tests (`go test` prints `[no test files]` for
  each one). A Go package without tests next to one with tests, such as
  a `cmd/server` folder, is fine.
- **Rust:** 0 tests across every `test result:` line of `cargo test`.
- **Maven:** Surefire printed `No tests to run.`, or its `Tests run:`
  summaries add up to no test that wasn't skipped.
- **Gradle:** every test task printed `NO-SOURCE` (no test files) or
  `SKIPPED`. Gradle prints no test count, so a project whose tests are
  all disabled still counts as tested. When Gradle's output goes to a
  terminal it lists no tasks, and that counts as tested too.

## Not covered

Ruby, PHP, .NET, C and C++, and any other ecosystem are detected as
unknown. A standalone HTML or JavaScript page with no `package.json` is not
run: open it in a browser, or add a `package.json` with a `test` script.

## Related

- [Make your project checkable](../guides/make-a-project-checkable.md):
  how to set a project up for these checks.
- [Verdicts](verdicts.md)
- [How verification works](../concepts/how-verification-works.md)
