"""custom_tools/project_reader.py: read-only tools kept inside the project.
Executors are called directly, with constructed actions; no model."""

from __future__ import annotations

import os

from openhands.tools.glob.definition import GlobAction
from openhands.tools.grep.definition import GrepAction

from certo.custom_tools.project_reader import (
    MAX_LINES,
    ProjectGlobExecutor,
    ProjectGlobTool,
    ProjectGrepExecutor,
    ProjectGrepTool,
    ReadFileAction,
    ReadFileExecutor,
    ReadFileTool,
    inside,
    is_settings_file,
    read_only_tools,
)


def _project(tmp_path):
    root = tmp_path / "app"
    (root / "src").mkdir(parents=True)
    (root / "src" / "server.py").write_text(
        "".join(f"line {n}\n" for n in range(1, 11)) + "PORT = 8080\n", encoding="utf-8"
    )
    (root / ".env").write_text("CERTO_LLM_API_KEY=sk-not-real\n", encoding="utf-8")
    (root / ".env.example").write_text("CERTO_LLM_API_KEY=\n", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("PORT = 1\n", encoding="utf-8")
    return root


def test_inside_keeps_paths_in_the_project(tmp_path):
    root = _project(tmp_path)
    assert inside(root, "src/server.py") == (root / "src" / "server.py").resolve()
    assert inside(root, ".") == root.resolve()
    assert inside(root, "../secret.txt") is None
    assert inside(root, str(tmp_path / "secret.txt")) is None
    os.symlink(tmp_path / "secret.txt", root / "link.txt")
    assert inside(root, "link.txt") is None  # a link out of the project


def test_settings_files_are_never_read_but_the_example_is(tmp_path):
    root = _project(tmp_path)
    read = ReadFileExecutor(str(root))
    refused = read(ReadFileAction(path=".env"))
    assert refused.is_error and "sk-not-real" not in refused.body
    assert is_settings_file(root / ".env.local") and not is_settings_file(root / ".env.example")
    assert not read(ReadFileAction(path=".env.example")).is_error


def test_read_file_gives_numbered_lines_a_window_at_a_time(tmp_path):
    root = _project(tmp_path)
    read = ReadFileExecutor(str(root))
    first = read(ReadFileAction(path="src/server.py", limit=3))
    assert first.body.splitlines()[:4] == [
        "src/server.py",
        "1  line 1",
        "2  line 2",
        "3  line 3",
    ]
    assert "Lines 1-3 of 11; read on from line 4." in first.body
    end = read(ReadFileAction(path="src/server.py", offset=11))
    assert "11  PORT = 8080" in end.body and "(the end)" in end.body
    big = read(ReadFileAction(path="src/server.py", limit=MAX_LINES * 5))
    assert "Lines 1-11 of 11" in big.body


def test_read_file_refuses_what_it_cant_read(tmp_path):
    root = _project(tmp_path)
    (root / "logo.png").write_bytes(b"\x89PNG\0\0data")
    read = ReadFileExecutor(str(root))
    for path, words in (
        ("../secret.txt", "outside the project"),
        ("src", "is a folder"),
        ("missing.py", "doesn't exist"),
        ("logo.png", "isn't a text file"),
    ):
        observation = read(ReadFileAction(path=path))
        assert observation.is_error and words in observation.body, path


def test_grep_searches_only_inside_the_project(tmp_path, monkeypatch):
    root = _project(tmp_path)
    monkeypatch.chdir(tmp_path)  # Certo's own folder is not the project
    grep = ProjectGrepExecutor(working_dir=str(root))
    found = grep(GrepAction(pattern="PORT", path="src"))
    assert not found.is_error and any("server.py" in m for m in found.matches)
    outside = grep(GrepAction(pattern="PORT", path=str(tmp_path)))
    assert outside.is_error and "outside the project" in outside.text


def test_glob_lists_only_inside_the_project(tmp_path, monkeypatch):
    root = _project(tmp_path)
    monkeypatch.chdir(tmp_path)
    glob = ProjectGlobExecutor(working_dir=str(root))
    found = glob(GlobAction(pattern="**/*.py"))
    assert not found.is_error and any(f.endswith("server.py") for f in found.files)
    for action in (
        GlobAction(pattern="../*.txt"),
        GlobAction(pattern=str(tmp_path / "*.txt")),
        GlobAction(pattern="*.txt", path=".."),
    ):
        refused = glob(action)
        assert refused.is_error and not refused.files, action


def test_the_tools_are_read_only_and_have_no_terminal_or_editor():
    names = [t.name for t in read_only_tools()]
    assert names == [ProjectGlobTool.name, ProjectGrepTool.name, ReadFileTool.name]
    assert not {"terminal", "file_editor", "run_tests"} & set(names)
