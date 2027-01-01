# Certo next (0.3): the interactive version

This branch (`next`) builds a parallel version of Certo, decided with the
Author on 2027-01-01. `main` stays the released 0.2 line and gets fixes;
this branch can change freely until it is usable.

## Why

Certo was born as a worker for bigger agents and online services: it
gets a task, can't ask questions, must deliver, and proves the work with
the project's own checks. It switches between models by what each can
do (Haiku for one kind of task, Luna for another). That is what made it
good at its job, and what made its setup complex and hard to understand.

This version is for a person at the keyboard. It should look and feel
like Claude Code, Codex, Copilot and opencode, with the best of each, and
be so simple to set up and use that the Author uses it for their own
work. That is how it is judged: daily use, not the benchmark.

## Decisions

- **Same name, same command.** `certo` with no arguments opens the
  interactive session. The headless worker (one task, no questions, a
  verdict, several models) stays, for services, the GitHub Action and
  the MCP server.
- **The folder is the project.** Certo works on the folder it is started
  in, like the other agents: no projects folder, no project names. Going
  outside it, or using other tools on the machine, is discussed later.
- **One configuration file, in JSON, with everything in it.** No YAML, no
  layers of files to learn. Where it lives, and whether keys go in it or
  stay in the environment, is decided in slice 1.
- **Setup follows what is already there:**
  1. an existing configuration, if there is one;
  2. otherwise an OpenAI or Anthropic key found in the environment,
     offered to the user;
  3. then: do you also use a local model? If so, find it (Ollama, or a
     server at an address the user gives), test it, and save it.
- **It asks before editing files or running commands,** with "allow
  always" for the session or the project.
- **Must-haves:** plan mode; streaming with readable diffs; sessions that
  can be resumed, with project memory (`AGENTS.md`); MCP servers and
  skills; and Certo still works as an MCP server itself.
- **Checks help, they don't block.** After a turn that changed code the
  project's checks run and show their result; `/verify` runs them on
  demand. The user decides what to do with a failure.
- **One model by default,** switched with `/model`. Escalation between
  models, ladders, profiles and ratings stay in the headless mode for
  now; how much of them comes back here is discussed later.

## Slices

Each slice leaves the branch usable, and the Author tries it before the
next one.

0. This branch, this file, version 0.3.0.
1. **Setup and the configuration file:** the detection order above, in
   the session; the JSON file, its place and what goes in it.
2. **The screen:** streaming replies and tool calls, every edit as a
   diff, cost and context always visible. First check whether 0.2.7's
   session screen can carry it.
3. **Approvals:** ask, allow once, allow always (session or project);
   `/permissions` to see and change them.
4. **Plan mode:** the agent proposes a plan; the user approves or edits
   it; then it works.
5. **Sessions and memory:** `/resume`; `AGENTS.md` read at the start and
   updated when the user asks.
6. **MCP servers and skills** in the session; the MCP server mode kept
   working.
7. **Checks as a helper:** after a turn, and `/verify`.

## Later, to discuss

- Whether the agent may work outside the project folder, and with which
  other tools on the machine.
- Escalation between models, and the rest of the multi-model machinery.
- The built-in skills for this mode: in the trial of the GitHub Action
  the agent rewrote the README in every run though nobody asked.
- When this branch replaces the 0.2 line on `main`.
