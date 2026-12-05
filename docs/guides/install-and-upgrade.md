# Install, upgrade and remove Certo

This guide covers every way to install Certo, the optional parts, and
how to upgrade or remove it. For a first try, the one path in
[Getting started](../getting-started.md) is enough.

## What you need

- **Python 3.12 or newer.** `python3 --version` shows yours (on Windows:
  `py --version`). With uv you don't need to install Python yourself:
  uv downloads one for Certo if yours is older.
- **git**, for [checkpoints](checkpoints.md) (`certo rollback`). Without
  it Certo runs, and takes no checkpoints.

## Install with uv (recommended)

[uv](https://docs.astral.sh/uv/getting-started/installation/) installs
Certo as a command in its own environment, apart from your other Python
packages:

```bash
uv tool install certo
certo --version
```

If the shell then says `certo: command not found`, uv's folder for
commands isn't on your `PATH` yet: run `uv tool update-shell` and open a
new terminal.

## Install with pip

Install into a virtual environment, not into the system Python (on many
systems pip refuses that with `externally-managed-environment`).

macOS and Linux:

```bash
python3 -m venv ~/.venvs/certo
~/.venvs/certo/bin/pip install certo
export PATH="$HOME/.venvs/certo/bin:$PATH"
```

Windows (PowerShell):

```powershell
py -m venv $HOME\.venvs\certo
& $HOME\.venvs\certo\Scripts\pip install certo
$env:Path = "$HOME\.venvs\certo\Scripts;$env:Path"
```

The last line of each lasts for that terminal only. Add it to your shell
profile to keep it.

## Optional parts

The plain install runs tasks, checks projects and benchmarks models.
Some features need more packages, which you ask for by name in square
brackets:

| Extra | For | Guide |
|---|---|---|
| `sandbox` | Running the agent in a Docker container (`--execution docker`). You also need Docker itself. | [Run in Docker](run-in-docker.md) |
| `server` | `certo-server`, Certo over HTTP and WebSocket. | [Run as a server](run-as-a-server.md) |
| `store-sqlite`, `store-mysql`, `store-postgres`, `store-redis` | Keeping the server's task records in a database. | [Keep task records](run-as-a-server.md#keep-task-records) |

```bash
uv tool install "certo[sandbox]"            # one extra
uv tool install "certo[sandbox,server]"     # several
pip install "certo[sandbox]"                # with pip, in Certo's environment
```

Keep the quotes: most shells read square brackets as a pattern. If Certo
is already installed, add `--force` to the `uv tool install` line; with
pip, run the line as it is. Your settings are not touched.

The MCP server (`certo mcp`) needs no extra.

## After installing

Run `certo init` once: it asks for a model and saves your settings
([Getting started](../getting-started.md#2-save-your-settings-certo-init)).
`certo check` then tests that the model answers.

Your settings live outside the installation, in one folder, the same on
macOS, Linux and Windows: `~/.config/certo/` (or
`$XDG_CONFIG_HOME/certo/` when that is set). It holds `.env` (settings
and keys) and, once you use them, your model files and the record of
your runs. See [Configuration](../reference/configuration.md).

## Upgrade

```bash
uv tool upgrade certo          # installed with uv
pip install -U certo           # installed with pip, in Certo's environment
certo --version
```

When a newer version is on PyPI, `certo` says so in one line at the end
of a command (`CERTO_UPDATE_CHECK=0` turns that off). If you use Docker
mode, remove the agent image after an upgrade, so the
next Docker run builds it again with the new code:

```bash
docker rmi certo/agent-server:local
```

What changed in each version is in the
[release notes](https://github.com/alessioricco/certo/releases).

## Remove

```bash
uv tool uninstall certo        # installed with uv
pip uninstall certo            # installed with pip (or delete the virtual environment)
```

This leaves your settings folder, which holds your API keys. Delete
`~/.config/certo/` too if you don't plan to come back. Projects Certo
worked on keep a `.certo/` folder with their run records and
checkpoints; delete it in a project to remove them.

## If it doesn't work

See [Troubleshooting](../troubleshooting.md): it starts with the
problems of a first install.

## Related

- [Getting started](../getting-started.md)
- [Run in Docker](run-in-docker.md)
- [Configuration](../reference/configuration.md)
