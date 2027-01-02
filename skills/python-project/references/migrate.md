# Migrate a project

Use this procedure to apply the standard setup to a project that already contains Python files.

Keep these items the same unless the user accepts a change: the directory layout, the build backend, the Python versions, the package versions, the commands, and the behavior of the code.

## 1. Inspect the project

Do not change files in this step. Do not run the code of the project.

```bash
uv run --script <skill-dir>/scripts/setup.py inspect <project-dir>
uvx ruff check --isolated --no-cache --select ANN --ignore ANN401 --statistics <project-dir>
uv tool list --outdated
```

If the first command stops with code 3, the project is in a uv workspace. Do not migrate it. Read [uv workspaces](./nested-and-hooks.md). Do not continue with this procedure.

The second command counts the missing type hints. The third command shows if the global ruff and ty are out of date. If it fails, continue without it.

Use the lines of the report as follows:

| Line | Action |
|---|---|
| `SOURCE` | Select the conversion in "Convert the packaging". If more than one source defines the dependencies, find which one the project uses. If this is not clear, ask the user. |
| `PROJECT` | This directory can be another project. If there is more than one project, ask the user which one to migrate. |
| `MISSING` | Recommend this change. |
| `CONFLICT` | Read [Git hook conflicts](./nested-and-hooks.md). Include the solution in the plan. |
| `REVIEW` | An old tool or command. Recommend a change for it. |
| `READ` | Read the file. Find the rules that do not agree with this setup. |
| `SKIPPED` | Do not add a Git hook unless the user asks for it. Recommend [checks in CI](./nested-and-hooks.md) in the plan. |
| `PARENT` | Read [Nested projects](./nested-and-hooks.md). If the parent does not have the solution yet, include it in the plan. |

The project already has the setup if you find none of these items:

- Missing type hints
- Rules that do not agree with this setup
- `MISSING`, `CONFLICT`, or `REVIEW` lines

In this case, tell the user that the project already has the setup. Then stop.

`PARENT` and `SKIPPED` lines, and global tools that are out of date, are not missing parts of the setup. Tell the user about them also in this case.

If a part of the setup is already present, do only the steps for the missing parts.

## 2. Give the plan to the user

Include these items:

- Each change, each conflict, and each rule that does not agree
- The files that you will delete
- The number of missing type hints
- The old tools that you recommend to remove. ruff and ty do not replace all functions of mypy, pylint, or tox.
- If ruff or ty is out of date, the upgrade from the installed version to the latest version. Tell the user that it changes the checks of all projects, and can block commits in them. The user can refuse it and accept the other changes.
- The questions that the user must answer

**Stop. Wait for the answer.** A request to migrate is not an answer, because the user does not know the changes yet. Continue immediately only if the user already accepted all the changes.

If there are many missing type hints, let the user select one option: add them all now, or do a partial migration.

## 3. Record the initial state

1. If there is no Git repository, run `git init` in the project directory.
2. Install the global tools if they are missing: `uv tool install ruff` and `uv tool install ty`. If the user accepted the upgrade, run `uv tool upgrade ruff ty`. If the version does not change, the user pinned it. Keep the pin. Tell the user about it.
3. Make a backup and two copies of the project. Use `before` for the tests of the old project. Convert the project in `after`.

   ```bash
   work=$(mktemp -d) && mkdir "$work/before" "$work/after" && echo "$work" &&
       tar -C <project-dir> --exclude=.venv --exclude=node_modules -cf "$work/backup.tar" . &&
       tar -C "$work/before" -xf "$work/backup.tar" &&
       tar -C "$work/after" -xf "$work/backup.tar"
   ```

   A different shell does not know `$work`. Use the path that the command prints.

4. In `before`, run the tests with the old tools. Record the result. If Poetry or Pipenv is not installed, use `uvx poetry` or `uvx pipenv`. If a test fails before the migration, tell the user. Do not correct it without approval.
5. If the project is a package, build it: `uv build --wheel -o "$work/wheel-before" "$work/before"`.

If this step shows much more work than the plan, stop. Ask the user how to continue.

## 4. Convert the packaging

Do this step in `$work/after`. Some commands delete the old files.

| Source | Conversion |
|---|---|
| Poetry | Run `uvx migrate-to-uv@0.12.0 --keep-current-build-backend`. If `[build-system]` limits `poetry-core` to a version before 2, change it to `poetry-core>=2`. |
| Pipenv | Add a `[project]` table that contains only `name` and `version` to `pyproject.toml`. Then run `uvx migrate-to-uv@0.12.0`. |
| requirements files | Read "Requirements files" below. |
| `setup.py` or `setup.cfg` | Write the same metadata in `[project]`. Use `setuptools.build_meta` as the build backend. Then run `uv lock`. Keep `setup.py` only if it contains build steps, for example C extensions. |
| `[project]` table | Keep it. Run `uv lock` if there is no `uv.lock`. Move development packages to the `dev` group. |
| PDM, conda, dynamic metadata, or a mixture | There is no standard conversion. Write the steps in the plan. |

- **Do not run `uv init` before `migrate-to-uv`.** The tool then ignores the old runtime dependencies without an error, and deletes the files that contain them.
- **If `migrate-to-uv` reports that the project already uses uv,** an earlier command made `uv.lock`. If the user does not use that file, delete it from the copy. Then try again.
- **Do not run only `uv lock` in a Poetry project.** The command is successful, but the lockfile does not contain the Poetry dependencies.
- **Remove `default-groups = "all"` if `dev` is the only group.** uv installs `dev` by default. If there are other groups, tell the user that `uv sync` installs all of them.

### Requirements files

1. Run `uv init --bare --no-workspace --name <name> --python <version>`. Use the oldest Python version that the project supports. Without `--python`, uv uses the version of this computer. If `pyproject.toml` exists, this command fails. Then add a `[project]` table with `name`, `version`, and `requires-python` to the file.
2. Add the runtime packages:
   - If there is a `.in` file, run `uv add --no-sync -r requirements.in -c requirements.txt`. This keeps the versions and adds only the direct dependencies. If there is no `.txt` file, omit `-c`.
   - If there is only a `.txt` file, run `uv add --no-sync -r requirements.txt`. If the file is the output of `pip freeze`, ask the user which packages are direct dependencies.
3. In the file for development, remove the line that includes the runtime file. Then run `uv add --no-sync --dev -r <file>`.

### Let uv manage Python

Do this step for all sources. Do not upgrade Python.

1. If there is no `.python-version`, find the version that the project uses now. For example, examine the CI files, the Dockerfile, or the old environment. Then run `uv python pin <version>`. If you cannot find it, ask the user.
2. Add this table to `pyproject.toml`. If `uv.toml` exists, add the setting there, because uv then ignores `[tool.uv]`.

   ```toml
   [tool.uv]
   python-preference = "only-managed"
   ```

3. If a Dockerfile runs uv with the Python of its image, set `UV_PYTHON_PREFERENCE=only-system` in that stage. Without it, the build fails or uses a different Python.
4. In CI, `.python-version` has priority over `actions/setup-python`. Use `astral-sh/setup-uv`. For a version matrix, set `UV_PYTHON` to the version of each job.

### Examine the result

1. Compare `pyproject.toml` with the old files. Examine the direct dependencies, extras, groups, markers, package indexes, Python versions, build backend, and commands.
2. Compare the package versions in `uv.lock` with the old lockfile.
3. Delete the old dependency files from `after`. The project must not use them any more.
4. If the project is a package, run `uv build --wheel -o "$work/wheel-after" "$work/after"`. Compare the file list, `METADATA`, and `entry_points.txt` of the two wheels.
5. Run the tests in `after`: `uv run --with pytest python -m pytest`. Compare the result with "Record the initial state".
6. If the result is correct, copy `pyproject.toml`, `uv.lock`, `.python-version`, and `uv.toml` (if it exists) to the project. Do not delete the old files yet.

## 5. Apply the setup

Make only the changes that the user accepted.

1. Run `uv add --dev pytest pytest-cov`. If ruff or ty is in the project, remove it with `uv remove`. For a package in a group or an extra, add `--dev`, `--group <name>`, or `--optional <name>`.
2. Merge this configuration with the tables that exist in `pyproject.toml`. Keep the settings of the user.

   ```toml
   [tool.ruff.lint]
   extend-select = ["ANN"]
   ignore = ["ANN401"]

   [tool.ty.rules]
   missing-type-argument = "error"

   [tool.pytest.ini_options]
   testpaths = ["tests"]

   [tool.coverage.run]
   source = ["src"]
   ```

   - Set `testpaths` and `source` to the directories of this project.
   - If the code is not in `src/` and the project has no `[build-system]` table, add `pythonpath = ["."]` to the pytest table. Without it, the tests cannot import the code.
   - If the code is in the root directory, use `source = ["."]` and `omit = ["tests/*"]`.
3. Make sure that `.gitignore` contains `__pycache__/`, `.venv`, and `.coverage`.
4. Copy [the rules](../templates/AGENTS.md) to `AGENTS.md`. If the file exists, add only the missing rules. Do not add the rule about `core.hooksPath` yet. Then make sure that `CLAUDE.md` contains the line `@AGENTS.md`. If `CLAUDE.md` contains rules for all agents, move them to `AGENTS.md`. If one file is a symbolic link to the other, keep the link. In this case, do not add the line.
5. Change the old commands in the CI files, the Makefile, the Dockerfile, and `README.md`.
6. Run `ruff format .` and `ruff check --fix .`. Examine the changes.
7. Add the type hints. Do not change the behavior of the code. Do not hide errors with `noqa` or `ty: ignore` unless the user asks for it.
8. If there are no tests, write tests for the code that exists. Without tests, pytest fails and the hook blocks each commit.

## 6. Verify the result

Run the hook template from the project directory. The new environment makes sure that no package comes from the old one.

```bash
cd <project-dir> && UV_PROJECT_ENVIRONMENT="$work/venv" sh <skill-dir>/templates/pre-commit
```

Compare the test results with "Record the initial state". Start each command of the project one time.

If the packages install and the results are the same, delete the old files that the user accepted to delete. Then run the command above again. If the project does not operate, do not delete files. Correct the cause, or restore the files from `backup.tar`.

## 7. Complete the migration

**If all the checks pass,** and the project is the root of the Git repository:

1. If the report has a `CONFLICT` line, apply the solution that the user accepted. Do not replace a `.githooks/pre-commit` file that exists. If the checks are now in a hook framework, omit the next steps.
2. Copy [the hook](../templates/pre-commit) to `.githooks/pre-commit`.
3. Start the hook:

   ```bash
   uv run --script <skill-dir>/scripts/setup.py activate <project-dir>
   ```

4. If the exit code is 0, add the rule about `core.hooksPath` from [the rules](../templates/AGENTS.md) to `AGENTS.md`.

**If a check fails, and you cannot correct it in the accepted plan,** the migration is partial. Do not copy or start the hook. Do not add the rule about `core.hooksPath`. An active hook blocks each commit.

**Do not delete `$work/backup.tar`,** even if the original files are in a commit. Git does not contain the changes that the user did not commit, or the files that it ignores. You can delete the other files in `$work`.

Tell the user:

- The changes, and the files that you deleted
- The result of each check
- For a partial migration, that the Git hook is not active, and the work that remains
- The path of the backup, `$work/backup.tar`

Do not commit unless the user asks.
