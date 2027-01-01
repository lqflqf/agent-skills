# Nested projects and Git hook conflicts

## Nested projects

The script stops if the location of a new project is inside a different Git repository or Python project. Ask the user to select one option:

- **A different location.** Run `new` again with the new path.
- **An independent project at this location.** Run `new` with `--nested`. The script does not change the parent project, and it does not add a Git hook.
- **A member of the parent uv workspace.** Do not use the script, because it stops with code 3 at this location. Run `uv init --managed-python --package <project-dir>`. This command changes the `pyproject.toml` file of the parent. uv reads `python-preference` only from the root of the workspace.

A Git hook applies to the full repository. Do not add one for a nested project unless the user asks for it. Do not add the rule about `core.hooksPath` to the `AGENTS.md` file of a nested project, because it can stop the hooks of the repository.

## Git hook conflicts

Git uses only one hook directory. If you set `core.hooksPath`, Git ignores the hooks that the repository uses now. Thus, the script does not set it when other hooks exist.

Show the conflicts to the user, and recommend one option:

- **The repository uses a hook framework.** Add the four check commands from [the hook template](../templates/pre-commit) to the configuration of that framework.
- **The repository has its own hooks.** Call `.githooks/pre-commit` from the hook that is in use.
- **The user does not need the old hooks.** Ask the user to remove them. Then start the new hook with the `activate` command. If the exit code is 0, add the rule about `core.hooksPath` from [the rules](../templates/AGENTS.md) to `AGENTS.md`.
