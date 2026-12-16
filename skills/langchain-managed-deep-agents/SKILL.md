---
name: langchain-managed-deep-agents
description: "Use when building, configuring, testing, migrating to, or deploying a LangSmith Managed Agent (called Managed Deep Agents in earlier docs) with the mda CLI (standalone `mda` or `langsmith mda`; Python or TypeScript), or working from a LangSmith Studio export."
---

# Managed Agents

LangSmith Managed Agents is LangSmith's hosted runtime for Deep Agents. Earlier
docs and changelog entries call it Managed Deep Agents (MDA); the `mda` CLI and
the `managed-deepagents` package keep that name. A managed agent can be built
without code in LangSmith Studio or defined in code. This skill covers the code
path: you author an agent as a project directory in Python or TypeScript and
use the `mda` CLI (standalone `mda`, or `langsmith mda` in the LangSmith CLI
0.8.0 and later) to develop it locally and deploy it to LangSmith Agent
Server, without building or operating the server stack yourself.

Under the hood, Managed Agents runs the open-source Deep Agents harness (see
`langchain-build-agent`) rather than a separate framework. Instead of compiling
an agent in your own process and wiring up its infrastructure, your project
defines the agent (model and configuration, instructions, skills, tools, MCP
connectors, middleware, and subagents) alongside opt-in managed capabilities
such as sandboxes, browser use, durable memory, caller identity, channels,
schedules, and Harbor evals, plus connections whose credentials live in your
LangSmith workspace and Tool Gateway tools your workspace already manages. The
managed runtime compiles the agent, stores instructions, skills, and optional
durable memory in Context Hub, and hosts the result on LangSmith Agent Server.

## When to use Managed Agents

Use this skill when the user wants to build, configure, test, migrate to, or
deploy a Deep Agent with Managed Agents and the `mda` CLI, or work inside an
existing Managed Agents project.

A user who wants a working agent without writing code can build it in
LangSmith Studio instead (the docs' "Get started with Studio" guide). An agent
built in Studio or Fleet can later be exported to a code project with
`mda init --from` (or `langsmith mda init --from`); export when the user needs custom tools or middleware, Git
history, or local testing, and follow the docs' "Export a Studio agent" guide
for the current flags and minimum CLI version.

Use the open-source Deep Agents SDK directly or a custom LangSmith Agent Server
deployment instead (see `langchain-build-agent`) when the user needs to own the
server, custom routes, surrounding application code, or custom persistence or
default backend infrastructure. To convert an existing Deep Agents project,
follow the official Managed Agents migration guide in the docs.

Hand off to sibling skills when the task crosses into their scope:

- **`langchain-build-agent`:** choosing between Deep Agents, LangGraph, and
  LangChain, or building a self-managed agent.
- **`langchain-eval-engineering`:** designing and building Harbor eval tasks
  for the agent.
- **`langchain-agent-tracing`, `langchain-agent-monitoring`, and
  `langchain-agent-experiments`:** tracing, production monitoring, and offline
  LangSmith experiments.

## Read the docs before building

This skill stays intentionally thin. Managed Agents evolves quickly: its
hosting options, supported capabilities, project-file conventions, SDK APIs,
and CLI flags all change across releases. **Do not rely on memory for what
Managed Agents supports, what limits apply, which files enable a capability, or
exact syntax.** Consult the official documentation and the installed CLI/package
before recommending an approach or writing project files (see
[Use current tools](#use-current-tools)).

### Starting a new agent

Before scaffolding, ask only for choices the user hasn't already made: what
should the agent do, Python or TypeScript, and which model should it use? For
an undecided model, look up the current Anthropic, OpenAI, and Google examples
in the language-specific MDA quickstart and offer them as choices. Ask about
other capabilities only when the goal calls for them.

Check the official docs for requested capabilities and constraints before
promising them. Summarize the agreed language, model, and capabilities, then
follow the quickstart and only the guides those choices require. Omit files
and features the user didn't ask for.

### Working from a Studio export

If the user supplies the exact export command from Studio, use it to bring the
existing agent into a local project. Verify that it only exports the intended
agent to the intended directory before running it; don't scaffold a
replacement. If the command is missing, ask for the one Studio shows rather
than inventing it. Review the exported code and configuration before running
or editing the project. Exporting or editing locally does not authorize
changing the hosted agent or deploying.

### Modifying an existing project

Inspect the existing directory, language, manifest, and installed `mda` and
`managed-deepagents` versions first. Match the project's existing layout and
installed SDK version, and load only the docs pages for the capabilities being
added or changed.

### Verify and hand off

- **Test locally first.** Follow the local-development guide to run the agent
  on realistic input for the user's goal. Check the response and any expected
  tool calls. Report what worked and what was blocked; don't claim readiness
  from startup alone.
- **Deploy only when explicitly requested.** Verify the hosted deployment is
  ready and test it with a representative input. In the handoff, share the
  CLI's **Chat in Studio** URL if it printed one; otherwise share the actual
  deployment dashboard URL from the CLI or LangSmith. Never construct or guess
  either URL. For a local-only run, say it's local and don't give a deployed
  link.
- **Offer optional next steps.** Point to the language-specific Managed Deep
  Agents Slack guide without connecting Slack. If useful, link to the official
  [Agent Server API quickstart](https://docs.langchain.com/langsmith/deployment-quickstart#5-test-the-api)
  for calling the deployment from code.
- **Keep secrets out of code and commits.** Never fabricate, copy from other
  projects, print, or commit live API keys or tokens. Write only placeholder
  variable names or ask the user to supply secret values themselves, and keep
  `.env` files out of version control.
- **Confirm destructive or non-interactive actions.** Before deleting a
  deployment or passing flags that skip confirmation prompts, confirm with the
  user.

## Use current tools

Load only the docs needed for the current step, in the user's language (Python
or TypeScript):

- **Documentation MCP (preferred):** Use `langchain-docs` →
  `search_docs_by_lang_chain` and `query_docs_filesystem_docs_by_lang_chain` to
  find and read current Managed Agents guides. Useful starting searches:
  "Managed Agents overview", "Managed Agents quickstart", "Managed Agents
  project structure", "Develop locally with LangSmith Studio", "Deploy a
  Managed Agent", "Managed Agents CLI reference", "Move from Deep Agents to
  Managed Agents", "Export a Studio agent", plus the specific capability
  needed (such as tools, MCP connectors, Tool Gateway tools, web search,
  connections, middleware, sandboxes, browser use, memory, identity, channels,
  schedules, subagents, runtime, Context Hub, custom frontend, MCP endpoint, or
  evals). Before creating a connection for an MCP server, check whether the
  workspace already serves those tools through Tool Gateway; the docs describe
  declaring such a server without a connection. Changelog entries may still
  say "Managed Deep Agents"; they describe the same product.
- **Official web docs (when MCP is unavailable):** Follow
  https://docs.langchain.com/llms.txt to the language-specific Build index,
  which lists every current Managed Agents page and its Markdown URL:
  - Python: https://docs.langchain.com/_llms/agent-runtime/build/python.txt
  - TypeScript: https://docs.langchain.com/_llms/agent-runtime/build/type-script.txt

  Language-specific Markdown pages follow
  `https://docs.langchain.com/langsmith/<lang>/managed-agents-<page>.md`
  (where `<lang>` is `python` or `javascript`; start with `overview`,
  `quickstart`, `project-structure`, `local-development`, `deploy`, `cli`, or
  `migrate`).
- **Underlying library APIs:** When writing custom tools, middleware,
  subagents, or client code against Deep Agents, LangChain, LangGraph, or
  LangSmith SDKs, use `reference-langchain` → `search_api`, then `get_symbol`
  (or https://reference.langchain.com/llms.txt).
- **Installed CLI and package:** Reconcile documentation against the project's
  installed version using `mda --help` and `mda <command> --help` (or
  `langsmith mda --help` and `langsmith mda <command> --help` with the
  LangSmith CLI), and the installed `managed-deepagents` package source or
  types. When the docs and the installed package disagree, trust the CLI help
  and the installed package
  types for what the local version supports, then the current docs.
- **Offline fallback:** If you cannot reach the documentation MCP or web docs,
  say so explicitly, work from the installed CLI help and package source/types,
  and tell the user which official docs pages to verify.
