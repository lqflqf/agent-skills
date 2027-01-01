# Existing and nested projects

Use this procedure when the project already contains Python files, or when the location is inside a different project.

## Apply the setup to an existing project

1. Compare the project with the setup. This command changes nothing.

   ```bash
   uv run --script <skill-dir>/scripts/setup.py inspect <project-dir>
   ```

2. Read each file that the report marks with `READ`. Find the rules that do not agree with this setup.
3. Give the user a list of the changes that you recommend. Include each `MISSING` line, each `CONFLICT` line, and each rule that does not agree.
4. Stop, and wait for the answer of the user. A request to apply the setup is not an answer, because the user does not know the changes yet. Continue immediately only if the user already accepted all the changes.
5. Make only the changes that the user accepted. Use the table below.
6. Run the checks. Tell the user about failures in code that you did not change.

| Missing item | Change |
|---|---|
| `pyproject.toml` | Run `uv init --bare`. Then import the old file with `uv add -r requirements.txt`. |
| `uv.lock` | Run `uv lock`. |
| pytest or pytest-cov | Run `uv add --dev pytest pytest-cov`. |
| ruff and ty not in the project | Run `uv remove ruff ty`. Add `--dev` or `--group <name>` if necessary. |
| ruff `ANN` rules and ty rule | Add the configuration below to `pyproject.toml`. |
| tests directory | Write tests for the code that exists. |
| `CLAUDE.md` | Copy [the template](../templates/CLAUDE.md). If the file exists, add only the missing rules. |
| Git hook | Use the procedure below. |

Use this configuration. Merge it with tables that exist:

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

If the code is not in `src/`, set `source` to the directory of the code. If the project has no `[build-system]` table, also add `pythonpath = ["."]` to the pytest table.

Make sure that `.gitignore` contains `__pycache__/`, `.venv`, and `.coverage`.

To add the Git hook:

1. If the report contains a `CONFLICT` line, read "Git hook conflicts" below. Do not continue with this procedure.
2. Copy [the template](../templates/pre-commit) to `.githooks/pre-commit`.
3. Start the hook:

   ```bash
   uv run --script <skill-dir>/scripts/setup.py activate <project-dir>
   ```

**Add the type hint rules and the Git hook last.** In old code, these rules can find many errors. The hook then blocks each commit. Before you add the rules, tell the user the number of errors:

```bash
ruff check --extend-select ANN --ignore ANN401 --statistics <project-dir>
```

## Nested projects

The script stops if the location is inside a different Git repository or Python project. Ask the user to select one option:

- **A different location.** Run `new` again with the new path.
- **An independent project at this location.** Run `new` with `--nested`. The script does not change the parent project, and it does not add a Git hook.
- **A member of the parent uv workspace.** Do not use the script, because it stops with code 3 at this location. Run `uv init --package <project-dir>`. This command changes the `pyproject.toml` file of the parent.

A Git hook applies to the full repository. Do not add one for a nested project unless the user asks for it.

## Git hook conflicts

Git uses only one hook directory. If you set `core.hooksPath`, Git ignores the hooks that the repository uses now. Thus, the script does not set it when other hooks exist.

Show the conflicts to the user, and recommend one option:

- **The repository uses a hook framework.** Add the four check commands from [the hook template](../templates/pre-commit) to the configuration of that framework.
- **The repository has its own hooks.** Call `.githooks/pre-commit` from the hook that is in use.
- **The user does not need the old hooks.** Ask the user to remove them. Then start the new hook with the `activate` command.
