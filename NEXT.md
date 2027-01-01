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
  in, like the other agents: no projects folder, no project names. The
  session never reads the folder's `.env` as settings: it is the
  project's, with the app's secrets (the headless mode still reads it). Going
  outside it, or using other tools on the machine, is discussed later.
- **One configuration file, in JSON, with everything in it.** No YAML, no
  layers of files to learn. It lives in the user's folder,
  `~/.config/certo/config.json` (or under `$XDG_CONFIG_HOME`), so every
  folder just works; a project's own small override file may come later.
  - **Keys:** a model of a provider with a standard key variable
    (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, ...) needs no key in the file:
    Certo reads that variable. Any other key (a local server that wants
    one) goes in the file, either written out or as `${NAME}`, which
    Certo replaces with the variable's value when it reads the file. The
    user chooses; Certo writes the file readable by its owner only.
  - **Shape:** `model` is the one in use; `models` lists each model the
    user set up, with its `base_url`, `api_key` or `timeout_seconds` when
    it needs them. `/model` switches between them.

    ```json
    {
      "model": "anthropic/claude-sonnet-5-5",
      "models": {
        "anthropic/claude-sonnet-5-5": {},
        "ollama/qwen4:35b-a3b-q4_K_M": {"base_url": "http://localhost:11434"},
        "hosted_vllm/qwen4": {"base_url": "http://server:8001/v1", "api_key": "${SERVER_KEY}"}
      }
    }
    ```
  - **With the 0.2 settings:** the environment's `CERTO_LLM_*` still come
    first (for scripts and the Action). When `config.json` exists, the
    model comes from it, not from the old `.env` settings file; the old
    file's other settings are still read until they have a place in the
    JSON. Setup offers to import an old file's model.
- **Setup runs by itself** when there is no `config.json` yet (the
  Author, 2027-01-01), even if a 0.2 model works; Ctrl-C leaves it.
- **Setup follows what is already there:**
  1. an existing configuration, if there is one;
  2. otherwise one menu of cloud providers, those with a key found in
     the environment first; then the provider's own list of models for
     that key, to choose from (the Author, 2027-01-01);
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

- Signing in with a subscription (ChatGPT, and others) instead of an API
  key, as Codex does: only if the provider's terms allow a third-party
  tool to use it, and LiteLLM supports it. API keys only until then (the
  Author, 2027-01-01).
- Whether the agent may work outside the project folder, and with which
  other tools on the machine.
- Escalation between models, and the rest of the multi-model machinery.
- The built-in skills for this mode: in the trial of the GitHub Action
  the agent rewrote the README in every run though nobody asked.
- When this branch replaces the 0.2 line on `main`.
