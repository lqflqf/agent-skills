---
name: python-project
description: 'Creates Python projects, or migrates existing ones, to a standard setup with uv, ruff, ty, pytest, and a Git pre-commit hook. Use when asked to create, scaffold, migrate, or convert a Python project, apply the standard Python setup, or add a Dockerfile to a Python project. Not for daily work, such as adding dependencies, features, or tests, or for framework, database, or Python version migrations.'
license: MIT
---

# Python project

This skill gives a new or an existing Python project a standard setup, so that the user does not repeat instructions.

## When to Use This Skill

| Request | Procedure |
|---|---|
| A new Python project | "Create a Project" below |
| Migrate, convert, or move an existing project to this setup, or apply the setup to it | "Migrate a Project" below |
| A Dockerfile, or a container for a Python project | [Docker](./references/docker.md) |

If the user asks for a new project, but the directory already contains Python files, ask which procedure the user wants.

Do not use this skill for daily work in a project that has the setup. The `AGENTS.md` file of the project gives those rules. Do not use it to change the framework, the database, or the Python version of a project.

## Prerequisites

- Git, and Linux or macOS.
- uv 0.13.0 or later. If `uv --version` fails, tell the user that you will install uv. Then run the official installer:

  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```

  The current shell can have an old `PATH`. If `uv` is not found after the installation, use `~/.local/bin/uv`.

  If uv is older than 0.13.0, ask the user before you upgrade it, because all projects use it. Run `uv self update`. If uv refuses because a package manager installed it, use that package manager, for example `brew upgrade uv` or `pipx upgrade uv`. If the user does not accept the upgrade, continue only if `uv python find '>=3.15'` finds a Python.

Python is not necessary, because uv installs it. The `new` command installs ruff and ty with `uv tool install` if they are missing. If they are out of date, it prints an `ACTION`, and does not upgrade them.

## Create a Project

1. Run the script. Replace `<skill-dir>` with the directory of this file.

   ```bash
   uv run --script <skill-dir>/scripts/setup.py new <project-dir>
   ```

   - For a library, add `--lib`.
   - If the user gives a Python version, add `--python <version>`. Without it, uv uses the newest version that it installed before, or else downloads the latest stable version that this version of uv knows. Use a free-threaded version, for example `3.14t`, only if the user asks for it.
   - For the current directory, use `.` as `<project-dir>`.

2. Examine the exit code.

   | Code | Meaning | Action |
   |---|---|---|
   | 0 | The project is complete. | Continue with step 3. |
   | 1 | A command failed. | Correct the cause. Then run the same command again. |
   | 2 | The arguments are incorrect, or uv did not start the script. | If the message is `No interpreter found`, uv is too old. Read "Prerequisites". If not, correct the command. |
   | 3 | The directory contains Python files, is inside a different project, or is in a uv workspace. | For Python files, use "Migrate a Project". For the other causes, read [nested projects](./references/nested-and-hooks.md). |
   | 4 | The project is complete, but the Git hook is not active. | Read [Git hook conflicts](./references/nested-and-hooks.md). |

3. Do each `ACTION` that the script prints. Obey the rules that it prints. They apply to all the code that you write in this project.
4. Write the code and the tests that the user asked for. Replace the example code and the example test.
5. Write a description in `pyproject.toml` and in `README.md`.
6. Run `.githooks/pre-commit`. If the script did not add it, run the checks from `AGENTS.md`. Correct all failures.
7. Tell the user the result. Do not commit unless the user asks.

## Migrate a Project

Read [the migration procedure](./references/migrate.md) before you start. It has these stages:

1. Inspect the project. Do not change files, and do not run its code.
2. Give the user a plan, and then **stop**. Do not change files until the user accepts the plan. This rule also applies when the user asks you to migrate the project or to apply the setup.
3. Convert the packaging in a copy of the project. Keep the dependencies, the versions, and the build backend.
4. Apply the setup, and verify it in a new environment. Then delete the old files.
5. Start the Git hook only if all the checks pass. If not, tell the user that the migration is partial, and give the work that remains.

## Gotchas

- **Do not add ruff or ty to the project.** They are global tools. The Git hook finds them in the uv tool directory.
- **An old uv cannot install a new Python.** Each version of uv contains a fixed list of Python versions. The script needs the stable Python 3.15, which is not in the list before uv 0.13.0. If uv does not find a version that the user asks for, a newer uv can have it. Ask the user before you upgrade uv.
- **Do not upgrade ruff or ty without approval.** All the projects of the user share them, so a new version can block commits in other projects. If the user accepts, run `uv tool upgrade ruff ty`. If the version does not change, the user pinned it. Keep the pin, and tell the user.
- **Do not write the setup files of a new project yourself.** The script creates them, and it does not replace files that exist.
- **Put project rules in `AGENTS.md`, not in `CLAUDE.md`.** `CLAUDE.md` only imports it for Claude Code, so that all agents share one file.
- **Some agents do not read `AGENTS.md` automatically.** If you are one of them, tell the user which setting is necessary. For Gemini CLI, it is `{"context": {"fileName": ["AGENTS.md", "GEMINI.md"]}}` in `.gemini/settings.json`.
- **Do not create or migrate a project in a uv workspace.** All the members share one lockfile and one environment, thus a change to one project changes the others. The script stops with code 3, also with `--nested`.
- **Do not use the Python of the system.** `python-preference = "only-managed"` in `pyproject.toml` makes uv install the version in `.python-version`.
- **ty does not add type hints.** It accepts a function without type hints. Write the hints yourself. The ruff `ANN` rules find the missing hints.
- **Git does not copy the hook setting to a clone.** In each clone, run `uv run --script <skill-dir>/scripts/setup.py activate <project-dir>` one time. Do not do this after a partial migration, or for a project inside a different repository, because these have no hook.
- **Add a local project with `uv add --no-workspace --editable <path>`.** Without `--no-workspace`, uv changes a project into a workspace if the path is below it.
