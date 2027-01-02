# Nested projects and Git hook conflicts

## Nested projects

The script stops if the location of a new project is inside a different Git repository or Python project. Ask the user to select one option:

- **A different location.** Run `new` again with the new path.
- **An independent project at this location.** Run `new` with `--nested`. The script does not change the parent project. If the location is inside a Git repository, the script does not add a Git hook.

A Git hook applies to the full repository. Do not add one for a project inside a repository unless the user asks for it. Do not add the rule about `core.hooksPath` to the `AGENTS.md` file of such a project, because it can stop the hooks of the repository.

### The repository uses the hook of this skill

The hook of the repository also runs ruff and ty on the nested project. ty uses the environment of the parent, so it cannot find the packages of the nested project, and the hook blocks each commit. The hook does not run the tests of the nested project.

Recommend that the user excludes the nested project in the `pyproject.toml` file of the parent. Do not change this file without approval. Merge these settings with the tables that exist:

```toml
[tool.ruff]
extend-exclude = ["<path-of-nested-project>"]

[tool.ty.src]
exclude = ["<path-of-nested-project>"]
```

Tell the user that no hook then checks the nested project. Its checks must run manually or in CI.

## uv workspaces

This skill does not support uv workspaces. If the script prints `UNSUPPORTED`, the location is a workspace, a member, or a different directory below the workspace root. Do not create or migrate the project manually with this setup, and do not remove the workspace. Tell the user the cause, and ask the user to select one option:

- **A location outside the workspace.** Use this skill there.
- **The conventions of the workspace.** Stop using this skill, and do the work as the workspace does it now.

## Git hook conflicts

Git uses only one hook directory. If you set `core.hooksPath`, Git ignores the hooks that the repository uses now. Thus, the script does not set it when other hooks exist.

Show the conflicts to the user, and recommend one option:

- **The repository uses a hook framework.** Add the four check commands from [the hook template](../templates/pre-commit) to the configuration of that framework.
- **The repository has its own hooks.** Call `.githooks/pre-commit` from the hook that is in use.
- **The user does not need the old hooks.** Ask the user to remove them. Then start the new hook with the `activate` command. If the exit code is 0, add the rule about `core.hooksPath` from [the rules](../templates/AGENTS.md) to `AGENTS.md`.
