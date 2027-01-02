# Agent Skills

[![CI](https://img.shields.io/github/actions/workflow/status/lqflqf/agent-skills/python.yml?branch=main&label=CI)](https://github.com/lqflqf/agent-skills/actions/workflows/python.yml)
[![Release](https://img.shields.io/github/v/release/lqflqf/agent-skills)](https://github.com/lqflqf/agent-skills/releases/latest)
[![License](https://img.shields.io/github/license/lqflqf/agent-skills)](./LICENSE)

This repository contains reusable [Agent Skills](https://agentskills.io/specification) for coding agents, such as GitHub Copilot CLI and Claude Code. You install each skill with `gh skill`.

## Skills

| Skill | Description |
|---|---|
| [python-project](./skills/python-project/README.md) | Creates Python projects, or migrates existing ones, to a standard setup with uv, ruff, ty, pytest, and a Git pre-commit hook. |

The README file of each skill gives its requirements and examples.

## Install a skill

You must have [GitHub CLI](https://cli.github.com/) 2.90.0 or later.

Install a skill in the current project:

```bash
gh skill install lqflqf/agent-skills python-project
```

To install the skill for all your projects, add `--scope user`. To select an agent, add `--agent <agent>`, for example `--agent claude-code`.

## Update a skill

```bash
gh skill update python-project
```

Before you update, read the [release notes](https://github.com/lqflqf/agent-skills/releases). They identify the changes that are not compatible with earlier versions.

## Repository layout

| Directory | Contents |
|---|---|
| `skills/` | The skills. `gh skill` installs only the directory of the skill that you select. |
| `tests/` | The tests for the scripts in the skills. |
| `evals/` | The evals, which examine the results of an agent that uses a skill. |

To change a skill or add a new one, read the [repository instructions](./.github/copilot-instructions.md). To run the tests, read the [test instructions for python-project](./evals/python-project/README.md).

## License

[MIT](./LICENSE)
