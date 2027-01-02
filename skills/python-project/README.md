# python-project

This skill gives each Python project the same setup. It creates new projects, and it migrates existing projects. You do not write the instructions again for each project. The skill operates with each agent that `gh skill` supports. This file gives the steps for GitHub Copilot CLI and Claude Code, and [a short procedure for other agents](#use-the-skill-with-other-agents).

## What the skill does

| Task | Result |
|---|---|
| Create a project from scratch | The agent creates a uv project with tests, type hint rules, and a Git hook. |
| Migrate an existing project | The agent gives you a plan. It changes files only after you accept the plan. |
| Add Docker | The agent adds a multi-stage `Dockerfile` that uses a `slim` Python image. |

A new project contains these items:

- **uv** installs Python, manages the packages, and runs the code. The project does not use the Python of your system.
- **pytest** and **pytest-cov** are in the `dev` group.
- **ruff** and **ty** are global tools. They are not in the project. [You decide when to upgrade them](#upgrade-uv-ruff-and-ty).
- **A Git pre-commit hook** runs ruff, ty, and pytest before each commit. A project inside a different Git repository does not get this hook.
- **`AGENTS.md`** contains the rules for daily work. Most agents read this file in each session. `CLAUDE.md` imports it for Claude Code.

## Results with and without the skill

We gave the same four requests to the same agent, with the skill and without it. Automatic checks then examined the result.

- **Coding agent:** GitHub Copilot CLI 1.0.129
- **Model:** Claude Opus 5.6

| Request | Without the skill | With the skill |
|---|---|---|
| Create a Python CLI | **1 of 8 checks.** One script that gives correct totals. It has no tests, type hints, lockfile, or Git hook. | **8 of 8 checks.** A uv project that gives correct totals. It has tests, type hints, a lockfile, and a Git hook that blocks type errors. |
| Apply my standard Python setup | **0 of 2 checks.** The agent did not know the setup. It guessed, and changed files without approval. | **2 of 2 checks.** The agent gave a plan, and changed no files before approval. |
| Add a Dockerfile | **4 of 5 checks.** A multi-stage image that does not run as root. It does not use the official Python image. | **5 of 5 checks.** A multi-stage image that does not run as root. It uses the official `slim` Python image. |
| Add a Python service to a JavaScript repository | **3 of 3 checks.** An independent uv project. | **3 of 3 checks.** An independent uv project. |
| **Total** | **8 of 18 checks** | **18 of 18 checks** |

We tested four more tasks only with the skill. They also passed all their checks.

- **Coding agent:** GitHub Copilot CLI 1.0.129
- **Model:** Claude Opus 5.6

| Task | With the skill |
|---|---|
| Apply the setup after approval | 7 of 7 checks |
| Migrate from Poetry, and keep the locked versions | 10 of 10 checks |
| Migrate, but do not change Python files | 7 of 7 checks |
| Add a function to a project that has the setup | 5 of 5 checks. The skill did not load, because it is not necessary for daily work. |

Read these results with care:

- **Most checks examine this setup,** for example uv and the Git hook. A low score without the skill does not mean that the code is incorrect.
- **The skill uses more AI credits.** The four requests used approximately 25% more credits with the skill.
- **The test is small.** The table compares one run of each request, and results can change between runs. We did the tests in January 2027. Other agents and models can give different results.

## Requirements

- Linux or macOS
- Git
- GitHub CLI 2.90.0 or later
- GitHub Copilot CLI, Claude Code, or a different agent that `gh skill` supports

The agent installs uv, ruff, and ty if they are missing. uv installs Python.

If uv is already installed, it must be version 0.13.0 or later. Older versions cannot install the stable Python 3.15, which the setup script uses. The agent asks you before it upgrades uv.

## Limitations

- **The skill does not create or migrate projects in a uv workspace, or add a Dockerfile to them.** The members of a workspace share one lockfile and one environment. The skill stops, and changes nothing. This also applies to directories that the workspace excludes.
- **The skill can create an independent project inside a different repository,** for example a Python service in a JavaScript repository. The agent asks you first. The checks of this project do not run automatically before a commit. The agent can add a GitHub Actions workflow that runs them, if you accept it.

## Use the skill with GitHub Copilot CLI

1. Install the skill for all your projects:

   ```bash
   gh skill install lqflqf/agent-skills python-project --scope user --agent github-copilot
   ```

2. Go to an empty directory, and start Copilot CLI:

   ```bash
   mkdir bank-report && cd bank-report
   copilot
   ```

   If Copilot CLI is already open, enter `/skills reload`.

3. Tell the agent what you want:

   ```text
   Create a Python CLI that reads a CSV file of bank transactions and prints the total for each category.
   ```

Copilot CLI loads the skill automatically. To load the skill yourself, start the prompt with its name:

```text
/python-project Create a Python CLI that reads a CSV file of bank transactions.
```

To make sure that the skill is installed, enter `/skills list`.

### Add the ty language server (optional)

The skill installs ty, but it does not set up a language server. With the ty language server, Copilot CLI can find definitions and references, and rename symbols. Do these steps one time for all your projects:

1. Add the `python` server to `~/.copilot/lsp-config.json`. If the file already exists, add only the `python` entry to `lspServers`:

   ```json
   {
     "lspServers": {
       "python": {
         "command": "uvx",
         "args": ["--quiet", "ty", "server"],
         "fileExtensions": {
           ".py": "python",
           ".pyi": "python"
         }
       }
     }
   }
   ```

2. If Copilot CLI is already open, enter `/lsp reload`.
3. To make sure that the server starts, enter `/lsp test python`.

`uvx` uses the ty that `uv tool install` installed. The server reads the ty rules in `pyproject.toml` and the packages in `.venv`, thus it reports the same errors as `ty check`.

## Use the skill with Claude Code

1. Install the skill for all your projects:

   ```bash
   gh skill install lqflqf/agent-skills python-project --scope user --agent claude-code
   ```

   This step is necessary even if you installed the skill for Copilot CLI. Claude Code uses its own directory.

2. Go to an empty directory, and start a new Claude Code session:

   ```bash
   mkdir bank-report && cd bank-report
   claude
   ```

3. Tell the agent what you want:

   ```text
   Create a Python CLI that reads a CSV file of bank transactions and prints the total for each category.
   ```

Claude Code loads the skill automatically. To load the skill yourself, start the prompt with `/python-project`.

## Use the skill with other agents

1. Find the name of your agent in the output of `gh skill install --help`, for example `codex`, `cursor`, or `gemini-cli`.
2. Install the skill:

   ```bash
   gh skill install lqflqf/agent-skills python-project --scope user --agent <agent>
   ```

3. Start the agent in an empty directory, and tell it what you want. If it does not load the skill, tell it to use the `python-project` skill.

**Make sure that your agent reads `AGENTS.md`.** If it does not, it does not know the rules in daily work. For example, Gemini CLI needs this setting in `.gemini/settings.json`:

```json
{"context": {"fileName": ["AGENTS.md", "GEMINI.md"]}}
```

The automatic tests of this skill use Copilot CLI only. They do not use Claude Code or other agents.

## Examples of prompts

| Task | Prompt |
|---|---|
| New service | `Start a FastAPI service that tracks invoices.` |
| New library | `Create a Python library that parses ISO 8601 durations.` |
| Migration | `Migrate this project from Poetry to my standard Python setup.` |
| Migration | `Apply my standard Python setup to this project.` |
| Free-threaded Python | `Create a Python project that uses free-threaded Python 3.14.` |
| Docker | `Add a Dockerfile to this project.` |

For daily work, such as a new function or a new package, the skill is not necessary. The agent obeys the rules in `AGENTS.md`.

## Migrate an existing project

The agent can migrate projects that use pip, `requirements.txt`, Poetry, Pipenv, or `setup.py`. For other tools, such as PDM or conda, the agent writes a plan for your project.

1. Go to the project directory, and start the agent.
2. Enter one of the migration prompts in "Examples of prompts".
3. Read the plan. It gives the changes, the conflicts, the old tools, and the files that the agent will delete.
4. Accept the plan, or tell the agent what to change.

The agent keeps the directory layout, the build backend, the Python versions, and the package versions, unless you accept a change. It converts a copy of the project. It deletes the old files only after the packages install and the tests give the same results as before.

The agent also makes a backup in a temporary directory, and tells you the path. To keep the backup, copy it to a different directory, because your computer can delete temporary files.

**A migration can be partial.** If old code does not pass all the checks, the agent does not start the Git hook, because the hook would block each commit. The agent tells you what work remains. To continue later, enter the same prompt again.

The skill does not migrate a project to a different framework, database, or Python version.

## After you clone a project

Git does not copy the hook setting to a clone. Do these steps one time in each clone, but only if `AGENTS.md` contains the rule about `core.hooksPath`. If it does not, the project does not use this hook, for example because its migration is partial.

1. Install uv and the global tools if they are missing:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   uv tool install ruff
   uv tool install ty
   ```

2. Make sure that no other hook directory is set:

   ```bash
   git config core.hooksPath
   ```

   If the command prints no value, continue. If it prints `.githooks`, the hook is already active. If it prints a different value, stop, because the next step would turn off the hooks in that directory.

3. Start the hook:

   ```bash
   git config core.hooksPath .githooks
   ```

## Upgrade uv, ruff, and ty

All your projects share one version of each tool. The Git hook does not upgrade them.

### uv

Each version of uv contains a fixed list of Python versions. To install a newer Python, upgrade uv:

```bash
uv self update
```

This command operates only if you installed uv with the official installer. It can also change your shell profile. To prevent this, set `UV_NO_MODIFY_PATH=1`. If a package manager installed uv, use that package manager, for example `brew upgrade uv` or `pipx upgrade uv`.

### ruff and ty

When you create or migrate a project, the agent tells you if ruff or ty is out of date, and asks you before it upgrades them.

To upgrade them yourself:

```bash
uv tool list --outdated
uv tool upgrade ruff ty
```

A new version can find new errors in old code, or change the format. The hook then blocks commits in your other projects until you correct them.

If you installed a tool with a version limit, for example `uv tool install ruff==0.17.0`, `uv tool upgrade` obeys the limit. To remove the limit, run `uv tool install ruff@latest`.

## Update or remove the skill

To update the skill for all your agents:

```bash
gh skill update python-project
```

An update does not change the projects that you created before.

**You can remove the skill after the setup or a full migration.** The projects do not use it. Do not remove uv, ruff, or ty, because the Git hook uses them. If a migration is partial, keep the skill until the migration is complete.

Install the skill again to create or migrate a different project, or to add a Dockerfile.

To remove the skill from Copilot CLI:

```bash
copilot skill remove python-project
```

To remove the skill from Claude Code, remove its directory:

```bash
rm -r ~/.claude/skills/python-project
```

For a different agent, remove the `python-project` directory from the skills directory of that agent.

## Troubleshooting

| Problem | Solution |
|---|---|
| The agent does not load the skill. | Start the prompt with `/python-project`, or tell the agent to use the `python-project` skill. |
| A commit is blocked. | Read the lines that start with `pre-commit:`. Correct the problem, and commit again. |
| The hook reports staged and unstaged changes. | Stage all the changes in the file, or stash the unstaged changes. |
| The hook reports that `uv.lock` is out of date. | Run `uv lock`. Then stage `uv.lock`. |
| CI finds ruff or ty errors that the hook does not find. | CI can use newer versions. Do the steps in "Upgrade uv, ruff, and ty". |
| uv prints `No interpreter found`. | uv is too old for this Python version. Do the steps in "Upgrade uv, ruff, and ty". |
| The hook does not run. | Do the steps in "After you clone a project". |
| The hook is not active after a migration. | The migration is partial, other hooks exist, or the project is inside a different repository. Ask the agent for the cause. |
| The setup does not start the hook, because other hooks exist. | Ask the agent to recommend a solution. The skill does not replace your hooks. |

## License

MIT
