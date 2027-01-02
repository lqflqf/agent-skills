# Nested projects and Git hook conflicts

## Nested projects

The script stops if the location of a new project is inside a different Git repository or Python project. Ask the user to select one option:

- **A different location.** Run `new` again with the new path.
- **An independent project at this location.** Run `new` with `--nested`. The script does not change the parent project. If the location is inside a Git repository, the script does not add a Git hook.

A Git hook applies to the full repository. Do not add one for a project inside a repository unless the user asks for it. Recommend CI instead. Read "Checks in CI" below. Do not add the rule about `core.hooksPath` to the `AGENTS.md` file of such a project, because it can stop the hooks of the repository.

### The repository uses the hook of this skill

The hook of the repository also runs ruff and ty on the nested project. ty uses the environment of the parent, so it cannot find the packages of the nested project, and the hook blocks each commit. The hook does not run the tests of the nested project.

Recommend that the user excludes the nested project in the `pyproject.toml` file of the parent. Do not change this file without approval. Merge these settings with the tables that exist:

```toml
[tool.ruff]
extend-exclude = ["<path-of-nested-project>"]

[tool.ty.src]
exclude = ["<path-of-nested-project>"]
```

Tell the user that no hook then checks the nested project. Recommend "Checks in CI" below.

### The parent project uses pytest

If the configuration of the parent has no `testpaths`, pytest in the parent also collects the tests of the nested project. It cannot import the nested package, thus all the tests of the parent stop with `ModuleNotFoundError`. The script reads only `pyproject.toml`, so examine `pytest.ini`, `tox.ini`, and `setup.cfg` also. If the parent does not use pytest, or limits it in one of these files, no change is necessary.

Recommend that the user sets `testpaths` in the configuration file that the parent uses now. Do not change this file without approval. Include all the directories that contain tests of the parent, not only `tests`, because pytest ignores the other directories without a message:

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
```

Run `pytest --collect-only -q` in the parent before and after the change. The list must contain the same tests of the parent, and no tests of the nested project.

### The parent project depends on the nested project

Run this command in the parent:

```bash
uv add --no-workspace --editable <path-of-nested-project>
```

**Do not omit `--no-workspace`.** Without it, `uv add` changes the parent into a uv workspace without a question, and this skill then does not support the two projects. `uv init` does the same for a new project below the parent.

If uv finds no solution because of the Python version, `requires-python` of the nested project does not include all the versions of the parent. Ask the user which of the two to change.

### Checks in CI

No Git hook checks a project inside a repository, so an error can go into a commit. Recommend that the user runs the checks in CI. The CI files are not in the nested project, so do not add or change them without approval.

- **GitHub Actions:** copy [the workflow](../templates/nested-ci.yml) to `.github/workflows/python-projects.yml` in the root of the repository. Replace `path/to/project` with the path of the project from the root, and `main` with the default branch. If this file exists, add only one line to `matrix.project`.
- **A different CI system:** run the `run` commands of the workflow in the directory of the project.

If the CI of the repository already runs the same checks for the project, no change is necessary. The workflow uses the newest ruff and ty, but the global tools keep their version until the user upgrades them. Thus, CI can find errors that the local checks do not find. If this occurs, compare the versions, and recommend `uv tool upgrade ruff ty`.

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
