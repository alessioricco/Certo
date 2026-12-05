# Run in Docker

This guide shows how to run the agent inside a Docker container instead of
directly on your machine. The agent's terminal commands then run in the
container, while the project files stay in a normal folder on your disk.

> **Experimental.** Docker execution works and is tested, but isn't yet proven in real use, and may change between minor versions. See [Experimental features](../README.md#experimental-features).

## What you need

**1. Docker.** Certo uses the `docker` command, so any Docker that
gives you one works:

- macOS and Windows: [Docker Desktop](https://docs.docker.com/desktop/).
  Start it, and wait until it says it is running.
- Linux: [Docker Engine](https://docs.docker.com/engine/install/). Your
  user must be allowed to run `docker` without `sudo`
  ([Docker's post-install steps](https://docs.docker.com/engine/install/linux-postinstall/)).

Check it:

```bash
docker ps
```

A table of containers, even an empty one, means Docker is ready.
`Cannot connect to the Docker daemon` means it isn't running yet.

**2. Certo with the `sandbox` extra.** The extra adds the two packages
Certo talks to the container with:

```bash
uv tool install "certo[sandbox]"      # or: pip install "certo[sandbox]"
```

If Certo is already installed without it, install it again with the
extra: `uv tool install --force "certo[sandbox]"`, or
`pip install "certo[sandbox]"` in the same environment. Your settings
and model files stay as they are. More on installing:
[Install, upgrade and remove Certo](install-and-upgrade.md).

**3. A model the container can reach.** Set up a model as for any run
(`certo init`). In Docker mode the model is called from inside the
container, so:

- a cloud model works as it is: its key travels with the run;
- a model server on your own machine (Ollama, LM Studio) is not at
  `localhost` for the container. On Docker Desktop the name
  `host.docker.internal` points at your machine, so
  `CERTO_LLM_BASE_URL=http://host.docker.internal:11434` is the address
  to try; a server on another machine keeps its normal address. This
  has not been tried with Certo yet.

About 4 GB of free disk is enough: the image is 3.1 GB.

## The image

The agent runs in the image `certo/agent-server:local`, which adds
Certo's own tools to the published OpenHands agent-server image. Certo
builds it the first time you use Docker mode, and you don't run
`docker build` yourself. Everything the build needs is in the installed
package, so it works the same from `pip install`, `uv tool install` and
a checkout of the repository. (Before Certo 0.2.6 the build needed a
checkout.)

The first build downloads the base image (3.1 GB), which takes a few
minutes on a normal connection. After that the build itself takes
seconds, because it only copies a few of Certo's files on top.

Once the image exists, Certo uses it and doesn't rebuild it. To use an
image with another name, set `CERTO_DOCKER_IMAGE`.

**After upgrading Certo, remove the image**, so the next Docker run
builds it again. It holds a copy of Certo's tool code, and an old image
keeps the old code:

```bash
docker rmi certo/agent-server:local
```

To see the images you have, and to free the disk when you stop using
Docker mode:

```bash
docker images
docker rmi certo/agent-server:local ghcr.io/openhands/agent-server:latest-python
```

## Run a task

```bash
certo "Add a /version endpoint" --project my-api --execution docker
```

Or set `CERTO_EXECUTION=docker` to make it the default.

- The task's folder is mounted in the container at `/workspace`. Files the
  agent writes appear in the same folder on your disk as with local runs.
- Certo's checks run inside the container too, with the same tools and the
  same Python environment (`/workspace/.venv`) as the agent.
- The container is removed when the run ends, whether it succeeded or not.

## What a first run looks like

From a real run of Certo 0.2.6 installed from its package, with no
checkout of the repository
([the record](../benchmark/docker-run-0.2.6.md); the folder and the
image name are changed here to the usual ones). The banner says where
the run happens:

```text
── Certo 0.2.6 ─────────────────────────────────────────────
  Model    openai/gpt-6-luna
  Folder   /home/you/work/hello
  Runs on  Docker (certo/agent-server:local)
  Checks   on, up to 2 fix attempts
  Limits   10 min · 50 steps
────────────────────────────────────────────────────────────
Building agent-server image 'certo/agent-server:local' (first run only)...
```

Docker then prints its build steps, and the Docker version it runs
with. While the container starts you may see a line `true` repeated,
and at the end a long line of letters and digits (the container's id):
they come from Docker and mean nothing is wrong. The agent's steps
follow, as in a local run. Inside the container the project is
`/workspace`, which is what the agent and the checks call it:

```text
Verification: verified

Run summary:
  Total running time: 1m 32s
  Models: openai/gpt-6-luna (effort default)
  Total tokens: 112,586 (input 111,132, of which cached 94,428; output 1,454)
  Total cost: $0.0033
```

The run report lists the check as it ran in the container:
`/workspace/.venv/bin/python -m pytest -q`.

With `--verbose` Certo also shows the container's own log, one line for
each request it gets (hundreds in a short run), marked `[DOCKER]`.

## Things to know

- **Toolchains.** Only what the image contains is available. The agent can
  install packages inside the container during a run. Java builds can't be
  verified with the standard image: it has no Maven or Gradle.
- **Python environments don't move between the container and your
  machine.** A `.venv` created in the container doesn't work on macOS or
  Windows, and the other way round. When you later run the same project
  locally, Certo rebuilds a `.venv` it created itself.
- **Platform.** Certo picks `linux/arm64` on Apple Silicon and ARM
  machines, `linux/amd64` otherwise. Set `CERTO_DOCKER_PLATFORM` only if
  you must; the wrong platform runs under emulation, which is slow or
  fails.
- **Automatic model selection** makes its first choice, but can't switch to
  the next model in the middle of a Docker run.

## If it doesn't work

| Symptom | Fix |
|---|---|
| `CERTO_EXECUTION=docker requires the 'sandbox' extra` | Install `certo[sandbox]`. |
| `Cannot connect to the Docker daemon` | Docker isn't running. Start Docker Desktop (or the Docker service on Linux) and check with `docker ps`. |
| The image build fails right away | Check that Docker is running (`docker ps`) and that you are online: the first build downloads the base image. With Certo older than 0.2.6 installed from pip, the build needs a checkout of the repository: upgrade Certo. |
| The model can't be reached, but works in a local run | The model is called from inside the container. A server on `localhost` isn't there: see "A model the container can reach" above. |
| `conversations/` and `bash_events/` folders appear in the project | The image was built by Certo older than 0.2.6. Remove it (`docker rmi certo/agent-server:local`) so the next run builds it again; the two folders can be deleted. |
| Hangs, or never becomes healthy | Check that Docker is running (`docker ps`) and that `CERTO_DOCKER_PLATFORM` is empty or matches your machine. |
| A custom tool works locally but not in Docker | See [Add custom tools](add-custom-tools.md#write-a-tool). |

## Related

- [Safety](../concepts/safety.md)
- [Configuration](../reference/configuration.md)
