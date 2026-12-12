# Certo v0.2.8

Not released yet.

- **Ask about your project without starting a task.** In the
  interactive session, `/explain QUESTION` answers from the project's
  files: the agent can only list, search and read them, with no
  terminal and no editor, so nothing changes, no checks run and there
  is no verdict. On Haiku a question about a small project took 14
  seconds and $0.0012; the same question sent as a task ran 12 minutes,
  cost $0.023 and changed three files
  ([the record](../benchmark/explain-0.2.8.md)). `certo explain` does the same from
  the command line. To ask about Certo itself, `?` and `/ask` work as
  before.
