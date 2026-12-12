# `certo explain` against a task, on one question (0.2.8)

One question about a small project, asked two ways on
`anthropic/claude-haiku-5-5`, on 2026-12-12: with `certo explain`, and
as an ordinary task (`certo --project ... "question"`, outside the
session). One run each: it shows what each way does, not an average.

| Way | Ended | Time | Cost | Files changed |
|---|---|---|---|---|
| `certo explain` | an answer | 14 s | $0.0012 | none (git status clean, same checksum) |
| as a task | `timed_out` | 743 s | $0.0232 | 3 (`README.md`, `notes/app.py`, `notes/test_app.py`) |

The question: *What happens if someone posts a note that is too big, and
is that tested?* The answer from `certo explain` (read 4 files) is in
[the commands reference](../reference/commands.md#certo-explain); it was
right: the 413 branch at 10,000 bytes, and no test for it.

As a task, the agent changed the server's default port, the test and the
README, then got stuck on how to check a server that doesn't exit, and
asked for a decision. Outside the session a task that changes nothing
is asked once to do something (see `unchanged`), which is part of why it
edited; in the session that push is off, but the agent still has a
terminal and an editor.

## The project

Three files and a README, in a git repository:

`notes/app.py`

```python
"""A small notes API."""
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

NOTES: list[str] = []


def port() -> int:
    return int(os.environ.get("PORT", "8000"))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = "\n".join(NOTES).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        if size > 10_000:
            self.send_response(413)
            self.end_headers()
            return
        NOTES.append(self.rfile.read(size).decode())
        self.send_response(201)
        self.end_headers()


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", port()), Handler).serve_forever()
```

`notes/test_app.py`

```python
from notes.app import port


def test_port_default(monkeypatch):
    monkeypatch.delenv("PORT", raising=False)
    assert port() == 8000
```

`README.md`: `# Notes` and `Run: python -m notes.app`; `notes/__init__.py` is empty.
