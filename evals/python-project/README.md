# Tests for the python-project skill

The tests have three layers. Run all commands from the root of the repository.

| Layer | Question | AI credits |
|---|---|---|
| Script tests | Do the setup script and the Git hook operate correctly? | No |
| Trigger evals | Does the skill load only when it is necessary? | Yes |
| Full evals | Does a usual request give the standard setup? | Yes |

[The Python workflow](../../.github/workflows/python.yml) runs the script tests and the static checks on each pull request, on each push to `main`, and each week. It does not run the evals.

## Script tests

Run these tests after each change to `scripts/setup.py` or `templates/pre-commit`.

```bash
uv run --no-project --with pytest pytest tests/python-project
```

The tests use a temporary home directory. They do not change your tools or your Git configuration. If `/tmp` is small, set `TMPDIR` to a directory with 1 GB of free space.

## Static checks

Run these checks after each change to Python code or shell scripts. The script tests do not examine `run.py` and `grade.py`.

```bash
uvx ruff format --check .
uvx ruff check .
uvx --with pytest ty check --python-version 3.15 --exclude 'evals/*/fixtures/' .
uvx --from shellcheck-py shellcheck skills/python-project/templates/pre-commit evals/python-project/fixture.sh
```

ty ignores the fixtures, because their dependencies are not installed.

## Evals

The evals start Copilot CLI in a container that has an empty configuration. Thus, your settings and your other skills have no effect on the result.

### Prepare

1. Install Docker and Copilot CLI on Linux.
2. Create a fine-grained personal access token that has only the "Copilot Requests" permission.
3. Set the token in your shell. Do not write it in a file of this repository.

   ```bash
   read -rs COPILOT_GITHUB_TOKEN && export COPILOT_GITHUB_TOKEN
   ```

4. Build the container image.

   ```bash
   python3 evals/python-project/run.py build
   ```

**The agent can read the token, and it has all permissions in the container.** Use a token that has no other permission.

### Run

Start with one trigger eval and one full eval. Read the credits in `summary.json` before you run the others.

```bash
python3 evals/python-project/run.py triggers --runs 1 --only 1
python3 evals/python-project/run.py full --only new-project --no-baseline
```

Then run all the evals.

```bash
python3 evals/python-project/run.py triggers
python3 evals/python-project/run.py full
```

- Each run has a credit limit. Use `--max-credits` to change it.
- With Claude Sonnet 5.5, a trigger run uses approximately 2 credits, and a full run uses 3 to 14 credits.
- Use `--model` to select a model.
- The results are in `evals/python-project/results/`. Git ignores this directory.

### When to run

- Run the trigger evals when the `description` in `SKILL.md` changes.
- Run the full evals before a release.

### Pass criteria

- **Trigger evals:** each query is correct in at least 2 of 3 runs.
- **Full evals:** all the assertions pass in the runs with the skill.
- **Comparison:** the runs without the skill must fail some assertions. If they all pass, the skill has no value.

### Limits

- The trigger evals give the agent only tools that read files. This makes each run short, but the agent can behave differently with all tools.
- The migration evals accept the changes in the first prompt, because a run has only one prompt. The `existing-project` eval examines if the agent waits for an answer.
- The migration evals use a Poetry project and a `requirements.txt` project. They do not examine Pipenv or `setup.py`.
- The evals do not test Claude Code or other agents. You can use the same prompts there and examine the results.

## Files

| File | Content |
|---|---|
| `trigger_queries.json` | Queries that must load the skill, and queries that must not |
| `evals.json` | Tasks and assertions |
| `fixture.sh`, `fixtures/` | The start files for each test |
| `run.py` | The commands that start the evals |
| `grade.py` | The code that examines each assertion |
