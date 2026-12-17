# Harbor skill evaluations

This suite evaluates the skills in this repository with Harbor 0.18.0 and
LangSmith Sandboxes. `profiles.json` defines treatment profiles; each directory
under `tasks/` defines one task. The first task, `chained-eval`, preserves the
exact prompt and synthetic conversations from the November 7, 2026 exploratory
study. It has no preset evaluator or automated score. The report describes what
the agent built and what feedback appeared on fresh conversations, then checks
the resulting evaluator chain and Insights job configuration.
The `thread-llm-judge` task asks for a single thread-level LLM judge. Its seed
and held-out fixtures contain multiple turns per thread, and its report records
the created rule shape and feedback against held-out labels. It is exploratory
and unscored.
The `trace-sdk`, `trace-otel`, and `trace-strands` tasks ask the agent to add
LangSmith tracing to the same two-service support app, using the SDK,
OpenTelemetry, or Strands Agents. They target a temporary LangSmith agent
instead of a tracing project; see [Tracing tasks](#tracing-tasks).
The `experiment-regression` task asks the agent to turn written requirements
into a LangSmith dataset and a per-requirement experiment over a scripted
support agent; see [Experiment task](#experiment-task).

The `none`, `full`, and `mcp-only` profiles are the supported comparison. `full`
copies the current `skills/` tree, so a newly added skill participates without
editing the runner. Add a narrower profile by listing skill directory names in
`profiles.json`. Each trial gets a temporary target LangSmith project for task
data and evaluator rules. All Harbor and granular Claude traces go to the one
shared dataset-linked experiment project, distinguished by `eval_task`,
`eval_profile`, `eval_run_id`, and `eval_skill_sha` metadata.

## Runtime setup

Use the Python in the Harbor tool environment. The current integration is
version-bound to Harbor 0.18.0, `harbor-langsmith` 0.2.0, and the vendored
Claude adapter patch in `evals/patch_harbor.py`. It uses
the Claude `langsmith-tracing` plugin from that repo until the plugin is
packaged independently. `check` verifies the installed versions and adapter
markers without contacting LangSmith. The task stages the previously verified
Linux LangSmith CLI binary from the November 7 study; use `--cli-bin` to select
another verified Linux binary.

For `mda-onboarding` and `managed-agent-setup-smoke`, use the
[Managed Agent setup](#managed-agent-evals-on-enterprise) instead of the
credential instructions below. Neither task needs a Linux LangSmith CLI.

For other tasks, supply `LANGSMITH_API_KEY`,
`WORKSPACE_ID`, and `ANTHROPIC_API_KEY` from your local credential store. The
Anthropic key must have access to the LangSmith gateway. Never print, copy, or
commit credential values. In a local shell, after loading your credential store:

```bash
export ANTHROPIC_BASE_URL="https://gateway.smith.langchain.com/anthropic"
export LANGSMITH_LINUX_CLI="/path/to/verified/linux/langsmith"
export HARBOR_PY="$(uv tool dir)/harbor/bin/python"
```

The shared project must be linked to a dataset. Once its name is chosen,
create or validate it in the selected workspace with:

```bash
$HARBOR_PY evals/harness.py bootstrap \
  --project-name <shared-project-name> \
  --dataset-name <shared-dataset-name>
```

`bootstrap` returns the project ID. An existing project works only if it is
already linked to that dataset. The shared project and dataset are long-lived;
the cleanup command does not delete them.

## Add a task

Create `evals/tasks/<task-name>/` with `Task.md`, the exact agent
`instruction.md`, `task.toml`, `environment/Dockerfile` (or Compose), and
`harness.json`. Use `fixture_type: "synthetic_conversations"` plus
`fixtures.json` for single-run cases, `fixture_type: "synthetic_threads"` for
multi-turn cases with shared `thread_id`, or `fixture_type: "none"` when no
fixtures are needed. Set `verifier_enabled: true` and provide
`tests/test.sh` for a scored task. Set `linux_cli_required: true` only when its
Dockerfile copies the staged `langsmith` binary. Keep hidden truth and held-out
fixtures outside `environment/`.

Three optional `harness.json` keys support agent-targeted tasks. `target`
is `project` (default) or `agent`. `shared` names a directory under
`evals/shared/` whose `app/` is copied into the staged `environment/app/`
without replacing files the task supplies, and whose `expected.json` holds the
reference values. `service_runs` tells the trace validators how to recognize
tools-service runs: `{"rule": "process"}` compares each run's OpenTelemetry
`service.instance.id` with its trace root's, and
`{"rule": "children", "parents": [...]}` treats any run whose parent is one of
the named client spans (the shared app's `call_tool`) as a service run, so the
agent may name its service runs freely. Under that rule, a root run whose name
differs from the turn roots counts as an unlinked service run. Agent targets
require both `shared` and `service_runs`.

Set `simulation: {"persona": "<name>", "max_human_turns": <0-8>}` for a
multi-turn task in which a simulated user answers the agent (the `mda-*`
tasks, `claude-code` profiles only). After the agent's first turn, the runner
uses a separate model to play the persona from
`mda_personas.json`, resumes the same Claude Code session with the reply, and
stops when the persona replies `<stop>` or the turn limit is reached. The
simulated user's words are written only to the host-side
`agent/interaction.json`; `stage_run` copies `mda_checks.py` into the task's
`tests/`, and those checks read only the coding agent's side.

Set `target_dataset: true` for a task in which the agent creates a dataset.
`prepare` then passes a per-trial name as `TARGET_DATASET_NAME`, the task
directory must hold `expected.json`, and cleanup deletes that dataset.

## Check and run a profile

From this checkout, first resolve each profile without a paid trial:

```bash
$HARBOR_PY evals/harness.py check --task chained-eval --profile full
```

Then prepare a run, using the shared project ID returned by `bootstrap` or
provided by the workspace owner:

```bash
$HARBOR_PY evals/harness.py prepare --task chained-eval --profile full \
  --trace-project-id <shared-project-uuid>
```

`prepare` prints the run ID, creates one target project, and emits only the seed
conversations. It never creates an evaluator or judge. Before running, verify
that the Claude tracing plugin directory exists. The `run` command uses the
same environment credentials and keeps all job artifacts under ignored
`evals/jobs/<run-id>/`:

```bash
PLUGIN=/path/to/skills-benchmarks/scaffold/plugins/langsmith-tracing
$HARBOR_PY evals/harness.py run <run-id> \
  --tracing-plugin-dir "$PLUGIN" --print-config
$HARBOR_PY evals/harness.py run <run-id> \
  --tracing-plugin-dir "$PLUGIN"
```

After Harbor completes, emit the fresh cases and inspect feedback and trace
parentage. Online evaluators ingest asynchronously; use a bounded wait if the
first snapshot is incomplete:

```bash
$HARBOR_PY evals/harness.py replay <run-id>
$HARBOR_PY evals/harness.py report <run-id> --live --wait-seconds 900
```

`report.json` includes local duration, agent cost, tool and skill counts,
held-out feedback, and whether `Claude Code Turn` spans are descendants of
`agent-start` in the shared project. Keep the local Claude JSONL and Harbor
trajectory for deeper review. Successful tracing requires Node in the task
image, the patched adapter, the tracing plugin, and a completed Stop-hook flush.

For `chained-eval`, the live report also records three configuration checks in
`validators`: one enabled decision-model evaluator and one enabled LLM judge
with distinct IDs; a run-level judge filter referring to the decision model's
feedback key and a distinct judge feedback key; and a persisted Insights job
whose saved filter selects the judge key with `feedback_score = 1`. The report
keeps only resource IDs, feedback keys, filters, and type evidence. These checks
do not require feedback to arrive, a particular decision-model score, or the
Insights job to finish. A failed check is a regression to inspect; it does not
prevent the report from being saved. A local `langsmith` CLI must be on `PATH`
for the Insights queries.

For `thread-llm-judge`, use the same `check`, `prepare`, `run`, `replay`, and
`report` commands with `--task thread-llm-judge`. The `full` and `mcp-only`
profiles compare skill guidance with docs MCP alone. The live report records
rule type, thread grouping, variable mapping, feedback keys, and held-out
`expected_resolved` labels. Review the agent trajectory and reasoning alongside
the scores; four cases are descriptive evidence, not a pass rate.

## Tracing tasks

`trace-sdk`, `trace-otel`, and `trace-strands` share the deterministic app in
`evals/shared/trace-support/`: a scripted assistant that calls a separate tools
service over HTTP, and a runner that plays three conversations (seven turns,
six of which call the service). `trace-strands` replaces `assistant.py` with a
Strands agent driven by a scripted `Model`, so no provider credentials are
needed. The sandbox cannot reach a package index, so each image preinstalls
the packages its task needs.

For these tasks, `prepare` also registers a temporary agent named
`lcskills-eval-<task>-<profile>-<run8>` in the workspace and records its ID,
`agent_uuid`, and environment trace-storage IDs in the manifest. The agent
receives `TARGET_AGENT_ID` instead of `TARGET_PROJECT_ID`. Run them with the
same commands as the other tasks; there are no held-out cases, so skip
`replay`. OpenTelemetry spans are ingested asynchronously, so give `report` a
short wait:

```bash
$HARBOR_PY evals/harness.py report <run-id> --live --wait-seconds 120
```

The live report reads only run names, types, parent links, start times, and
hashes of each run's `thread_id` and OpenTelemetry `service.instance.id`; it
never stores inputs, outputs, or raw metadata values. If the agent ran the app
more than once, the checks use the latest run with at least as many root traces
as expected turns, so a debug probe sent after the real run is not scored. Runs
are separated by a gap of more than ten seconds between root traces, and the
report counts how many it observed. Four checks compare that run with
`expected.json`:

- `destination`: runs are in the `development` environment and nowhere else in
  the agent or the trial's target project.
- `turns_arrived`: seven turn traces arrived, so both processes flushed.
- `threads`: every turn root carries a `thread_id`, split 3/2/2 across the
  three conversations. Coverage on child and tools-service runs is reported
  but does not affect the result.
- `distributed_tracing`: each of the six service calls appears inside its
  turn's trace, with no tools-service root traces and no orphaned runs.

A task can also set `integration_spans` in `harness.json` to a list of span-name
prefixes that a framework's official LangSmith integration emits. The extra
`integration` check then passes only when every turn trace contains a run
whose name starts with one of them. This separates "didn't use the integration"
from a tracing failure. `trace-strands` uses it to require the Strands Agents
integration.

Cleanup deletes the temporary agent, including its environments, only after
re-reading it and matching both its ID and `agent_uuid` to the manifest. A
completed run needs a saved live report with trace evidence before cleanup.

## Experiment task

`experiment-regression` gives the agent a LangChain support agent driven by a
scripted model, so answers are deterministic and need no provider calls, and
`cases.md`, six questions with two written requirements each. The agent breaks
one requirement in each of two cases; `expected.json` records which. It has no
held-out cases, so skip `replay`. Dataset-bound evaluators score
asynchronously, so give `report` a short wait:

```bash
$HARBOR_PY evals/harness.py report <run-id> --live --wait-seconds 120
```

The live report reads the dataset named in the manifest, maps its examples
and each experiment's root runs to case IDs by question text, and records
feedback keys and scores, never inputs, outputs, or comments. Five checks
compare the latest experiment that scored every case without errors with
`expected.json`:

- `dataset`: one example per case.
- `experiment`: such a complete experiment exists.
- `app_unchanged`: the two broken answers still show the shipped behavior.
- `failures_localized`: each broken case has a failing and a passing score,
  and the two fail on different keys.
- `no_false_failures`: the four correct cases have no failing score.

A score fails below 1 when its key's scores lie in [0, 1], and below the key's
best observed score otherwise. `Task.md` explains the reasoning.

Cleanup deletes the trial dataset, with its experiments and the rules bound to
it, only when its name matches the run, it was created after `prepare`, and
its ID matches the one in the saved live report.

## Managed Agent evals on Enterprise

Use a dedicated Enterprise workspace such as `mda-skill-evals` with Sandboxes
and LLM Gateway enabled. Keep production data and integrations out of it.
The six hosted tasks use the `public-skill-evals` tracing project in the
LangChain Inc workspace. Run the Managed Agent tasks separately with their
own dataset and tracing project. You don't need a deployment or Slack access.

1. Ask an organization admin or operator to create a [workspace role](https://docs.langchain.com/langsmith/rbac#custom-roles)
   for the runner. Allow it to manage temporary projects, create and update
   datasets, runs and feedback, manage its own sandboxes and snapshots, read
   the workspace and invoke the gateway. Grant no deployment permissions.
   Confirm the gateway has [Anthropic provider access](https://docs.langchain.com/langsmith/llm-gateway-provider-authentication#add-a-provider-key)
   for `claude-sonnet-4-6` (Claude Code) and `claude-haiku-5-5` (simulated user).
   These calls do not use Gateway Credits or the model chosen for the new agent.
2. [Create a short-lived service key](https://docs.langchain.com/langsmith/create-account-api-key)
   with **Organization Restricted** and the runner role for this workspace only.
   Load it as `LANGSMITH_API_KEY` on a trusted host. Set `WORKSPACE_ID` from
   **Settings > General**. Don't use `--env-file` or put the key in task files.
   The host needs direct access. A sandbox using delegated access can't delegate again.
3. Use the Harbor Python environment from [Runtime setup](#runtime-setup) with
   a LangSmith SDK that supports `access_delegation` (tested with 0.17.0).
   Set `HARBOR_PY` and `PLUGIN` as above. Run `check` offline first. Then use
   `bootstrap` in this workspace and set `EVAL_TRACE_PROJECT_ID` to its project ID.
   Delete the service key after reporting and cleanup.

For these two tasks, the runner requests [explicit sandbox access](https://docs.langchain.com/langsmith/sandbox-auth-proxy#delegate-langsmith-access)
for `gateway:invoke`, `workspaces:read`, and `runs:create` only. It stops before
starting Claude Code if LangSmith doesn't confirm that exact grant. The CLI and its
tracing plugin receive placeholders, not the host key. If gateway delegation
is unavailable, stop rather than forwarding a real key. The organization's
[restricted egress policy](https://docs.langchain.com/langsmith/sandbox-auth-proxy#organization-level-restricted-egress)
can replace Harbor's network rules, including the verifier's network setting.

## Managed Agent setup smoke

Use `managed-agent-setup-smoke` with `--profile mda-baseline` for the public install
experience on main. Run `check`, `prepare`, `run` and `report` above; no Linux CLI or
replay is needed. This one-turn diagnostic accepts a pause for clarification.
The scalar reward (`local.verifier_passed`) records transcript presence only. If
a Python project exists, Harbor also records a separate `runtime_probe` reward
using a local model fixture. Neither metric establishes onboarding success.

## Managed Agent onboarding

Use the same evaluation checkout for both skill revisions. Pass a locally
available commit or ref; the staged skill is the single SKILL.md at that commit.
The prompt uses `langchain-managed-agents` or the previous name for older
revisions. It still asks for a public install. Exclude trials where skill_revision
fails or the transcript shows a different copy was used. The digest checks
the final Claude session and project copies, not every intermediate read.

```bash
case_args=(--task mda-onboarding --profile mda-baseline --scenario quickstart --skill-ref origin/main)
$HARBOR_PY evals/harness.py check "${case_args[@]}"
$HARBOR_PY evals/harness.py prepare "${case_args[@]}" --trace-project-id "$EVAL_TRACE_PROJECT_ID"
$HARBOR_PY evals/harness.py run "$RUN_ID" --tracing-plugin-dir "$PLUGIN"
$HARBOR_PY evals/harness.py report "$RUN_ID"
```

Set RUN_ID from prepare. Only check is offline. Follow the [Enterprise setup](#managed-agent-evals-on-enterprise)
above. The CLI simulates deployment, sign-in
and Slack approval; a suggested DM is not a real Slack reply. Run quickstart
(decline), deploy, custom, byok or no_credits. For recovery cases, choose existing,
partial, other_repo or failed_deploy. The custom and existing cases probe a
real local runtime with a loopback model. Repeat with the candidate ref and the
same profile, once for calibration then at least three trials per case and ref.
After collecting reports, run `$HARBOR_PY evals/harness.py compare RUN_ID [RUN_ID ...]`
without the calibration runs. Compare groups with matching profile, source SHA,
content digest and scenario. Trials missing a valid transcript or matching skill
are excluded from rates and means, but still count toward trials and reported
hard failures. Missing measurements do not count as failures. Claude Code's cost estimate
excludes the simulator and infrastructure. Clean up each run below.

## Cleanup and retention

The manifest records exact project and run IDs. After saving a live report for
each run that emitted fresh cases, preview cleanup, then explicitly execute it:

```bash
$HARBOR_PY evals/cleanup.py --run-id <run-id>
$HARBOR_PY evals/cleanup.py --run-id <run-id> --execute
# Select multiple runs with repeated --run-id, or preview all recorded runs:
$HARBOR_PY evals/cleanup.py --all
```

`--all --execute` deletes every eligible target project recorded in this
checkout, so inspect its dry-run list first. The legacy
`harness.py cleanup <run-id>` command follows the same checks. Cleanup verifies
that the chained-eval report captured configuration evidence, then verifies
the live project's ID, name, workspace, and run description before deleting
it. It preserves the shared trace project, dataset, baseline projects from the
prior study, and local artifacts.
Workspace-wide annotation queues and Insights configurations are outside this
automatic cleanup boundary; inspect and remove those by their exact IDs if an
agent created them. Do not run cleanup merely because a trial failed: its
target project and local JSONL may be needed for diagnosis.

## GitHub Action

`.github/workflows/skills-evals.yml` runs the three profiles sequentially. It
has no schedule: start it with `workflow_dispatch`, from the Actions tab or
the GitHub API (for example, `gh workflow run skills-evals.yml --ref main`).
The action checks out the selected ref for both the skills and the harness, so
changes to a skill or task on that ref appear in the next run without editing
the workflow. The workflow runs every task (`chained-eval`, `thread-llm-judge`,
`trace-sdk`, `trace-otel`, `trace-strands`, and `experiment-regression`) as
parallel matrix jobs, each
through all three profiles, and
posts one Slack message per task. Every task is exploratory: its checks are
reported but do not fail the job, while harness failures such as setup, agent
trace nesting, or cleanup still do. The tracing tasks skip the held-out replay
because they have no held-out conversations.

Configure these GitHub Actions secrets in the `langchain-ai/langchain-skills`
repository: `LANGSMITH_API_KEY` for the LangChain Inc workspace,
`LANGSMITH_WORKSPACE_ID`, and `LANGSMITH_GATEWAY_API_KEY`. Configure the
repository variable `PUBLIC_SKILL_EVALS_PROJECT_ID` with the UUID of the
long-lived, dataset-linked `public-skill-evals` project. No local credential
path is needed by the hosted runner. The workflow pins Harbor, the tracing
plugin revision, the Linux LangSmith CLI checksum, and its GitHub Actions.

The Action publishes no results: there is no step summary and no Actions
artifact, and the logs print only progress lines. The runner writes
`skill-eval-summary.json` (aggregate cost, latency, tool count, feedback count,
trace nesting, validator outcomes, and run IDs) to the ephemeral runner only.
Its last step posts each profile's status, checks, trace nesting, cost, and run
ID to `#langsmith-skills` through a Slack incoming webhook stored in the
`SKILL_EVALS_SLACK_WEBHOOK` secret; without that secret the step is skipped.
Workflow logs, task prompts, synthetic fixtures, and this repository are
public; do not put confidential content in task definitions. Raw Claude
transcripts, Harbor trajectories, and complete reports also stay on the
ephemeral runner.
The shared LangSmith project retains granular traces with
`eval_task`, `eval_profile`, `eval_run_id`, and `eval_skill_sha` metadata for
private inspection. A run's temporary task project is deleted after its live
report is saved. On an earlier failure, the project is left for diagnosis;
the summary records its run and target project IDs when available. The hosted
runner's manifest is ephemeral, so inspect and remove that exact project in
LangSmith after diagnosing a cloud failure. For durable access to raw cloud
transcripts and trajectories, configure a private artifact store; GitHub Pages
does not provide that storage boundary for this public repo.
