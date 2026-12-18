---
name: langchain-managed-agents
description: "Use when building, configuring, testing, migrating to, or deploying a LangSmith Managed Agent (called Managed Deep Agents in earlier docs) with the mda CLI (Python or TypeScript), or working from a LangSmith Studio export."
---

# Managed Agents

LangSmith Managed Agents is LangSmith's hosted runtime for Deep Agents. Earlier
docs and changelog entries call it Managed Deep Agents (MDA); the `mda` CLI and
the `managed-deepagents` package keep that name. A managed agent can be built
without code in LangSmith Studio or defined in code. This skill covers the code
path: you author an agent as a project directory in Python or TypeScript and
use the `mda` CLI to develop it locally and deploy it to LangSmith Agent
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
`mda init --from`; export when the user needs custom tools or middleware, Git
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

Before running setup commands or writing files, ask these questions together.
Skip any the user has already answered:

1. Do you want to follow the quickstart example, or build your own Managed Agent?
2. Do you want to use the default model on your plan or bring your own provider API key?

For their own agent, also ask what it should do and whether to use Python or
TypeScript, unless the request or repository already makes that clear. Ask
about other capabilities only when the goal calls for them.

Wait for these choices. A quickstart link alone doesn't select the example.
Follow the current Managed Agents guides for the user's choices and check
model and plan requirements there. Omit files and features the user didn't ask
for. Never ask for an API key in chat.

In an unrelated repository, create the new project in its own subdirectory
and leave existing files alone.

### Working from a Studio export

If the user supplies the exact export command from Studio, use it to bring the
existing agent into a local project. Verify that it only exports the intended
agent to the intended directory before running it; don't scaffold a
replacement. If the command is missing, ask for the one Studio shows rather
than inventing it. Review the exported code and configuration before running
or editing the project. Exporting or editing locally does not authorize
changing the hosted agent or deploying.

### Modifying an existing project

Resume an existing or partial project rather than scaffolding it again. Read
`AGENTS.md` if present. Inspect the language, manifest, and installed `mda` and
`managed-deepagents` versions first. Match the project's existing layout and
installed SDK version, and load only the docs pages for the capabilities being
added or changed.

### Sign in from a remote sandbox

Skip sign-in for offline builds. When a step needs LangSmith, reuse existing
access first. If sign-in is needed, explain that approval saves credentials in
the sandbox. Only proceed in a sandbox the user trusts.

1. Run `langsmith auth login --no-browser` **in the sandbox** using a terminal
   that can keep running while you message the user. Immediately share the
   CLI's activation URL and user code privately with the user. Ask them to
   verify the code and approve in their own browser. Keep the CLI polling.
2. Wait for the CLI to succeed, not just browser approval. In a new process
   with the same home directory, profile, and API endpoint, run
   `langsmith workspaces list` to verify access to the intended workspace.
   Resume the requested step. Sign-in is not permission to deploy.
3. If login expires, start a fresh login rather than reusing the link. If
   the shell can't keep polling, offer a terminal in the same sandbox or
   explain the limitation. Never ask the user to transfer credentials.

Studio also needs a route from the user's browser to the dev server. Sandbox
localhost isn't the user's localhost. Use private port forwarding if available;
otherwise test inside the sandbox and explain what remains unverified.

### Verify and hand off

- **Test custom projects locally.** Follow the local-development guide. Check
  the response and expected tool calls on realistic input, not just startup.
- **Deploy only when explicitly requested.** Follow the deployment guide and
  test the hosted agent with a representative input. Share the CLI's
  **Chat in Studio** URL if available, otherwise the deployment dashboard URL
  from the CLI or LangSmith. Never guess a URL or present a local run as a
  deployment. If deployment fails, explain what blocked it and how to retry.
- **Offer relevant guides.** Point to the language-specific Managed Agents
  Slack guide or the [Agent Server API quickstart](https://docs.langchain.com/langsmith/deployment-quickstart#5-test-the-api)
  as needed.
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
  LangSmith SDKs, use `langchain-reference` → `search_api`, then `get_symbol`
  (or https://reference.langchain.com/llms.txt).
- **Installed CLI and package:** Reconcile documentation against the project's
  installed version using `mda --help`, `mda <command> --help`, and the
  installed `managed-deepagents` package source or types. When the docs and the
  installed package disagree, trust `mda --help` and the installed package
  types for what the local version supports, then the current docs.
- **Offline fallback:** If you cannot reach the documentation MCP or web docs,
  say so explicitly, work from the installed CLI help and package source/types,
  and tell the user which official docs pages to verify.
