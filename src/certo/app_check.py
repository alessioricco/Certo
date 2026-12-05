"""Run-the-app verification (opt-in): does the app start and answer?

Tests can pass on an app that doesn't start: a missing import in the
entry point, a wrong port, a server that exits at once. With
`CERTO_APP_START` set, Certo starts the app itself after the project's
own checks, waits for an HTTP answer on a port it chose, and stops the
app again. A failure is a failed check: it goes to the agent like a
failing test.

Certo never guesses the command: the user sets it (a `CERTO_*` setting,
so in server mode a caller can't supply one; see acceptance.py on why
callers get no command checks). The port is Certo's, a free one, given
to the app in the `PORT` environment variable and as `{port}` in the
command and the URL.

No SDK import. Local execution only: the caller reports the check as
unavailable under Docker.
"""

from __future__ import annotations

import os
import shlex
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass

DEFAULT_URL = "/"
DEFAULT_READY_SECONDS = 30
CHECK_NAME = "app start"
# How much of the app's output a report keeps: the end, where the error is.
_OUTPUT_TAIL_CHARS = 4000
_POLL_SECONDS = 0.25
_REQUEST_TIMEOUT_SECONDS = 2.0
_STOP_GRACE_SECONDS = 3.0


@dataclass(frozen=True)
class AppCheck:
    """What to start and where it must answer."""

    start: str  # the command, split like a shell line but run without a shell
    url: str = DEFAULT_URL  # a path on 127.0.0.1:{port}, or a full http(s) URL
    ready_seconds: int = DEFAULT_READY_SECONDS


@dataclass(frozen=True)
class AppResult:
    passed: bool
    command: str  # for the report: the command and the URL asked
    summary: str
    output: str
    exit_code: int | None = None  # the app's own, when it ended by itself


def app_check_problem(start: str, url: str) -> str | None:
    """Why these settings can't be used, or None. For config validation."""
    try:
        parts = shlex.split(start)
    except ValueError as exc:
        return f"the command can't be read ({exc})"
    if not parts:
        return "the command is empty"
    if not (url.startswith("/") or url.startswith(("http://", "https://"))):
        return "the URL must be a path starting with '/' or a full http(s) URL"
    return None


def free_port() -> int:
    """A TCP port nothing listens on now, on this machine."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _full_url(url: str, port: int) -> str:
    url = url.replace("{port}", str(port))
    if url.startswith("/"):
        return f"http://127.0.0.1:{port}{url}"
    return url


def _command(start: str, port: int) -> list[str]:
    parts = shlex.split(start, posix=os.name != "nt")
    if os.name == "nt":  # non-POSIX splitting keeps the quotes
        parts = [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]
    return [p.replace("{port}", str(port)) for p in parts]


# Never through a proxy: the app is on this machine.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _ask(url: str) -> tuple[bool, str]:
    """(answered with a status below 400, what happened in a few words)."""
    try:
        with _OPENER.open(url, timeout=_REQUEST_TIMEOUT_SECONDS) as response:
            return response.status < 400, f"HTTP {response.status}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        return False, f"no answer ({reason})"


def _stop(process: subprocess.Popen) -> None:
    """End the app and every process it started."""
    import psutil  # here, so reading the settings (config.py) doesn't need it

    try:
        parent = psutil.Process(process.pid)
        family = parent.children(recursive=True) + [parent]
    except psutil.Error:
        family = []
    for member in family:
        try:
            member.terminate()
        except psutil.Error:
            pass
    _, alive = psutil.wait_procs(family, timeout=_STOP_GRACE_SECONDS)
    for member in alive:
        try:
            member.kill()
        except psutil.Error:
            pass
    try:
        process.wait(timeout=_STOP_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()


def _tail(text: str) -> str:
    text = text.strip()
    if len(text) <= _OUTPUT_TAIL_CHARS:
        return text
    return "[...]\n" + text[-_OUTPUT_TAIL_CHARS:]


def run_app_check(app: AppCheck, root: str, env: Mapping[str, str] | None = None) -> AppResult:
    """Start `app` in `root`, wait until it answers, stop it. `env` holds
    extra environment variables (the project's own PATH, for one); `PORT`
    is added to them."""
    port = free_port()
    url = _full_url(app.url, port)
    command = _command(app.start, port)
    shown = f"{' '.join(command)}  (started, then GET {url})"
    full_env = {**os.environ, **(env or {}), "PORT": str(port)}
    # Popen looks the program up on this process's PATH on Windows, not on
    # the one passed in: resolve it against the project's.
    program = shutil.which(command[0], path=full_env.get("PATH"))
    if program is None and not os.path.isfile(os.path.join(root, command[0])):
        return AppResult(
            passed=False,
            command=shown,
            summary=f"the app could not be started: '{command[0]}' was not found",
            output="",
        )
    with tempfile.TemporaryFile() as log:
        try:
            process = subprocess.Popen(  # noqa: S603 - the user's own command, no shell
                [program or command[0], *command[1:]],
                cwd=root,
                env=full_env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=os.name != "nt",
            )
        except OSError as exc:
            return AppResult(
                passed=False,
                command=shown,
                summary=f"the app could not be started: {exc}",
                output="",
            )

        def output() -> str:
            log.seek(0)
            return _tail(log.read().decode("utf-8", errors="replace"))

        last = "no answer"
        deadline = time.monotonic() + app.ready_seconds
        try:
            while True:
                code = process.poll()
                if code is not None:
                    return AppResult(
                        passed=False,
                        command=shown,
                        summary=(f"the app ended (exit code {code}) before it answered at {url}"),
                        output=output(),
                        exit_code=code,
                    )
                ok, last = _ask(url)
                if ok:
                    return AppResult(
                        passed=True,
                        command=shown,
                        summary=f"the app started and answered at {url} ({last})",
                        output="",
                    )
                if time.monotonic() >= deadline:
                    return AppResult(
                        passed=False,
                        command=shown,
                        summary=(
                            f"the app did not answer at {url} within {app.ready_seconds}s "
                            f"(last try: {last}). It must listen on the port in the PORT "
                            f"environment variable ({port} in this run)"
                        ),
                        output=output(),
                    )
                time.sleep(_POLL_SECONDS)
        finally:
            _stop(process)
