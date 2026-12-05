"""The run-the-app check (app_check.py), against real small servers."""

from __future__ import annotations

import os
import socket
import sys
import time

import psutil
import pytest

from certo.app_check import AppCheck, app_check_problem, run_app_check
from certo.project_env import LocalRunner
from certo.verification import app_outcome, run_full_verification

_SERVER = """\
import http.server, os, sys

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        ok = self.path in ("/", "/health")
        self.send_response(200 if ok else 404)
        self.end_headers()
        self.wfile.write(b"ok" if ok else b"no")

    def log_message(self, *args):
        pass

port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ["PORT"])
print("listening on", port, flush=True)
http.server.HTTPServer(("127.0.0.1", port), Handler).serve_forever()
"""


def _python() -> str:
    # Quoted, so a path with spaces stays one word of the command.
    return f'"{sys.executable}"'


@pytest.fixture
def project(tmp_path):
    (tmp_path / "server.py").write_text(_SERVER, encoding="utf-8")
    return tmp_path


def _listening(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _port_of(result) -> int:
    return int(result.command.rsplit("127.0.0.1:", 1)[1].split("/")[0])


def test_an_app_that_answers_passes_and_is_stopped(project):
    result = run_app_check(AppCheck(start=f"{_python()} server.py", ready_seconds=20), str(project))

    assert result.passed, result.summary
    assert "answered at http://127.0.0.1:" in result.summary and "HTTP 200" in result.summary
    port = _port_of(result)
    deadline = time.monotonic() + 5
    while _listening(port) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not _listening(port)


def test_the_port_can_go_into_the_command_and_the_path_is_asked(project):
    app = AppCheck(start=f"{_python()} server.py {{port}}", url="/health", ready_seconds=20)
    result = run_app_check(app, str(project))

    assert result.passed, result.summary
    assert result.command.endswith("/health)")
    assert "{port}" not in result.command


def test_an_app_that_ends_at_once_fails_with_its_output(project):
    (project / "server.py").write_text("import a_module_that_is_not_there\n", encoding="utf-8")
    result = run_app_check(AppCheck(start=f"{_python()} server.py", ready_seconds=20), str(project))

    assert not result.passed
    assert "ended (exit code 1) before it answered" in result.summary
    assert "a_module_that_is_not_there" in result.output
    assert result.exit_code == 1


def test_an_app_that_never_answers_fails_at_the_time_limit_and_is_stopped(project):
    (project / "server.py").write_text(
        "import time\nprint('started', flush=True)\ntime.sleep(600)\n", encoding="utf-8"
    )
    started = time.monotonic()
    result = run_app_check(AppCheck(start=f"{_python()} server.py", ready_seconds=1), str(project))

    assert not result.passed
    assert "did not answer" in result.summary and "within 1s" in result.summary
    assert "PORT environment variable" in result.summary
    assert "started" in result.output
    assert time.monotonic() - started < 15
    mine = psutil.Process(os.getpid()).children(recursive=True)
    assert not [p for p in mine if "server.py" in " ".join(p.cmdline())]


def test_an_answer_with_an_error_status_is_not_a_pass(project):
    app = AppCheck(start=f"{_python()} server.py", url="/missing", ready_seconds=2)
    result = run_app_check(app, str(project))

    assert not result.passed
    assert "HTTP 404" in result.summary


def test_a_command_that_is_not_there_fails_plainly(project):
    result = run_app_check(AppCheck(start="no-such-program-certo --serve"), str(project))

    assert not result.passed
    assert "'no-such-program-certo' was not found" in result.summary


@pytest.mark.parametrize(
    ("start", "url", "problem"),
    [
        ("python app.py", "/", None),
        ("python app.py", "http://127.0.0.1:{port}/health", None),
        ("", "/", "empty"),
        ('python "app.py', "/", "can't be read"),
        ("python app.py", "health", "must be a path"),
    ],
)
def test_settings_are_checked(start, url, problem):
    found = app_check_problem(start, url)
    assert (found is None) if problem is None else (problem in found)


def test_the_check_is_one_more_check_of_the_run_never_the_primary(project):
    app = AppCheck(start=f"{_python()} server.py", ready_seconds=20)
    run = run_full_verification(str(project), app=app)

    check = run.checks[-1]
    assert (check.name, check.status, check.primary) == ("app start", "passed", False)
    # No tests in this project: a start alone doesn't verify it.
    assert run.state == "inconclusive"


def test_a_failed_start_fails_the_run_with_the_output_for_the_agent(project):
    (project / "server.py").write_text("raise SystemExit('no config file')\n", encoding="utf-8")
    run = run_full_verification(
        str(project), app=AppCheck(start=f"{_python()} server.py", ready_seconds=20)
    )

    assert run.state == "failed"
    (failing,) = run.failing
    assert failing.name == "app start" and failing.exit_code == 1
    assert "no config file" in failing.output and "before it answered" in failing.output


def test_under_docker_the_check_is_reported_as_not_run(project):
    class _ContainerRunner:  # anything that isn't the host runner
        pass

    outcome = app_outcome(AppCheck(start="python server.py"), str(project), _ContainerRunner())

    assert outcome.status == "unavailable"
    assert "--execution docker" in outcome.summary


def test_without_the_setting_nothing_is_added(project):
    names = [c.name for c in run_full_verification(str(project), LocalRunner()).checks]
    assert "app start" not in names


def test_the_program_the_app_check_starts_is_not_also_run_to_its_end(project_venv, tmp_path):
    # `python server.py` with no input would wait for the server's time limit.
    project_venv(tmp_path)
    (tmp_path / "server.py").write_text(
        _SERVER.replace("port = int", "if __name__ == '__main__':\n    port = int")
        .replace("\nprint(", "\n    print(")
        .replace("\nhttp.server.HTTPServer", "\n    http.server.HTTPServer"),
        encoding="utf-8",
    )
    (tmp_path / "tool.py").write_text("if __name__ == '__main__':\n    print('done')\n")
    (tmp_path / "test_ok.py").write_text("def test_ok():\n    assert True\n")

    started = time.monotonic()
    run = run_full_verification(
        str(tmp_path), app=AppCheck(start="python ./server.py", ready_seconds=20)
    )

    by_name = {c.name: c for c in run.checks}
    assert by_name["python server.py"].status == "skipped"
    assert "CERTO_APP_START" in by_name["python server.py"].summary
    assert by_name["python tool.py"].status == "passed"  # other programs still run
    assert by_name["app start"].status == "passed", by_name["app start"].output
    assert run.state == "verified"
    assert time.monotonic() - started < 60
