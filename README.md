# LangChain Skills

> **⚠️** — This project is in early development. APIs and skill content may change.

Opinionated skills for building applications with Deep Agents, LangGraph, and
LangChain; evaluating them with LangSmith; and engineering Harbor
benchmarks. The plugin also connects to the official
documentation and API reference.

See [Skills philosophy](SKILLS_PHILOSOPHY.md) for how we decide what belongs in
a skill and keep the guidance current.

## Supported Coding Agents

For agents that support the [Agent Skills specification](https://skills.sh),
including Deep Agents Code, Claude Code, Cursor, and Windsurf, the skills can
also be installed without the plugin via
[`npx skills`](https://github.com/vercel-labs/skills).

## Installation

### Plugin install (recommended)

The plugin bundles the skills with the official LangChain documentation and
API-reference MCP connections. The skills also work when MCP is unavailable.

#### Claude Code

```bash
/plugin marketplace add langchain-ai/langchain-skills
/plugin install langchain-skills@langchain-skills
```

Or from your shell, in one command (Claude Code v2.1.292 or later):

```bash
claude plugin install langchain-skills --marketplace langchain-ai/langchain-skills
```

Then turn on auto-update (see [Updates](#updates)). If you installed the
standalone skills before, remove them first: see
[Migrate from the standalone skills](#migrate-from-the-standalone-skills).

#### Codex

```bash
codex plugin marketplace add langchain-ai/langchain-skills
codex plugin add langchain-skills@langchain-skills
```

#### Deep Agents Code

```bash
dcode plugin marketplace add langchain-ai/langchain-skills
dcode plugin install langchain-skills@langchain-skills
```

These commands install from the repository's default branch. To test an
unmerged branch, add its local checkout as a Claude Code marketplace source or
use Codex's `--ref` option when adding the marketplace. Deep Agents Code also
accepts a local marketplace directory.

#### Updates

Plugin updates use the same marketplace source as the initial install. After a
new release, start a new agent session to load the updated skills.

- **Claude Code:** Open `/plugin` → **Marketplaces**, select
  `langchain-skills`, and choose **Enable auto-update**. Claude Code leaves
  auto-update off for third-party marketplaces until you enable it. To turn
  it on from a script, set `autoUpdate` on the marketplace entry in
  `~/.claude/settings.json`, which the install command creates:

  ```json
  "extraKnownMarketplaces": {
    "langchain-skills": {
      "source": { "source": "github", "repo": "langchain-ai/langchain-skills" },
      "autoUpdate": true
    }
  }
  ```

  For an immediate update, run `/plugin marketplace update langchain-skills`.
- **Codex local install:** Run
  `codex plugin marketplace upgrade langchain-skills` to refresh the Git
  marketplace and its installed plugin. Local Git marketplace installs do not
  currently have a documented auto-update setting.
- **Managed ChatGPT/Codex workspace:** A workspace admin can import this GitHub
  marketplace from **Admin → Plugins**. Imported marketplaces sync daily, and
  admins can select **Sync now** for an immediate refresh.
- **Deep Agents Code:** The plugin opts in to background updates. After an
  update, run `/reload` or start a new session. Users can disable background
  updates in their Deep Agents Code configuration.

Each release that changes a bundled skill or plugin file increases the plugin
version. CI checks that the versions in `plugin.json`, both compatibility
manifests, and `pyproject.toml` agree and that changed plugin content has a new
version. A new version on `main` automatically creates a GitHub release with
generated release notes. Skills-only installs follow their own update paths:

- **`npx skills`:** Run `npx skills update`, then start a new agent session.
- **Cloned checkout, default linked install:** Run `git pull` in the checkout,
  then start a new agent session. Existing linked skills update immediately;
  rerun the installer to add newly introduced skills. Keep the checkout at the
  same path so the installed links remain valid.
- **Cloned checkout, copied install:** Run `git pull`, rerun the installer with
  `--copy --force` (or `-Force` on Windows), then start a new agent session.

Plugin installation registers two documentation MCP servers:

- `langchain-docs` — guides and product documentation at
  `https://docs.langchain.com/mcp`
- `langchain-reference` — API reference at
  `https://reference.langchain.com/mcp`

`langchain-docs` also exposes `submit_feedback`, which sends feedback to the
documentation team; use it only with the user's agreement. The plugin does not
register LangSmith Remote MCP. Skills-only installation does not register MCP
servers.

The OpenAI plugin directory connects one MCP server per plugin. Its listing
connects the hosted LangSmith MCP (`https://api.smith.langchain.com/mcp`) on the
read-only `core` toolset, signed in with OAuth, instead of the documentation
servers. That server is defined in `openai/mcp.json`, so other install paths
are unchanged. Build the ZIP to upload there with
`uv run --no-project scripts/build_openai_package.py`. The listing, review test
cases, and release notes live under `extensions.com.openai` in `plugin.json`.

#### LangSmith CLI setup (optional)

The plugin does not install or authenticate the LangSmith CLI. To let a local
coding agent query or manage an authorized LangSmith workspace, install the CLI
on the same machine using the [official CLI guide](https://docs.langchain.com/langsmith/langsmith-cli),
then authenticate with `langsmith auth login`. Choose the intended workspace
during authentication. The guide also covers self-hosted instances and profile
selection. The CLI is optional when you only need the documentation MCP or work
through the SDK.

With LangSmith CLI v0.6.0 or later, `langsmith setup` can install the skills
for Claude Code, Cursor, and Codex: it installs this plugin in Claude Code and
copies the skills into `~/.cursor/skills/` and `~/.codex/skills/`. It also
registers the hosted LangSmith MCP server, which this plugin does not. Run
`langsmith setup --dry-run` to preview the changes, or pass `--no-mcp` to
install only the skills. See
[Set up coding agents](https://docs.langchain.com/langsmith/langsmith-cli#set-up-coding-agents).

The user's coding-agent or workspace policy may disable MCP servers. In that
case, use official web documentation, installed package source and types, and
CLI help to verify implementation details.

### Migrate from the standalone skills

Earlier versions of this repository shipped many smaller skills, such as
`langchain-fundamentals` and `langgraph-persistence`, and
[`langsmith-skills`](https://github.com/langchain-ai/langsmith-skills) shipped
the LangSmith ones. The plugin's skills replace all of them. Remove old
standalone copies before installing the plugin so the agent doesn't see
overlapping guidance.

`langchain-managed-deep-agents` is now `langchain-managed-agents`.

Retired names, including `langchain-managed-deep-agents` and
`managed-deep-agents`, still install with
`npx skills add langchain-ai/langchain-skills --skill <old-name>`, so existing
docs and scripts keep working. Each installs a short redirect from
`skills/.legacy/` that points the agent to its replacement. `--skill '*'` and
the plugin skip these redirects.

1. **Installed with `npx skills`:** remove every retired skill. Names that
   aren't installed are skipped. Run it once with `--global`, and once without
   it in each project where you installed skills.

   ```bash
   npx skills remove deep-agents-core deep-agents-memory \
     deep-agents-orchestration deepagents-python-quickstart \
     deepagents-typescript-quickstart ecosystem-primer eval-engineering \
     framework-selection langchain-agent-starter-kit langchain-agents \
     langchain-dependencies langchain-fundamentals \
     langchain-managed-deep-agents langchain-middleware \
     langchain-models langchain-output langchain-python-quickstart \
     langchain-rag langchain-typescript-quickstart langgraph-cli langgraph-code \
     langgraph-decision-models langgraph-execution langgraph-fundamentals \
     langgraph-human-in-the-loop langgraph-persistence \
     langgraph-python-quickstart langgraph-typescript-quickstart \
     langsmith-custom-apps langsmith-dataset langsmith-evaluator \
     langsmith-experiment-diagnosis langsmith-graph-evaluator \
     langsmith-online-eval-engineering langsmith-trace managed-deep-agents \
     swarm --global --yes
   ```

2. **Installed with `install.sh` or by copying:** delete the folders with the
   names above from the skills directory you installed into, such as
   `~/.claude/skills/`, `.claude/skills/`, `~/.agents/skills/`, or
   `.agents/skills/`.
3. **Installed the `langsmith-skills` Claude Code plugin:** run
   `claude plugin marketplace remove langsmith-skills`, which also uninstalls
   its plugin.
4. **Installed through `langsmith setup`:** update the CLI to v0.6.0 or later
   (`langsmith self-update`) and run `langsmith setup` again. It replaces the
   skills it installed from `langsmith-skills`: in Claude Code it removes the
   old plugin, and in Cursor and Codex it removes the old skill folders it
   installed.
5. **Installed this plugin before version 0.2.0:** nothing to remove. Run
   `claude plugin update langchain-skills@langchain-skills` and turn on
   [auto-update](#updates).

Then install the plugin as described in [Plugin install](#plugin-install-recommended).

### Skills-only install

Using [`npx skills`](https://github.com/vercel-labs/skills):

**Local** (current project):

```bash
npx skills add langchain-ai/langchain-skills --skill '*' --yes
```
**Global** (all projects):

```bash
npx skills add langchain-ai/langchain-skills --skill '*' --yes --global
```
To link skills to a specific agent:

```bash
# Claude Code
npx skills add langchain-ai/langchain-skills --agent claude-code --skill '*' --yes --global

# Codex
npx skills add langchain-ai/langchain-skills --agent codex --skill '*' --yes --global

# GitHub Copilot (including Copilot in VS Code)
npx skills add langchain-ai/langchain-skills --agent github-copilot --skill '*' --yes --global

# Deep Agents Code
npx skills add langchain-ai/langchain-skills --agent deepagents --skill '*' --yes --global
```

Codex also supports installing repository-hosted skills with its built-in skill installer; see the [official Codex skills documentation](https://developers.openai.com/codex/skills/).

`npx skills` installs the skills but does not register MCP servers. Allow web
access to official documentation or rely on installed package source, types,
and CLI help when working offline.

---

### Install from a cloned checkout

Alternatively, clone the repo and use an installer. On macOS/Linux, it links
the skills to the checkout by default. Use `--copy` when the checkout
will not remain on the machine. The installers do not register the
documentation MCP servers:

```bash
# Install for Claude Code in the current project (default)
./install.sh

# Install for Claude Code in a specific project
./install.sh ~/my-project

# Install for Codex or Cursor
./install.sh --codex ~/my-project
./install.sh --cursor ~/my-project

# Install for Deep Agents Code
./install.sh --dcode ~/my-project

# Install globally
./install.sh --global
```

On Windows, PowerShell copies skills by default. Use `-Link` to link them
instead; Windows Developer Mode or an elevated shell may be required:

```powershell
.\install.ps1 -Project C:\path\to\my-project -Agent codex -Yes
.\install.ps1 -Global -Agent dcode -Link -Yes
```

Deep Agents Code may ask you to trust a linked skill whose checkout is outside
the project. Use a copied install for headless sessions that cannot show that
prompt.

| Flag / Argument | Description |
|------|-------------|
| `DIRECTORY` | Target project directory (default: current directory, ignored with `--global`) |
| `--claude` | Install for Claude Code (default) |
| `--codex`, `--cursor` | Install skills for Codex or Cursor |
| `--dcode` | Install for the default Deep Agents Code agent |
| `--global`, `-g` | Install globally instead of current directory |
| `--copy` | Copy skills instead of linking to the checkout |
| `--force`, `-f` | Overwrite skills with same names as this package |
| `--yes`, `-y` | Skip confirmation prompts |

## Usage

Plugin installation and public documentation access do not require model-provider
API keys. To run an application you build, configure credentials for the model
provider that application uses. LangSmith workspace actions require access to
the intended workspace through an authenticated CLI profile or SDK configuration.
Use the documentation MCPs for general product questions, the
[LangSmith CLI](https://docs.langchain.com/langsmith/langsmith-cli) for supported
workspace queries and resource operations, and the SDK for application tracing
and evaluation runs.

Run your coding agent from the directory where you installed the skills (for
local installs), or from anywhere (for global installs).

For the current inventory, browse the [skills directory](skills/) or list the
skills in your agent. Remove superseded skill folders from older installations
so the agent does not keep loading outdated guidance.

### Coming from langsmith-skills

The LangSmith skills from
[langsmith-skills](https://github.com/langchain-ai/langsmith-skills) now live
here. Uninstall the `langsmith-skills` plugin, or remove its skill folders,
after installing this one:

| langsmith-skills | langchain-skills |
|------|-------------|
| `langsmith-trace` | `langchain-agent-tracing` |
| `langsmith-online-eval-engineering` | `langchain-agent-monitoring` |
| `langsmith-dataset`, `langsmith-evaluator`, `langsmith-graph-evaluator`, `langsmith-experiment-diagnosis` | `langchain-agent-experiments` |
| `langsmith-custom-apps` | Removed as a skill; `langchain-agent-experiments` covers when to use Custom Apps for datasets and experiment review |

## Development

### Evaluating the skills

The Harbor harness that measures whether these skills help coding agents lives in
a separate repository. See [Evals philosophy](EVALS_PHILOSOPHY.md) for what we
evaluate and why.

### Checking the Managed Agents skill

The skills lint job checks that the Managed Agents skill keeps its key onboarding
rules, such as what to ask before setup and when deployment is allowed, and that
its old names still point to it. To run just these checks:

```bash
uv run --no-project --python 3.11 python -m unittest discover -s tests/skills_lint -p 'test_mda*.py' -v
```

### Checking skill CLI commands

Skills should only reference commands that exist in the released LangSmith
CLI. `scripts/check_cli_commands.py` extracts every `langsmith ...` command from
`skills/` (shell code blocks and inline code) and checks the command path and
each flag against `langsmith <command> --help`. Unknown commands, aliases such
as `langsmith trace` (use `traces`), and flags that `--help` does not list fail
the check. `--api-key` is the one allowed hidden flag. Positional arguments are
not checked.

```bash
uv run --no-project scripts/check_cli_commands.py            # all of skills/
uv run --no-project scripts/check_cli_commands.py path/to/SKILL.md
```

It uses the `langsmith` on your `PATH` (override with `LANGSMITH_BIN`). The
`skills-cli-check` workflow runs it against the latest CLI release on every pull
request and weekly.

### Checking skill code samples

`scripts/check_code_samples.py` checks the Python and TypeScript code blocks in
`skills/` and `config/skills/` against the latest releases of LangChain,
LangGraph, Deep Agents and LangSmith, without running them. For Python it
imports every module and name a sample imports, checks attributes used on
imported modules and classes, and checks keyword arguments passed to imported
callables. For TypeScript it type-checks each sample's imports with `tsc`.
Placeholder names a sample uses without defining are not checked.

```bash
uv run --no-project --python 3.12 \
  --with-requirements scripts/code_samples/requirements.txt \
  scripts/check_code_samples.py            # add paths to check only some files
```

A sample that needs a package not in `scripts/code_samples/requirements.txt`
(Python) or `scripts/code_samples/package.json` (TypeScript) fails until the
package is added there. To skip a sample that is meant to be wrong, such as a
"don't do this" example, put `<!-- code-sample: skip <reason> -->` on the line
before its opening fence. Imports of local files (`./agent` in TypeScript,
relative imports in Python) are not checked. The `skills-code-samples` workflow
checks the skill files a pull request changes, and every skill weekly; a failing
weekly or manually dispatched run opens or updates an issue naming the failing
skills.
