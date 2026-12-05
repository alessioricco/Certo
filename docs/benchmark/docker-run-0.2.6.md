# Record: a run in Docker from an installed Certo, 0.2.6

Until 0.2.6 Docker execution had only run in tests, against a fake
workspace, and the image could be built only from a checkout of the
repository. 0.2.6 ships the Dockerfile in the package
([Run in Docker](../guides/run-in-docker.md)). This is the first run
against a real container: one small task, twice.

## The setup

- **Date:** 2026-12-05.
- **Certo:** 0.2.6 (unreleased), built as a wheel from the repository
  after commit `f17f858` and installed with the `sandbox` extra into a
  new environment, in a folder with no checkout of the repository
  around it.
- **Docker:** Docker Desktop 4.101.0, engine 29.10.1, on macOS
  (Apple M1, `linux/arm64`).
- **Model:** `openai/gpt-6-luna`, default effort.
- **Task:** "Write hello.py that prints 'hello from the container', and
  a pytest test for it in test_hello.py that runs the script and checks
  its output."
- **Command:** `certo "<task>" --execution docker --max-time 10`, with
  `CERTO_DOCKER_IMAGE` set to a new image name, so the image was built
  by this run. The base image
  (`ghcr.io/openhands/agent-server:latest-python`, 3.1 GB) was already
  on the machine, so its download isn't in the times.

## Results

| Run | Image build | Verdict | Check, as run in the container | Run time | Whole command | Cost |
|---|---|---|---|---|---|---|
| 1 | from the package, seconds | `verified` | `/workspace/.venv/bin/python -m pytest -q`, passed | 2m 58s | 4m 21s | $0.0035 |
| 2, after the two fixes below | from the package, seconds | `verified` | the same, passed | 1m 32s | 2m 33s | $0.0033 |

The whole command includes building the image and starting and
stopping the container. The build sent 101 kB to Docker: the few files
the image copies.

## What the first run showed, and what changed

- **Two folders of the agent server appeared in the project:**
  `conversations/` and `bash_events/`, next to the project's files. The
  server keeps its records in folders relative to where it starts, and
  that is the project. The image now keeps them inside the container,
  where they go away with it. Run 2 left only the project's own files
  (`hello.py`, `test_hello.py`, `README.md`, `.venv`, `.certo`, `.git`).
  The saved conversation held no key: the two key fields in it were
  masked.
- **The output was mostly the container's log:** 373 of the first run's
  1,011 lines were `[DOCKER]` lines, one per request to the container.
  They now show only with `--verbose`; run 2 printed 593 lines.

## Still open

- Docker's build steps, its version report, a repeated line `true`
  while the container starts and the container's id are still printed.
- Escalation and automatic model selection haven't run in a real
  container, and neither has a model server on the same machine
  (`host.docker.internal`).
- One task, one model, one machine: a report from Linux or Windows is
  welcome on [#34](https://github.com/alessioricco/certo/issues/34).
