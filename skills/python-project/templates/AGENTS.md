# Python project rules

- Use `uv` for all Python work. Do not use `pip`, `venv`, `poetry`, or `pyenv`.
- uv installs Python. `.python-version` selects the version for development, and `requires-python` in `pyproject.toml` gives the versions that the project supports. To change the first, use `uv python pin <version>`.
- Run code with `uv run <command>`.
- Add a package with `uv add <package>`. For a development package, use `uv add --dev <package>`.
- Add a local project with `uv add --no-workspace --editable <path>`. Without `--no-workspace`, uv can change this project into a workspace.
- Do not add `ruff` or `ty` to the project. They are global tools from `uv tool install`.
- If a Python language server is available, use it to find definitions and references and to rename symbols.
- Write type hints for all function parameters and return values. This rule also applies to tests.
- Write comments and docstrings in ASD-STE100 Simplified Technical English. In comments, explain why, not what.
- Write tests in `tests/` for new behavior.
- After you change Python code, run `ruff format .`, `ruff check --fix .`, `ty check`, and `uv run pytest`.
- In a new clone, run `git config core.hooksPath`. If it prints no value, run `git config core.hooksPath .githooks` to start the Git hook.
- Do not use `git commit --no-verify` unless the user tells you to.
