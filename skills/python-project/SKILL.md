---
name: python-project
description: 'Sets up Python projects with uv, ruff, ty, pytest, type hints, and a Git pre-commit hook. Use when asked to create, start, or scaffold a Python app, CLI, API, service, or library. Also use to apply this standard setup to an existing project, or to add a Dockerfile to one. Not for daily work in a project, such as adding dependencies, features, or tests.'
license: MIT
---

# Python project

This skill creates a Python project with a standard setup, so that the user does not repeat instructions.

## When to Use This Skill

- The user asks for a new Python app, CLI, API, service, library, or package.
- The user asks to apply the standard Python setup to an existing project.
- The user asks for a Dockerfile, or asks to put a Python project in a container.

Do not use this skill for daily work in a project that has the setup. The `CLAUDE.md` file of the project gives those rules.

## Prerequisites

- Git, and Linux or macOS.
- uv. If `uv --version` fails, tell the user that you will install uv. Then run the official installer:

  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```

  The current shell can have an old `PATH`. If `uv` is not found after the installation, use `~/.local/bin/uv`.

The script installs ruff and ty with `uv tool install` if they are missing.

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
   | 3 | The directory contains Python files, or is inside a different project. | Read [existing projects](./references/existing-projects.md). |
   | 4 | The project is complete, but the Git hook is not active. | Read "Git hook conflicts" in [existing projects](./references/existing-projects.md). |

3. Obey the rules that the script prints. They apply to all the code that you write in this project.
4. Write the code and the tests that the user asked for. Replace the example code and the example test.
5. Write a description in `pyproject.toml` and in `README.md`.
6. Run `.githooks/pre-commit`. In a nested project, run the checks from `CLAUDE.md`. Correct all failures.
7. Tell the user the result. Do not commit unless the user asks.

## Other Tasks

- **Existing project:** read [existing projects](./references/existing-projects.md). First, give the user a list of the changes, and then stop. Do not change files until the user accepts the list. This rule also applies when the user asks you to apply the setup.
- **Dockerfile or container:** read [Docker](./references/docker.md).

## Gotchas

- **Do not add ruff or ty to the project.** They are global tools. The Git hook finds them in the uv tool directory.
- **Do not write the setup files yourself.** The script creates them, and it does not replace files that exist.
- **ty does not add type hints.** It accepts a function without type hints. Write the hints yourself. The ruff `ANN` rules find the missing hints.
- **Git does not copy the hook setting to a clone.** In each clone, run `uv run --script <skill-dir>/scripts/setup.py activate <project-dir>` one time.
