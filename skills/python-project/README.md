# python-project

This skill gives each Python project the same setup. It creates new projects, and it migrates existing projects. You do not write the instructions again for each project. The skill operates with GitHub Copilot CLI and Claude Code.

## What the skill does

| Task | Result |
|---|---|
| Create a project from scratch | The agent creates a uv project with tests, type hint rules, and a Git hook. |
| Migrate an existing project | The agent gives you a plan. It changes files only after you accept the plan. |
| Add Docker | The agent adds a multi-stage `Dockerfile` that uses a `slim` Python image. |

A new project contains these items:

- **uv** manages the packages and runs the code.
- **pytest** and **pytest-cov** are in the `dev` group.
- **ruff** and **ty** are global tools. They are not in the project.
- **A Git pre-commit hook** runs ruff, ty, and pytest before each commit.
- **`CLAUDE.md`** contains the rules for daily work. The two agents read this file in each session.

## Requirements

- Linux or macOS
- Git
- GitHub CLI 2.90.0 or later
- GitHub Copilot CLI or Claude Code

The agent installs uv, ruff, and ty if they are missing.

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

## Use the skill with Claude Code

1. Install the skill for all your projects:

   ```bash
   gh skill install lqflqf/agent-skills python-project --scope user --agent claude-code
   ```

   This step is necessary even if you installed the skill for Copilot CLI. Each agent uses its own directory.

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

The automatic tests of this skill use Copilot CLI only. They do not use Claude Code.

## Examples of prompts

| Task | Prompt |
|---|---|
| New service | `Start a FastAPI service that tracks invoices.` |
| New library | `Create a Python library that parses ISO 8601 durations.` |
| Migration | `Migrate this project from Poetry to my standard Python setup.` |
| Migration | `Apply my standard Python setup to this project.` |
| Docker | `Add a Dockerfile to this project.` |

For daily work, such as a new function or a new package, the skill is not necessary. The agent obeys the rules in `CLAUDE.md`.

## Migrate an existing project

The agent can migrate projects that use pip, `requirements.txt`, Poetry, Pipenv, or `setup.py`. For other tools, such as PDM or conda, the agent writes a plan for your project.

1. Go to the project directory, and start the agent.
2. Enter a prompt that contains the word "migrate". See "Examples of prompts".
3. Read the plan. It gives the changes, the conflicts, the old tools, and the files that the agent will delete.
4. Accept the plan, or tell the agent what to change.

The agent keeps the directory layout, the build backend, the Python versions, and the package versions, unless you accept a change. It converts a copy of the project, and it deletes the old files only after all the results are correct.

**A migration can be partial.** If old code does not pass all the checks, the agent does not start the Git hook, because the hook would block each commit. The agent tells you what work remains. To continue later, enter the same prompt again.

The skill does not migrate a project to a different framework, database, or Python version.

## After you clone a project

If the migration of the project is partial, do not do these steps.

Git does not copy the hook setting to a clone. Do these steps one time in each clone:

1. Install the global tools if they are missing:

   ```bash
   uv tool install ruff
   uv tool install ty
   ```

2. Make sure that no other hook directory is set. This command must print no value:

   ```bash
   git config core.hooksPath
   ```

3. Start the hook:

   ```bash
   git config core.hooksPath .githooks
   ```

## Update or remove the skill

To update the skill for the two agents:

```bash
gh skill update python-project
```

An update does not change the projects that you created before.

To remove the skill from Copilot CLI:

```bash
copilot skill remove python-project
```

To remove the skill from Claude Code, remove its directory:

```bash
rm -r ~/.claude/skills/python-project
```

## Troubleshooting

| Problem | Solution |
|---|---|
| The agent does not load the skill. | Start the prompt with `/python-project`. |
| A commit is blocked. | Read the lines that start with `pre-commit:`. Correct the problem, and commit again. |
| The hook reports staged and unstaged changes. | Stage all the changes in the file, or stash the unstaged changes. |
| The hook reports that `uv.lock` is out of date. | Run `uv lock`. Then stage `uv.lock`. |
| The hook does not run. | Do the steps in "After you clone a project". |
| The hook is not active after a migration. | The migration is partial, or other hooks exist. Ask the agent which checks fail. |
| The setup does not start the hook, because other hooks exist. | Ask the agent to recommend a solution. The skill does not replace your hooks. |

## License

MIT
