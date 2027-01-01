---
name: python-project
description: 'Creates Python projects from scratch, or migrates existing ones, to a standard setup with uv, ruff, ty, pytest, type hints, and a Git pre-commit hook. Use when asked to create, start, or scaffold a Python app, CLI, API, service, or library. Also use to migrate or convert a project from pip, requirements.txt, Poetry, Pipenv, or setup.py, to apply the standard Python setup, or to add a Dockerfile to a Python project. Not for daily work, such as adding dependencies, features, or tests, or for framework, database, or Python version migrations.'
license: MIT
---

# Python project

This skill gives a new or an existing Python project a standard setup, so that the user does not repeat instructions.

## When to Use This Skill

| Request | Procedure |
|---|---|
| A new Python app, CLI, API, service, library, or package | "Create a Project" below |
| Migrate, convert, or move an existing project to this setup, or apply the setup to it | "Migrate a Project" below |
| A Dockerfile, or a container for a Python project | [Docker](./references/docker.md) |

If the user asks for a new project, but the directory already contains Python files, ask which procedure the user wants.

Do not use this skill for daily work in a project that has the setup. The `CLAUDE.md` file of the project gives those rules. Do not use it to change the framework, the database, or the Python version of a project.

## Prerequisites

- Git, and Linux or macOS.
- uv. If `uv --version` fails, tell the user that you will install uv. Then run the official installer:

  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```

  The current shell can have an old `PATH`. If `uv` is not found after the installation, use `~/.local/bin/uv`.

The `new` command installs ruff and ty with `uv tool install` if they are missing.

## Create a Project

1. Run the script. Replace `<skill-dir>` with the directory of this file.

   ```bash
   uv run --script <skill-dir>/scripts/setup.py new <project-dir>
   ```

   - For a library, add `--lib`.
   - If the user gives a Python version, add `--python <version>`.
   - For the current directory, use `.` as `<project-dir>`.

2. Examine the exit code.

   | Code | Meaning | Action |
   |---|---|---|
   | 0 | The project is complete. | Continue with step 3. |
   | 1 | A command failed. | Correct the cause. Then run the same command again. |
   | 3 | The directory contains Python files, or is inside a different project. | For Python files, use "Migrate a Project". For a different project, read [nested projects](./references/nested-and-hooks.md). |
   | 4 | The project is complete, but the Git hook is not active. | Read [Git hook conflicts](./references/nested-and-hooks.md). |

3. Obey the rules that the script prints. They apply to all the code that you write in this project.
4. Write the code and the tests that the user asked for. Replace the example code and the example test.
5. Write a description in `pyproject.toml` and in `README.md`.
6. Run `.githooks/pre-commit`. In a nested project, run the checks from `CLAUDE.md`. Correct all failures.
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
- **Do not write the setup files of a new project yourself.** The script creates them, and it does not replace files that exist.
- **ty does not add type hints.** It accepts a function without type hints. Write the hints yourself. The ruff `ANN` rules find the missing hints.
- **Git does not copy the hook setting to a clone.** In each clone, run `uv run --script <skill-dir>/scripts/setup.py activate <project-dir>` one time. Do not do this after a partial migration.
