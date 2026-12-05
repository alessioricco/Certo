# Check that the app starts

Tests can pass on an app that doesn't start: a missing import in the
entry point, a wrong port, a server that stops at once. With one
setting, Certo starts the app itself after the project's own checks,
waits for it to answer over HTTP, and stops it again. An app that
doesn't start is a failed check, and goes back to the agent like a
failing test.

It is off until you set it. It is for apps that serve HTTP: a web app,
an API, a dev server.

## Set it up

Put the command that starts your app in `CERTO_APP_START`, in the
folder's `.env` or in the environment:

```bash
# The command that starts the app, run from the project folder.
CERTO_APP_START=python app.py
# The path that must answer (default: /).
CERTO_APP_URL=/health
# How long the app has to answer, in seconds (default: 30).
CERTO_APP_READY_SECONDS=30
```

Certo never guesses the command. More examples: `npm start`,
`node server.js`, `uvicorn main:app --port {port}`, `go run .`.

## The port

Certo picks a free port for each check, so two runs never collide and a
server you already have on port 8000 is left alone. The app learns the
port in two ways:

- the `PORT` environment variable, which most frameworks and hosting
  platforms already read;
- `{port}` in the command, replaced with the number, for a program that
  takes the port as an argument: `uvicorn main:app --port {port}`.

An app that always listens on a fixed port fails the check. During a
run Certo tells the agent the command, the port rule and the path, so
it builds the app to match.

## What passes

Certo asks `http://127.0.0.1:<port><path>` a few times a second:

- **Passed:** an answer with a status below 400 (a redirect is
  followed).
- **Failed:** the app ends before it answers; or it doesn't answer in
  time; or it keeps answering with an error status such as 404 or 500.
  The end of the app's output is kept for the report and for the agent.

Then Certo stops the app and every process it started, also when the
check fails.

Try it without an agent:

```text
$ certo verify .
Project: /home/you/notes (python)
  passed      pytest  (/home/you/notes/.venv/bin/python -m pytest -q)
  passed      entrypoint-ordering
  skipped     python app.py
  passed      app start  (python app.py  (started, then GET http://127.0.0.1:62565/health))

Verification: verified
```

The same app with the port fixed in the code:

```text
  failed      app start  (python app.py  (started, then GET http://127.0.0.1:62568/health))

--- app start output ---
the app did not answer at http://127.0.0.1:62568/health within 10s (last try: no answer ([Errno 61] Connection refused)). It must listen on the port in the PORT environment variable (62568 in this run)

Verification: failed
```

## How it counts in the verdict

- A failed start makes the verdict `failed`, and in a run the agent
  gets a fix attempt with the app's output.
- A start that passes doesn't make a project `verified` by itself. The
  project still needs its main check (tests or a build) to pass;
  without one the verdict stays `inconclusive`. An app that starts
  isn't yet an app that works.
- In a Python project, Certo normally runs each program once with no
  input (`python app.py`) to see that it doesn't crash. A server never
  ends, so that check would wait 5 minutes and end `timed_out`. With
  `CERTO_APP_START` set, the program the command starts is `skipped`
  there: the app check starts it instead.

## Limits

- **HTTP only.** A program with no HTTP port (a worker, a desktop app,
  a command-line tool) can't be checked this way.
- **One request.** Certo checks that one path answers. It doesn't click
  through the app or call its other routes. For that, write tests.
- **Not under Docker.** With `--execution docker` the check is reported
  as `unavailable` and doesn't run.
- **The app runs on your machine**, with your user's rights, like the
  project's tests. A start command that needs a database or a secret
  needs them present.
- **Not measured yet.** No benchmark has compared runs with and without
  it.

## Related

- [Verification by language](../reference/verification-by-language.md)
- [Settings](../reference/configuration.md): `CERTO_APP_START`,
  `CERTO_APP_URL`, `CERTO_APP_READY_SECONDS`
- [Make your project checkable](make-a-project-checkable.md)
- [How verification works](../concepts/how-verification-works.md)
