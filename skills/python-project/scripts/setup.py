# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""Set up a Python project with uv, ruff, ty, pytest, and a Git pre-commit hook.

Run this script with uv:

    uv run --script setup.py new DIR
    uv run --script setup.py inspect DIR
    uv run --script setup.py activate DIR

Dependencies: uv and git. The script uses only the Python standard library.
Network: `new` downloads packages from PyPI, and Python if uv did not install it before.

Exit codes: 0 = complete, 1 = error, 2 = incorrect arguments,
3 = a user decision is necessary or the location is not supported, and nothing
changed, 4 = the Git hook is not active.
"""

from __future__ import annotations

import argparse
import fnmatch
import glob
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Iterator
from itertools import islice
from pathlib import Path
from typing import Any, NoReturn

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
HOOKS_DIR = ".githooks"
HOOK_MARKER = "Installed by the python-project skill."
# This file is present only while `new` is not complete. A second run then continues.
PROGRESS_FILE = ".python-project-setup"
GLOBAL_TOOLS = ("ruff", "ty")
DEV_PACKAGES = ("pytest", "pytest-cov")
IGNORED_FILES = ("__pycache__/", ".venv", ".coverage", "dist/")
# These variables can point to a different repository or environment.
LOCAL_ENV_VARS = {
    "GIT_COMMON_DIR",
    "GIT_DIR",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_PREFIX",
    "GIT_WORK_TREE",
    "VIRTUAL_ENV",
}
PROJECT_FILES = ("pyproject.toml", "setup.py", "setup.cfg", "Pipfile", "poetry.lock")
HOOK_FRAMEWORK_FILES = (
    ".pre-commit-config.yaml",
    ".pre-commit-config.yml",
    ".husky",
    "lefthook.yml",
    "lefthook.yaml",
    ".lefthook.yml",
    ".lefthook.yaml",
    ".overcommit.yml",
)
REQUIREMENTS = (
    "requirements*.in",
    "requirements*.txt",
    "requirements/*.in",
    "requirements/*.txt",
)
# Each source of dependencies, its table in pyproject.toml, and its files.
SOURCES = (
    ("uv", "uv", ("uv.lock",)),
    ("poetry", "poetry", ("poetry.lock",)),
    ("pdm", "pdm", ("pdm.lock",)),
    ("pipenv", "", ("Pipfile", "Pipfile.lock")),
    ("setuptools", "setuptools", ("setup.py", "setup.cfg")),
    ("requirements", "", REQUIREMENTS),
    ("conda", "", ("environment.yml", "environment.yaml")),
)
# Each tool that the setup can replace, and its configuration files.
OLD_TOOLS = {
    "autopep8": (),
    "black": (),
    "flake8": (".flake8",),
    "isort": (".isort.cfg",),
    "mypy": ("mypy.ini", ".mypy.ini"),
    "nox": ("noxfile.py",),
    "pylint": (".pylintrc", "pylintrc"),
    "pyright": ("pyrightconfig.json",),
    "tox": ("tox.ini",),
    "yapf": (".style.yapf",),
}
COMMAND_FILES = (
    ".github/workflows/*.yml",
    ".github/workflows/*.yaml",
    ".gitlab-ci.yml",
    "Dockerfile*",
    "Makefile",
    "justfile",
    "tox.ini",
    "noxfile.py",
)
OLD_COMMANDS = re.compile(
    r"\b(pip3? install|pip-compile|pip-sync|pipenv|poetry|pyenv|virtualenv|"
    r"setup\.py|actions/setup-python|" + "|".join(OLD_TOOLS) + r")\b"
)
# Most agents read AGENTS.md. Claude Code always reads CLAUDE.md, which imports it.
CLAUDE_IMPORT = "@AGENTS.md"
# Agents can load these files together with AGENTS.md.
INSTRUCTION_FILES = (
    "CLAUDE.md",
    "GEMINI.md",
    ".claude/CLAUDE.md",
    ".claude/rules/**/*.md",
    ".github/copilot-instructions.md",
    ".github/instructions/**/*.instructions.md",
)
RULE_FILES = (
    "AGENTS.md",
    *INSTRUCTION_FILES,
    "ruff.toml",
    ".ruff.toml",
    "ty.toml",
)
TOOL_CONFIG = """
[tool.uv]
python-preference = "only-managed"

[tool.ruff.lint]
extend-select = ["ANN"]
ignore = ["ANN401"]

[tool.ty.rules]
missing-type-argument = "error"

[tool.pytest.ini_options]
testpaths = ["tests"]

[tool.coverage.run]
source = ["src"]
"""
APP_TEST = """import pytest

from {module} import main


def test_main(capsys: pytest.CaptureFixture[str]) -> None:
    main()

    assert capsys.readouterr().out
"""
LIB_TEST = """from {module} import hello


def test_hello() -> None:
    assert hello()
"""


def stop(message: str, code: int = 1) -> NoReturn:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def clean_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in LOCAL_ENV_VARS}


def run(*command: str, cwd: Path | None = None) -> str:
    result = subprocess.run(
        command,
        cwd=cwd,
        env=clean_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr + result.stdout).strip()
        stop(f"ERROR: command failed: {' '.join(command)}\n{detail}")
    return result.stdout.strip()


def git(cwd: Path, *args: str) -> str | None:
    """Return the output of a Git command, or None if the command fails."""
    result = subprocess.run(
        ("git", *args),
        cwd=cwd,
        env=clean_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def find_uv() -> str:
    uv = (
        os.environ.get("UV")
        or shutil.which("uv")
        or shutil.which("uv", path=str(Path.home() / ".local/bin"))
    )
    if not uv:
        stop(
            "ERROR: uv is not found. Install it: "
            "https://docs.astral.sh/uv/getting-started/installation/"
        )
    return uv


def read_toml(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as error:
        stop(f"ERROR: {path} is not correct TOML: {error}")


def as_table(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def as_list(value: object) -> list[Any]:
    return value if isinstance(value, list) else []


def strings(value: object) -> list[str]:
    return [item for item in as_list(value) if isinstance(item, str)]


def subtable(data: dict[str, Any], *keys: str) -> dict[str, Any]:
    """Return a table in data, or an empty table if it is missing or not a table."""
    for key in keys:
        data = as_table(data.get(key))
    return data


def git_root(path: Path) -> Path | None:
    """Return the root of the Git repository that contains path."""
    while not path.exists():
        path = path.parent
    root = git(path, "rev-parse", "--show-toplevel")
    return Path(root).resolve() if root else None


def parent_project(target: Path) -> Path | None:
    return next((p for p in target.parents if (p / "pyproject.toml").is_file()), None)


def pytest_collects(parent: Path, target: Path) -> bool:
    """Return True if pytest in parent can collect the tests of target.

    Read only pyproject.toml. Without testpaths, or if no path in testpaths
    exists, pytest searches all the directories.
    """
    table = subtable(read_toml(parent / "pyproject.toml"), "tool", "pytest")
    testpaths = subtable(table, "ini_options").get("testpaths")
    testpaths = testpaths or table.get("testpaths")
    patterns = testpaths.split() if isinstance(testpaths, str) else strings(testpaths)
    paths = [
        (parent / path).resolve()
        for pattern in patterns
        for path in glob.glob(pattern, root_dir=parent, recursive=True)
    ]
    return not paths or any(
        target.is_relative_to(path) or path.is_relative_to(target) for path in paths
    )


def parent_effects(target: Path) -> list[str]:
    """Return the effects of the parent repository and project on target."""
    effects = []
    root = git_root(target)
    if root and root != target and is_our_hook(root / HOOKS_DIR / "pre-commit"):
        effects.append(
            f"the Git hook of {root} also checks this project, and can block commits."
        )
    parent = parent_project(target)
    if parent and pytest_collects(parent, target):
        effects.append(
            f"pytest in {parent} can also collect the tests of this project, and fail."
        )
    return [f"{effect} Read the procedure for nested projects." for effect in effects]


def project_files(target: Path) -> Iterator[Path]:
    """Yield the files of a project.

    Omit hidden directories, environments, and agent skills. Some agents install
    skills, such as this one, in a directory that is not hidden.
    """
    for directory, subdirectories, files in os.walk(target):
        subdirectories[:] = sorted(
            name
            for name in subdirectories
            if not name.startswith(".")
            and name not in ("node_modules", "venv")
            and not Path(directory, name, "pyvenv.cfg").exists()
            and not Path(directory, name, "SKILL.md").exists()
        )
        yield from (Path(directory, name) for name in sorted(files))


def python_signs(target: Path) -> list[str]:
    """Return the files that show that target already contains a Python project."""
    if not target.is_dir():
        return []
    signs = [name for name in PROJECT_FILES if (target / name).exists()]
    for pattern in ("requirements*.in", "requirements*.txt"):
        signs += [path.name for path in sorted(target.glob(pattern))]
    code = (path for path in project_files(target) if path.suffix == ".py")
    signs += [str(path.relative_to(target)) for path in islice(code, 5)]
    return list(dict.fromkeys(signs))[:5]


def refuse_workspace(target: Path) -> None:
    """Stop if target is in a uv workspace, which shares one lockfile.

    Do not compare target with the members. An incorrect result would let uv
    change the lockfile and the environment of the workspace.
    """
    for root in (target, *target.parents):
        pyproject = root / "pyproject.toml"
        if not pyproject.is_file():
            continue
        if "workspace" in subtable(read_toml(pyproject), "tool", "uv"):
            stop(
                f"UNSUPPORTED: {target} is in the uv workspace {root}\n"
                "Nothing changed. This setup does not support uv workspaces, and "
                "--nested does not change that. Ask the user to select a location "
                "outside the workspace, or to use the conventions of the workspace.",
                3,
            )


def is_our_hook(path: Path) -> bool:
    return path.is_file() and HOOK_MARKER in path.read_text(errors="replace")


def hook_conflicts(root: Path) -> list[str]:
    """Return the reasons not to change core.hooksPath in this repository."""
    conflicts = []
    hooks_path = git(root, "config", "--get", "core.hooksPath")
    if hooks_path and hooks_path.rstrip("/") != HOOKS_DIR:
        origin = git(root, "config", "--show-origin", "--get", "core.hooksPath")
        conflicts.append(f"core.hooksPath is already set: {origin}")
    conflicts += [
        f"a hook framework is present: {name}"
        for name in HOOK_FRAMEWORK_FILES
        if (root / name).exists()
    ]
    hook = root / HOOKS_DIR / "pre-commit"
    if hook.exists() and not is_our_hook(hook):
        conflicts.append(f"a different hook is present: {hook}")
    common_dir = git(root, "rev-parse", "--git-common-dir") or ".git"
    default_hooks = root / common_dir / "hooks"
    if default_hooks.is_dir():
        conflicts += [
            f"a Git hook is present: {path}"
            for path in sorted(default_hooks.iterdir())
            if path.suffix != ".sample" and path.is_file() and os.access(path, os.X_OK)
        ]
    return conflicts


def hooks_path_is_set(root: Path) -> bool:
    hooks_path = git(root, "config", "--get", "core.hooksPath") or ""
    return hooks_path.rstrip("/") == HOOKS_DIR


def hook_is_active(root: Path) -> bool:
    hook = root / HOOKS_DIR / "pre-commit"
    return hooks_path_is_set(root) and is_our_hook(hook) and os.access(hook, os.X_OK)


def activate(target: Path) -> None:
    """Start the pre-commit hook. Do not replace hooks that are already in use."""
    root = git_root(target)
    if root is None:
        stop(f"ERROR: {target} is not in a Git repository.")
    if hook_is_active(root):
        print(f"Git hook: active ({HOOKS_DIR}/pre-commit)")
        return
    hook = root / HOOKS_DIR / "pre-commit"
    if not hook.exists() and root != target:
        stop(
            f"ERROR: {target} is inside the Git repository {root}, and has no Git "
            "hook. Do not add one. Run the checks manually or in CI."
        )
    if not hook.exists():
        stop(f"ERROR: {hook} is missing. Copy the template first.")
    conflicts = hook_conflicts(root)
    if conflicts:
        lines = "\n".join(f"- {conflict}" for conflict in conflicts)
        stop(f"INCOMPLETE: the Git hook is not active.\n{lines}", 4)
    hook.chmod(0o755)
    # The value can come from the configuration of this worktree. A local value
    # would then change the hooks of the other worktrees.
    if not hooks_path_is_set(root):
        git(root, "config", "--local", "core.hooksPath", HOOKS_DIR)
    if not hook_is_active(root):
        stop(
            "INCOMPLETE: the Git hook is not active. "
            f"Run: git -C {root} config core.hooksPath {HOOKS_DIR}",
            4,
        )
    print(f"Git hook: active ({HOOKS_DIR}/pre-commit)")


def newer_versions(uv: str) -> dict[str, str]:
    """Return the latest version of each global tool that is out of date.

    The result is empty if the check fails, for example because an old uv does
    not have this option. The setup does not depend on this check.
    """
    result = subprocess.run(
        (uv, "tool", "list", "--outdated"),
        env=clean_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return {}
    found = re.findall(r"^(\S+) v\S+ \[latest: (\S+)\]", result.stdout, re.MULTILINE)
    return {tool: latest for tool, latest in found if tool in GLOBAL_TOOLS}


def install_global_tools(uv: str) -> list[str]:
    """Install the missing tools. Return the tools that are out of date.

    Do not upgrade a tool, because all the projects of the user share it.
    """
    tool_bin = Path(run(uv, "tool", "dir", "--bin"))
    for tool in GLOBAL_TOOLS:
        if not (tool_bin / tool).exists():
            run(uv, "tool", "install", tool)
    newer = newer_versions(uv)
    for tool in GLOBAL_TOOLS:
        note = f" (latest: {newer[tool]})" if tool in newer else ""
        print(f"Global tool: {run(str(tool_bin / tool), '--version')}{note}")
    return sorted(newer)


def write_if_missing(path: Path, content: str) -> None:
    if path.exists():
        print(f"Kept: {path.name} (already present)")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def has_rules(path: Path) -> bool:
    return path.is_file() and "uv run" in path.read_text(errors="replace")


def claude_reads_rules(path: Path) -> bool:
    return has_rules(path) or (
        path.is_file() and CLAUDE_IMPORT in path.read_text(errors="replace")
    )


def find_files(target: Path, patterns: tuple[str, ...]) -> list[str]:
    return [
        str(path.relative_to(target))
        for pattern in patterns
        for path in sorted(target.glob(pattern))
        if path.is_file()
    ]


def other_instructions(target: Path) -> list[str]:
    """Return the instruction files that can contain rules different from AGENTS.md.

    Omit a file that is empty, only imports AGENTS.md, or is a link to it.
    """
    return [
        name
        for name in find_files(target, INSTRUCTION_FILES)
        if not (target / name).samefile(target / "AGENTS.md")
        and (target / name).read_text(errors="replace").strip()
        not in ("", CLAUDE_IMPORT)
    ]


def add_ignored_files(gitignore: Path) -> None:
    """Add the necessary entries. `uv init` does not change a .gitignore that exists."""
    text = gitignore.read_text() if gitignore.exists() else ""
    present = {line.strip().strip("/") for line in text.splitlines()}
    missing = [entry for entry in IGNORED_FILES if entry.strip("/") not in present]
    if missing:
        separator = "" if not text or text.endswith("\n") else "\n"
        gitignore.write_text(f"{text}{separator}{'\n'.join(missing)}\n")


def new(args: argparse.Namespace) -> None:
    target: Path = args.dir
    uv = find_uv()
    progress = target / PROGRESS_FILE
    refuse_workspace(target)
    signs = python_signs(target)
    if signs and not progress.exists():
        stop(
            f"DECISION: {target} already contains Python files: {', '.join(signs)}\n"
            "Nothing changed. Use the migration procedure.",
            3,
        )
    root = git_root(target)
    in_repository = root is not None and root != target
    parents = [f"- Git repository: {root}"] if in_repository else []
    if parent := parent_project(target):
        parents.append(f"- Python project: {parent}")
    if parents and not args.nested:
        details = "\n".join(parents)
        effect = " The script then adds no Git hook." if in_repository else ""
        stop(
            f"DECISION: {target} is inside:\n{details}\n"
            "Nothing changed. If the user accepts a project at this location, "
            f"use --nested.{effect}",
            3,
        )

    outdated = install_global_tools(uv)
    target.mkdir(parents=True, exist_ok=True)
    progress.touch()
    if not (target / "pyproject.toml").exists():
        command = [uv, "init", "--managed-python", "--no-workspace"]
        command += ["--lib" if args.lib else "--package"]
        command += ["--name", args.name] if args.name else []
        command += ["--python", args.python] if args.python else []
        run(*command, str(target))
    module = next((p.parent for p in (target / "src").glob("*/__init__.py")), None)
    if module is None:
        stop(
            f"ERROR: {target / 'pyproject.toml'} exists, but src/ contains no package. "
            "Possibly, `uv init` did not complete in an earlier run. Make sure that "
            "pyproject.toml contains no work of the user, and delete it. Then run "
            "the same command again."
        )
    hook = target / HOOKS_DIR / "pre-commit"
    if not in_repository and not hook.exists():
        write_if_missing(hook, (TEMPLATES / "pre-commit").read_text())
        hook.chmod(0o755)

    pyproject = target / "pyproject.toml"
    if "[tool.ruff" not in pyproject.read_text():
        with pyproject.open("a") as file:
            file.write(TOOL_CONFIG)
    add_ignored_files(target / ".gitignore")
    rules = (TEMPLATES / "AGENTS.md").read_text()
    if in_repository or hook_conflicts(target):
        # This rule would stop the hooks that the repository uses now.
        lines = rules.splitlines(keepends=True)
        rules = "".join(line for line in lines if "core.hooksPath" not in line)
    write_if_missing(target / "AGENTS.md", rules)
    write_if_missing(target / "CLAUDE.md", f"{CLAUDE_IMPORT}\n")

    if not any((target / "tests").glob("**/test_*.py")):
        is_app = "def main(" in (module / "__init__.py").read_text()
        name = "test_main.py" if is_app else "test_hello.py"
        content = (APP_TEST if is_app else LIB_TEST).format(module=module.name)
        write_if_missing(target / "tests" / name, content)
    run(uv, "add", "--dev", *DEV_PACKAGES, cwd=target)

    # The hook is also the final test of the new project.
    run("sh", str(TEMPLATES / "pre-commit"), cwd=target)
    print(f"Project: {target} (package: src/{module.name})")
    print("Checks: ruff, ty, and pytest pass")
    if outdated:
        print(
            "ACTION: ask the user whether to upgrade the global tools that are out "
            f"of date: uv tool upgrade {' '.join(outdated)}. Tell the user that this "
            "changes the checks of all projects, and can block commits in them."
        )
    if not has_rules(target / "AGENTS.md"):
        print("ACTION: add the rules below to AGENTS.md")
    if not claude_reads_rules(target / "CLAUDE.md"):
        print(f"ACTION: add this line to CLAUDE.md: {CLAUDE_IMPORT}")
    if others := other_instructions(target):
        print(
            f"ACTION: read {', '.join(others)}. Agents can load these files together "
            "with AGENTS.md. If a rule in them does not agree with the rules below, "
            "ask the user which rule to keep before you change a file."
        )
    for effect in parent_effects(target):
        print(f"ACTION: {effect}")
    print("\nObey these rules in this project:\n")
    print(rules.strip())
    print()
    if in_repository:
        print(
            "Git hook: not added, because the project is inside a repository. "
            "Recommend the checks in CI from the procedure for nested projects."
        )
    else:
        try:
            activate(target)
        except SystemExit as error:
            # With code 4, the project is complete. `activate` then starts the hook.
            if error.code == 4:
                progress.unlink()
            raise
    progress.unlink()


def dependency_name(requirement: str) -> str:
    match = re.match(r"[A-Za-z0-9._-]+", requirement)
    return re.sub(r"[-_.]+", "-", match.group()).lower() if match else ""


def dependency_names(requirements: object) -> set[str]:
    return {dependency_name(item) for item in strings(requirements)}


def group_names(groups: dict[str, Any], name: str, seen: frozenset[str]) -> set[str]:
    """Return the packages of a dependency group and of the groups that it includes."""
    if name in seen:
        return set()
    items = as_list(groups.get(name))
    packages = dependency_names(items)
    for item in items:
        included = as_table(item).get("include-group")
        if isinstance(included, str):
            packages |= group_names(groups, included, seen | {name})
    return packages


def dependency_sources(target: Path, data: dict[str, Any]) -> dict[str, list[str]]:
    """Return the evidence of each tool that can define the dependencies."""
    tool = subtable(data, "tool")
    sources = {"[project] table": ["pyproject.toml"]} if "project" in data else {}
    for name, table, patterns in SOURCES:
        evidence = [f"[tool.{table}]"] if table in tool else []
        for pattern in patterns:
            evidence += [
                str(path.relative_to(target))
                for path in sorted(target.glob(pattern))
                if path.is_file()
            ]
        if evidence:
            sources[name] = evidence
    return sources


def old_dependencies(target: Path, data: dict[str, Any]) -> set[str]:
    """Return the packages in the files of other tools. Do not run setup.py."""
    poetry = subtable(data, "tool", "poetry")
    tables = [poetry.get("dependencies"), poetry.get("dev-dependencies")]
    tables += [
        group.get("dependencies")
        for group in subtable(poetry, "group").values()
        if isinstance(group, dict)
    ]
    pipfile = target / "Pipfile"
    if pipfile.is_file():
        tables += [
            table
            for name, table in read_toml(pipfile).items()
            if name not in ("source", "requires", "scripts", "pipenv")
        ]
    packages = {dependency_name(name) for table in tables for name in as_table(table)}
    for pattern in REQUIREMENTS:
        for path in target.glob(pattern):
            if path.is_file():
                lines = path.read_text(errors="replace").splitlines()
                packages |= dependency_names([line.strip() for line in lines])
    return packages


def old_tools(
    target: Path, data: dict[str, Any], packages: set[str]
) -> dict[str, list[str]]:
    """Return the evidence of each tool that the setup can replace."""
    found = {}
    for name, files in OLD_TOOLS.items():
        evidence = [f"[tool.{name}]"] if name in subtable(data, "tool") else []
        evidence += ["dependency"] if name in packages else []
        evidence += [file for file in files if (target / file).is_file()]
        if evidence:
            found[name] = evidence
    return found


def old_commands(target: Path) -> dict[str, list[str]]:
    """Return the files that start other tools, and the names of these tools."""
    found = {}
    for pattern in COMMAND_FILES:
        for path in sorted(target.glob(pattern)):
            if path.is_file():
                commands = OLD_COMMANDS.findall(path.read_text(errors="replace"))
                if commands:
                    found[str(path.relative_to(target))] = sorted(set(commands))
    return found


def python_checks(target: Path) -> dict[str, bool]:
    """Return the checks of the Python version."""
    # If uv.toml exists, uv ignores the [tool.uv] table.
    config = target / "uv.toml"
    pyproject = target / "pyproject.toml"
    if config.is_file():
        settings = read_toml(config)
    elif pyproject.is_file():
        settings = subtable(read_toml(pyproject), "tool", "uv")
    else:
        settings = {}
    return {
        ".python-version": (target / ".python-version").is_file(),
        "Python managed by uv": settings.get("python-preference") == "only-managed",
    }


def inspect(target: Path) -> None:
    """Print the differences from the standard setup. Change nothing."""
    if not target.is_dir():
        stop(f"ERROR: {target} is not a directory.")
    refuse_workspace(target)
    pyproject = target / "pyproject.toml"
    data = read_toml(pyproject) if pyproject.is_file() else {}
    project = subtable(data, "project")
    groups = subtable(data, "dependency-groups")
    dev = group_names(groups, "dev", frozenset())
    everywhere = dependency_names(project.get("dependencies"))
    extras = subtable(project, "optional-dependencies")
    for group in (*groups.values(), *extras.values()):
        everywhere |= dependency_names(group)
    everywhere |= old_dependencies(target, data)
    lint = subtable(data, "tool", "ruff", "lint")
    rules = {*strings(lint.get("select")), *strings(lint.get("extend-select"))}
    ignored = {*strings(lint.get("ignore")), *strings(lint.get("extend-ignore"))}
    ty_rules = subtable(data, "tool", "ty", "rules")
    files = list(project_files(target))
    root = git_root(target)
    nested = root is not None and root != target
    checks = {
        "pyproject.toml": pyproject.is_file(),
        "[project] table": bool(project),
        "uv.lock": (target / "uv.lock").is_file(),
        **python_checks(target),
        "pytest in the dev group": "pytest" in dev,
        "pytest-cov in the dev group": "pytest-cov" in dev,
        "ruff and ty not in the project": everywhere.isdisjoint(GLOBAL_TOOLS),
        "ruff ANN rules": bool(rules & {"ALL", "ANN"}) and "ANN" not in ignored,
        "ty missing-type-argument rule": ty_rules.get("missing-type-argument")
        == "error",
        "tests": any(
            fnmatch.fnmatch(path.name, pattern)
            for path in files
            for pattern in ("test_*.py", "*_test.py")
        ),
        "uv rules in AGENTS.md": has_rules(target / "AGENTS.md"),
        "AGENTS.md imported in CLAUDE.md": claude_reads_rules(target / "CLAUDE.md"),
    }
    if not nested:
        checks["Git hook active"] = root is not None and hook_is_active(root)
    print(f"Project: {target}")
    print(f"Git root: {root or 'none'}")
    print(f"Parent Python project: {parent_project(target) or 'none'}")
    print(f"Python files: {', '.join(python_signs(target)) or 'none'}")
    backend = subtable(data, "build-system").get("build-backend")
    print(f"Build backend: {backend or 'none'}")
    for name, evidence in dependency_sources(target, data).items():
        print(f"SOURCE   {name}: {', '.join(evidence)}")
    markers = (*PROJECT_FILES, "requirements.txt")
    for directory in sorted({path.parent for path in files if path.name in markers}):
        if directory != target:
            print(f"PROJECT  {directory.relative_to(target)} (can be another project)")
    for name, present in checks.items():
        print(f"{'OK      ' if present else 'MISSING '} {name}")
    if nested:
        print("SKIPPED  Git hook (the project is not the root of the repository)")
    for effect in parent_effects(target):
        print(f"PARENT   {effect}")
    for conflict in hook_conflicts(root) if root and not nested else []:
        print(f"CONFLICT {conflict}")
    for name, evidence in old_tools(target, data, everywhere).items():
        print(f"REVIEW   {name}: {', '.join(evidence)}")
    for name, commands in old_commands(target).items():
        print(f"REVIEW   {name} uses: {', '.join(commands)}")
    if dynamic := strings(project.get("dynamic")):
        print(f"REVIEW   dynamic metadata: {', '.join(dynamic)}")
    for name in find_files(target, RULE_FILES):
        print(f"READ     {name} (its rules can be different from this setup)")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    new_parser = commands.add_parser("new", help="create and configure a new project")
    new_parser.add_argument("--name", help="project name (default: the directory name)")
    new_parser.add_argument("--python", help="Python version, for example 3.13")
    new_parser.add_argument("--lib", action="store_true", help="create a library")
    new_parser.add_argument(
        "--nested",
        action="store_true",
        help="permit a location inside a different repository or project",
    )
    inspect_parser = commands.add_parser(
        "inspect", help="compare a project with the setup, and change nothing"
    )
    activate_parser = commands.add_parser(
        "activate", help="start the Git hook in a clone"
    )
    for subparser in (new_parser, inspect_parser, activate_parser):
        subparser.add_argument("dir", type=Path, nargs="?", default=Path())
    args = parser.parse_args()
    args.dir = args.dir.expanduser().resolve()
    if not shutil.which("git"):
        stop("ERROR: git is not found. Install git.")

    if args.command == "new":
        new(args)
    elif args.command == "inspect":
        inspect(args.dir)
    else:
        activate(args.dir)


if __name__ == "__main__":
    main()
