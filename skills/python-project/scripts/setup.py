# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Set up a Python project with uv, ruff, ty, pytest, and a Git pre-commit hook.

Run this script with uv:

    uv run --script setup.py new DIR
    uv run --script setup.py inspect DIR
    uv run --script setup.py activate DIR

Dependencies: uv and git. The script uses only the Python standard library.
Network: `new` downloads packages from PyPI, and can download Python.

Exit codes: 0 = complete, 1 = error, 2 = incorrect arguments,
3 = a user decision is necessary and nothing changed, 4 = the Git hook is not active.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import shutil
import subprocess
import sys
import tomllib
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
RULE_FILES = (
    "AGENTS.md",
    ".github/copilot-instructions.md",
    "ruff.toml",
    ".ruff.toml",
    "ty.toml",
)
TOOL_CONFIG = """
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


def git_root(path: Path) -> Path | None:
    """Return the root of the Git repository that contains path."""
    while not path.exists():
        path = path.parent
    root = git(path, "rev-parse", "--show-toplevel")
    return Path(root).resolve() if root else None


def parent_project(target: Path) -> Path | None:
    return next((p for p in target.parents if (p / "pyproject.toml").is_file()), None)


def python_signs(target: Path) -> list[str]:
    """Return the files that show that target already contains a Python project."""
    if not target.is_dir():
        return []
    signs = [name for name in PROJECT_FILES if (target / name).exists()]
    signs += [path.name for path in sorted(target.glob("requirements*.txt"))]
    for directory, subdirectories, files in os.walk(target):
        subdirectories[:] = sorted(
            name
            for name in subdirectories
            if not name.startswith(".") and name not in ("node_modules", "venv")
        )
        found = [
            Path(directory, name) for name in sorted(files) if name.endswith(".py")
        ]
        signs += [str(path.relative_to(target)) for path in found]
        if len(signs) > 5:
            break
    return list(dict.fromkeys(signs))[:5]


def parent_workspace(target: Path) -> Path | None:
    """Return the uv workspace that includes target as a member."""
    for parent in target.parents:
        pyproject = parent / "pyproject.toml"
        if not pyproject.is_file():
            continue
        workspace = (
            read_toml(pyproject).get("tool", {}).get("uv", {}).get("workspace", {})
        )
        path = target.relative_to(parent).as_posix()

        def matches(patterns: list[str], path: str = path) -> bool:
            return any(fnmatch.fnmatch(path, item.rstrip("/")) for item in patterns)

        if matches(workspace.get("members", [])) and not matches(
            workspace.get("exclude", [])
        ):
            return parent
    return None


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


def hook_is_active(root: Path) -> bool:
    hook = root / HOOKS_DIR / "pre-commit"
    hooks_path = git(root, "config", "--get", "core.hooksPath") or ""
    return (
        hooks_path.rstrip("/") == HOOKS_DIR
        and is_our_hook(hook)
        and os.access(hook, os.X_OK)
    )


def activate(target: Path) -> None:
    """Start the pre-commit hook. Do not replace hooks that are already in use."""
    root = git_root(target)
    if root is None:
        stop(f"ERROR: {target} is not in a Git repository.")
    if hook_is_active(root):
        print(f"Git hook: active ({HOOKS_DIR}/pre-commit)")
        return
    hook = root / HOOKS_DIR / "pre-commit"
    if not hook.exists():
        stop(f"ERROR: {hook} is missing. Copy the template first.")
    conflicts = hook_conflicts(root)
    if conflicts:
        lines = "\n".join(f"- {conflict}" for conflict in conflicts)
        stop(f"INCOMPLETE: the Git hook is not active.\n{lines}", 4)
    hook.chmod(0o755)
    git(root, "config", "--local", "core.hooksPath", HOOKS_DIR)
    if not hook_is_active(root):
        stop(
            "INCOMPLETE: the Git hook is not active. "
            f"Run: git -C {root} config core.hooksPath {HOOKS_DIR}",
            4,
        )
    print(f"Git hook: active ({HOOKS_DIR}/pre-commit)")


def install_global_tools(uv: str) -> None:
    tool_bin = Path(run(uv, "tool", "dir", "--bin"))
    for tool in GLOBAL_TOOLS:
        if not (tool_bin / tool).exists():
            run(uv, "tool", "install", tool)
        print(f"Global tool: {run(str(tool_bin / tool), '--version')}")


def write_if_missing(path: Path, content: str) -> None:
    if path.exists():
        print(f"Kept: {path.name} (already present)")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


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
    signs = python_signs(target)
    if signs and not progress.exists():
        stop(
            f"DECISION: {target} already contains Python files: {', '.join(signs)}\n"
            "Nothing changed. Use the procedure for existing projects.",
            3,
        )
    if workspace := parent_workspace(target):
        stop(
            f"DECISION: {target} is a member of the uv workspace {workspace}\n"
            "Nothing changed. Use the procedure for nested projects.",
            3,
        )
    root = git_root(target)
    parents = []
    if root and root != target:
        parents.append(f"- Git repository: {root}")
    if parent := parent_project(target):
        parents.append(f"- Python project: {parent}")
    if parents and not args.nested:
        details = "\n".join(parents)
        stop(
            f"DECISION: {target} is inside:\n{details}\n"
            "Nothing changed. If the user accepts a project at this location, "
            "use --nested. The script then adds no Git hook.",
            3,
        )

    install_global_tools(uv)
    target.mkdir(parents=True, exist_ok=True)
    progress.touch()
    if not (target / "pyproject.toml").exists():
        command = [uv, "init", "--no-workspace", "--lib" if args.lib else "--package"]
        command += ["--name", args.name] if args.name else []
        command += ["--python", args.python] if args.python else []
        run(*command, str(target))
    hook = target / HOOKS_DIR / "pre-commit"
    if not parents and not hook.exists():
        write_if_missing(hook, (TEMPLATES / "pre-commit").read_text())
        hook.chmod(0o755)

    pyproject = target / "pyproject.toml"
    if "[tool.ruff" not in pyproject.read_text():
        with pyproject.open("a") as file:
            file.write(TOOL_CONFIG)
    add_ignored_files(target / ".gitignore")
    write_if_missing(target / "CLAUDE.md", (TEMPLATES / "CLAUDE.md").read_text())

    module = next(path.parent for path in (target / "src").glob("*/__init__.py"))
    if not any((target / "tests").glob("**/test_*.py")):
        is_app = "def main(" in (module / "__init__.py").read_text()
        name = "test_main.py" if is_app else "test_hello.py"
        content = (APP_TEST if is_app else LIB_TEST).format(module=module.name)
        write_if_missing(target / "tests" / name, content)
    run(uv, "add", "--dev", *DEV_PACKAGES, cwd=target)

    # The hook is also the final test of the new project.
    run("sh", str(TEMPLATES / "pre-commit"), cwd=target)
    progress.unlink()
    print(f"Project: {target} (package: src/{module.name})")
    print("Checks: ruff, ty, and pytest pass")
    print("\nObey these rules in this project (from CLAUDE.md):\n")
    print((target / "CLAUDE.md").read_text().strip())
    print()
    if parents:
        print("Git hook: not added, because the project is nested")
    else:
        activate(target)


def dependency_name(requirement: str) -> str:
    match = re.match(r"[A-Za-z0-9._-]+", requirement)
    return re.sub(r"[-_.]+", "-", match.group()).lower() if match else ""


def dependency_names(requirements: list[Any]) -> set[str]:
    return {dependency_name(item) for item in requirements if isinstance(item, str)}


def group_names(groups: dict[str, Any], name: str, seen: frozenset[str]) -> set[str]:
    """Return the packages of a dependency group and of the groups that it includes."""
    if name in seen:
        return set()
    items = groups.get(name, [])
    packages = dependency_names(items)
    for item in items:
        if isinstance(item, dict) and "include-group" in item:
            packages |= group_names(groups, item["include-group"], seen | {name})
    return packages


def inspect(target: Path) -> None:
    """Print the differences from the standard setup. Change nothing."""
    if not target.is_dir():
        stop(f"ERROR: {target} is not a directory.")
    pyproject = target / "pyproject.toml"
    data = read_toml(pyproject) if pyproject.is_file() else {}
    project = data.get("project", {})
    groups = data.get("dependency-groups", {})
    dev = group_names(groups, "dev", frozenset())
    everywhere = dependency_names(project.get("dependencies", []))
    for group in (*groups.values(), *project.get("optional-dependencies", {}).values()):
        everywhere |= dependency_names(group)
    tool = data.get("tool", {})
    lint = tool.get("ruff", {}).get("lint", {})
    rules = {*lint.get("select", []), *lint.get("extend-select", [])}
    ignored = {*lint.get("ignore", []), *lint.get("extend-ignore", [])}
    ty_rules = tool.get("ty", {}).get("rules", {})
    root = git_root(target)
    checks = {
        "pyproject.toml": pyproject.is_file(),
        "uv.lock": (target / "uv.lock").is_file(),
        "pytest in the dev group": "pytest" in dev,
        "pytest-cov in the dev group": "pytest-cov" in dev,
        "ruff and ty not in the project": everywhere.isdisjoint(GLOBAL_TOOLS),
        "ruff ANN rules": bool(rules & {"ALL", "ANN"}) and "ANN" not in ignored,
        "ty missing-type-argument rule": ty_rules.get("missing-type-argument")
        == "error",
        "tests directory": (target / "tests").is_dir(),
        "CLAUDE.md": (target / "CLAUDE.md").is_file(),
        "Git hook active": root is not None and hook_is_active(root),
    }
    print(f"Project: {target}")
    print(f"Git root: {root or 'none'}")
    print(f"Parent Python project: {parent_project(target) or 'none'}")
    print(f"Python files: {', '.join(python_signs(target)) or 'none'}")
    for name, present in checks.items():
        print(f"{'OK      ' if present else 'MISSING '} {name}")
    for conflict in hook_conflicts(root) if root else []:
        print(f"CONFLICT {conflict}")
    for name in RULE_FILES:
        if (target / name).is_file():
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
