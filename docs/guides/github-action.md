# Turn issues into pull requests with the GitHub Action

This guide shows how to set up Certo's GitHub Action in a repository. You
add the label `certo` to an issue; an agent does the work in GitHub's
CI, Certo runs the project's own checks, and you get a pull request that
says what was checked and whether it passed.

It is new in 0.2.8 and has had one live trial, on a small test
repository with a local model ([the record](../benchmark/action-trial-0.2.8.md)):
try it on a test repository first.

## What happens

1. Someone with triage or write access adds the label `certo` to an
   issue.
2. The Action installs Certo, and gives the agent the issue's title and
   text as the task, on a new branch `certo/issue-<number>`.
3. When the agent stops, Certo runs the project's checks, as in any run
   (see [Verdicts](../reference/verdicts.md)).
4. Then, by the verdict:
   - **`verified`**: a pull request that closes the issue when merged,
     with the verdict, the checks, the model, the time, the cost and the
     changed files in its description.
   - **Another verdict, with files changed**: a *draft* pull request,
     with the failing checks and their output. It doesn't close the
     issue: finish it or close it.
   - **No file changed**, or the run couldn't start: no pull request.
5. In every case the issue gets a comment that says what happened, with
   a link to the pull request.

Adding the label again runs the issue again, on the same branch: the
pull request is updated, not duplicated.

## Set it up

1. **Copy the workflow.** Copy
   [`examples/certo-workflow.yml.example`](../../examples/certo-workflow.yml.example)
   to `.github/workflows/certo.yml` in your repository.
2. **Choose the model.** In the repository's *Settings > Secrets and
   variables > Actions*, add a **variable** `CERTO_LLM_MODEL` with a
   LiteLLM model id, such as `anthropic/claude-haiku-5-5` (see
   [OpenAI, Claude and Gemini](openai-claude-gemini.md)).
3. **Add the key.** In the same place, add a **secret**
   `CERTO_LLM_API_KEY` with that provider's API key.
4. **Let Actions open pull requests.** In *Settings > Actions >
   General*, turn on "Allow GitHub Actions to create and approve pull
   requests".
5. **Install your project's tools.** Certo runs your project's own
   checks and doesn't install toolchains. If your project needs Node,
   Go, Rust or Java, add their setup steps to the workflow before the
   Certo step, where the file says so. See
   [Verify in CI](verify-in-ci.md#what-ci-needs-installed).
6. **Create the label** `certo` (*Issues > Labels*).

Then add the label to an issue.

## The Action's inputs

| Input | Default | What it is |
|---|---|---|
| `model` | required | The model, as in `CERTO_LLM_MODEL`. |
| `api-key` | empty | The model's API key, from a secret. Not needed for a self-hosted model with `base-url`. |
| `base-url` | empty | A self-hosted model server's address, as in `CERTO_LLM_BASE_URL`. It must be reachable from GitHub's runners. |
| `max-cost` | `2` | The most one issue may cost, in US dollars, as `CERTO_MAX_TASK_COST`. |
| `max-minutes` | `30` | The time budget for one issue, as `--max-time`. Keep the job's `timeout-minutes` above it. |
| `certo-version` | the Action's own version | The Certo to install from PyPI, such as `0.2.8`, or a full install source such as `git+https://github.com/alessioricco/certo@main` to try an unreleased Certo. |
| `github-token` | the workflow's token | The token that pushes the branch and opens the pull request. |

Other Certo settings (such as `CERTO_MAX_VERIFY_RETRIES`) can be set
with `env:` on the job.

Its outputs: `verdict` (empty when the run gave none), `outcome` (`pr`,
`draft` or `comment`) and `pull-request` (the address, when one was
opened).

## Safety

The issue's text becomes the agent's task, and the agent runs commands
in the job. Treat a label as permission to run code from that issue.

- **Only people with triage or write access can add a label**, so a
  stranger who opens an issue can't start a run, or spend your money.
  Read an issue before you label it.
- **The agent never sees a GitHub token.** The workflow checks out the
  code with `persist-credentials: false`, the Action removes any stored
  token from the repository's git settings before the run, and only the
  step after the run pushes the branch and opens the pull request.
- **The agent can't read the model's key from its environment.** The
  Action hands the key to Certo in a file (`--api-key-file`), which
  Certo deletes before the agent starts, so the key is not in the
  environment or on the command line of any process the agent can see.
- **Every run has a cost cap and a time budget**, and the job has a
  time limit.

These make a hostile issue much harder to abuse, but they are not a
sandbox: the agent still runs commands on the runner with network
access. Don't label issues you haven't read.

## Good to know

- **Other workflows don't start on the pull request.** GitHub doesn't
  start workflows for a pull request opened with the workflow's own
  token, so your CI won't run on it by itself. To have it run, give the
  Action a personal access token or a GitHub App token as
  `github-token`, from a secret.
- **One model.** `--escalate` and `--auto-model` need model files with
  keys for every model, which the Action doesn't set up yet.
- **The branch is overwritten.** Each run on an issue force-pushes
  `certo/issue-<number>`; changes pushed there by hand are lost on the
  next run.
- Only the files Certo saw the run change are committed: never an
  environment or a cache it created.

## Related

- [Verify in CI](verify-in-ci.md): the checks alone, with no agent
- [Write a task Certo can check](write-a-good-task.md): what makes a good issue
- [The JSON result](../reference/json-result.md): what the Action reads
- [Keep costs down](keep-costs-down.md)
