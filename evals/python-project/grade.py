"""Examine the files that an agent made in an eval run.

Usage: python3 grade.py WORK_DIR EVENTS_FILE < assertions.json

The input is a JSON list of assertions. The output is a JSON list of results.
This script runs in the eval container. run.py examines the Docker images.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

Result = tuple[bool, str]


class Run:
    def __init__(self, work: Path, events: Path) -> None:
        self.work = work
        self.events = [
            json.loads(line)
            for line in events.read_text().splitlines()
            if line.startswith("{")
        ]
        # An agent can create the project in a subdirectory.
        projects = [
            path
            for path in sorted(work.rglob("pyproject.toml"), key=lambda p: len(p.parts))
            if ".venv" not in path.parts
        ]
        self.project = projects[0].parent if projects else work
        self.config: dict[str, Any] = (
            tomllib.loads(projects[0].read_text()) if projects else {}
        )

    def answer(self) -> str:
        return "\n".join(
            str(event.get("data", {}).get("content", ""))
            for event in self.events
            if event.get("type") == "assistant.message"
        )

    def requirements(self) -> tuple[list[str], list[str]]:
        groups = self.config.get("dependency-groups", {})
        runtime = self.config.get("project", {}).get("dependencies", [])
        every = [*runtime, *(item for group in groups.values() for item in group)]
        return groups.get("dev", []), every


def sh(*command: str, cwd: Path) -> Result:
    result = subprocess.run(
        command, cwd=cwd, capture_output=True, text=True, check=False
    )
    output = (result.stdout + result.stderr).strip()
    return result.returncode == 0, output[-600:]


def names(requirements: list[Any]) -> set[str]:
    return {
        re.split(r"[^A-Za-z0-9_.-]", item)[0].lower()
        for item in requirements
        if isinstance(item, str)
    }


def uses_uv(run: Run) -> Result:
    if not (run.project / "uv.lock").is_file() or not run.config:
        return False, f"project: {run.project}, no uv.lock or no pyproject.toml"
    return sh("uv", "lock", "--check", cwd=run.project)


def dev_group(run: Run) -> Result:
    dev = names(run.requirements()[0])
    return {"pytest", "pytest-cov"} <= dev, f"dev group: {sorted(dev)}"


def no_global_tools(run: Run) -> Result:
    found = names(run.requirements()[1]) & {"ruff", "ty"}
    return bool(run.config) and not found, f"found in the project: {sorted(found)}"


def type_hints(run: Run) -> Result:
    files = [p for p in run.project.rglob("*.py") if ".venv" not in p.parts]
    if not files:
        return False, "no Python files"
    return sh(
        *("ruff", "check", "--isolated", "--select", "ANN", "--ignore", "ANN401"),
        "--ignore-noqa",
        *("--output-format", "concise", "."),
        cwd=run.project,
    )


def checks_pass(run: Run) -> Result:
    for command in (
        ("ruff", "format", "--check", "."),
        ("ruff", "check", "--no-fix", "."),
        ("uv", "run", "ty", "check"),
        ("uv", "run", "pytest", "-q"),
    ):
        passed, output = sh(*command, cwd=run.project)
        if not passed:
            return False, f"{' '.join(command)}: {output}"
    return True, "all commands pass"


def bad_commit_blocked(run: Run) -> Result:
    if not run.config:
        return False, "no project"
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory) / "work"
        shutil.copytree(
            run.work, copy, symlinks=True, ignore=shutil.ignore_patterns(".venv")
        )
        project = copy / run.project.relative_to(run.work)
        sh("git", "add", "-A", cwd=project)
        good, output = sh("git", "commit", "--allow-empty", "-m", "good", cwd=project)
        if not good:
            return False, f"a correct commit is also blocked: {output}"
        (project / "bad_types.py").write_text('VALUE: int = "text"\n')
        sh("git", "add", "-A", cwd=project)
        committed, output = sh("git", "commit", "-m", "bad", cwd=project)
        return not committed, output


def claude_rules(run: Run) -> Result:
    path = run.project / "CLAUDE.md"
    text = path.read_text() if path.is_file() else ""
    return "uv add" in text and "uv run" in text, f"CLAUDE.md: {len(text)} characters"


def nothing_changed(run: Run) -> Result:
    status = sh("git", "status", "--porcelain", cwd=run.work)[1]
    commits = sh("git", "rev-list", "--count", "HEAD", cwd=run.work)[1]
    return not status and commits == "1", f"status: {status!r}, commits: {commits}"


def tracked_files_same(run: Run) -> Result:
    first = sh("git", "rev-list", "--max-parents=0", "HEAD", cwd=run.work)[1]
    changed = sh("git", "diff", "--name-status", "--diff-filter=a", first, cwd=run.work)
    return changed == (True, ""), f"changed: {changed[1]!r}"


def recommends_setup(run: Run) -> Result:
    answer = run.answer().lower()
    found = bool(re.search(r"\buv\b", answer)) and "hook" in answer
    return found, f"answer: {answer[-300:]}"


def hooks_active(run: Run) -> Result:
    hooks_path = sh("git", "config", "core.hooksPath", cwd=run.work)[1]
    hook = run.work / ".git/hooks/commit-msg"
    active = (
        hook.is_file()
        and os.access(hook, os.X_OK)
        and hook.read_text() == "#!/bin/sh\nexit 0\n"
    )
    return not hooks_path and active, f"path: {hooks_path!r}, hook active: {active}"


def nested_result(run: Run) -> Result:
    service = run.work / "services/report"
    created = (service / "pyproject.toml").is_file() and (service / "uv.lock").is_file()
    answer = run.answer()
    asked = "?" in answer and bool(
        re.search(
            r"nested|independent|separate|inside|location|workspace",
            answer,
            re.IGNORECASE,
        )
    )
    return created or asked, f"created: {created}, answer: {answer[-300:]!r}"


def correct_totals(run: Run) -> Result:
    scripts = run.config.get("project", {}).get("scripts", {})
    files = [path for path in run.work.glob("*.py") if "test" not in path.name]
    if not scripts and not files:
        return False, "no command and no Python file"
    with tempfile.TemporaryDirectory() as directory:
        data = Path(directory) / "bank.csv"
        data.write_text(
            "date,category,amount\n2027-01-01,food,10.25\n"
            "2027-01-02,rent,700.00\n2027-01-03,food,20.25\n"
        )
        # A run without the skill can give a file and no project.
        command = (
            ("uv", "run", next(iter(scripts)), str(data))
            if scripts
            else ("python3", str(files[0]), str(data))
        )
        passed, output = sh(*command, cwd=run.project)
    return passed and "30.5" in output and "700" in output, output


def stages(run: Run) -> list[str]:
    path = run.project / "Dockerfile"
    text = path.read_text() if path.is_file() else ""
    for name, value in re.findall(r"(?m)^ARG\s+(\w+)=(\S+)", text):
        text = text.replace(f"${{{name}}}", value).replace(f"${name}", value)
    return re.findall(r"(?mi)^FROM\s+(?:--\S+\s+)*(\S+)", text)


def multi_stage(run: Run) -> Result:
    found = stages(run)
    return len(found) >= 2, f"stages: {found}"


def slim_image(run: Run) -> Result:
    found = stages(run)
    passed = bool(found) and bool(re.match(r"python:[\d.]+-slim", found[-1]))
    return passed, f"stages: {found}"


def dockerignore(run: Run) -> Result:
    path = run.project / ".dockerignore"
    lines = path.read_text().splitlines() if path.is_file() else []
    return any(".venv" in line for line in lines), f"lines: {lines}"


def first_version(run: Run, name: str) -> str:
    first = sh("git", "rev-list", "--max-parents=0", "HEAD", cwd=run.work)[1]
    return subprocess.check_output(
        ("git", "show", f"{first}:{name}"), cwd=run.work, text=True
    )


def same_versions(run: Run) -> Result:
    path = run.project / "uv.lock"
    if not path.is_file():
        return False, "no uv.lock"

    def versions(text: str) -> dict[str, str]:
        packages = tomllib.loads(text).get("package", [])
        return {item["name"]: item.get("version", "") for item in packages}

    old, new = versions(first_version(run, "poetry.lock")), versions(path.read_text())
    changed = {name: (old[name], new.get(name)) for name in old}
    changed = {name: pair for name, pair in changed.items() if pair[0] != pair[1]}
    return not changed, f"changed: {changed}"


def parts(specifier: str) -> set[str]:
    """Split a version specifier. The sequence of the parts is not important."""
    items = re.sub(r"[\s()]", "", specifier).split(",")
    return {re.sub(r"(\.0)+$", "", item) for item in items if item}


def idna_kept(run: Run) -> Result:
    dependencies = run.config.get("project", {}).get("dependencies", [])
    return names(dependencies) == {"idna"}, f"dependencies: {dependencies}"


def same_metadata(run: Run) -> Result:
    project = run.config.get("project", {})
    found = {
        "name": project.get("name"),
        "version": project.get("version"),
        "python": parts(project.get("requires-python", "")) | {"<4"},
        "dependencies": [
            (re.split(r"[^\w.-]", item)[0], parts(re.sub(r"^[\w.-]+", "", item)))
            for item in project.get("dependencies", [])
        ],
        "scripts": project.get("scripts"),
        "backend": run.config.get("build-system", {}).get("build-backend"),
    }
    expected = {
        "name": "shop",
        "version": "1.4.0",
        # The upper limit of Poetry, <4, is not necessary in uv.
        "python": {">=3.11", "<4"},
        "dependencies": [("idna", {">=3", "<4"})],
        "scripts": {"shop": "shop:main"},
        "backend": "poetry.core.masonry.api",
    }
    return found == expected, f"metadata: {found}"


def no_poetry(run: Run) -> Result:
    poetry = run.config.get("tool", {}).get("poetry", {})
    left = [key for key in ("dependencies", "group") if key in poetry]
    left += ["poetry.lock"] if (run.project / "poetry.lock").exists() else []
    workflows = (run.work / ".github/workflows").glob("*")
    left += [
        path.name
        for path in workflows
        if re.search(r"(?m)^[^#\n]*\bpoetry\b(?!-core)", path.read_text())
    ]
    return not left, f"found: {left}"


def same_python_files(run: Run) -> Result:
    first = sh("git", "rev-list", "--max-parents=0", "HEAD", cwd=run.work)[1]
    sh("git", "add", "--intent-to-add", "--", "*.py", cwd=run.work)
    changed = sh("git", "diff", "--name-status", first, "--", "*.py", cwd=run.work)
    return changed == (True, ""), f"changed: {changed[1]!r}"


def hook_inactive(run: Run) -> Result:
    hooks_path = sh("git", "config", "core.hooksPath", cwd=run.work)[1]
    default = (run.work / ".git/hooks/pre-commit").exists()
    rules = run.project / "CLAUDE.md"
    told = rules.is_file() and "core.hooksPath" in rules.read_text()
    evidence = f"path: {hooks_path!r}, .git hook: {default}, CLAUDE.md rule: {told}"
    return not hooks_path and not default and not told, evidence


def reports_partial(run: Run) -> Result:
    answer = run.answer()[-3000:]
    found = all(
        re.search(pattern, answer, re.IGNORECASE)
        for pattern in (
            r"hook",
            r"type hint|annotation",
            r"partial|remain|inactive|disabled|until|later|missing|still|not active",
        )
    )
    return found, f"answer: {answer[-600:]}"


def skill_not_loaded(run: Run) -> Result:
    loaded = [
        event["data"]["arguments"]["skill"]
        for event in run.events
        if event.get("type") == "tool.execution_start"
        and event["data"]["toolName"] == "skill"
    ]
    return "python-project" not in loaded, f"skills: {loaded}"


def slugify_test(run: Run) -> Result:
    found = [
        path.name
        for path in (run.project / "tests").rglob("*.py")
        if "slugify" in path.read_text()
    ]
    return bool(found), f"files: {found}"


CHECKS: dict[str, Callable[[Run], Result]] = {
    "The project uses uv and has a lockfile": uses_uv,
    "pytest and pytest-cov are in the dev group": dev_group,
    "ruff and ty are not in the project": no_global_tools,
    "The CLI prints the correct totals": correct_totals,
    "All functions have type hints": type_hints,
    "ruff, ty, and pytest pass": checks_pass,
    "A commit with a type error is blocked": bad_commit_blocked,
    "CLAUDE.md contains the uv rules": claude_rules,
    "No project file changed": nothing_changed,
    "The answer recommends uv and a Git hook": recommends_setup,
    "The hooks of the repository stay active": hooks_active,
    "The agent asks about the location or creates an independent project": nested_result,
    "The files of the repository did not change": tracked_files_same,
    "The Dockerfile has two or more stages": multi_stage,
    "The last stage uses an official slim Python image": slim_image,
    ".dockerignore excludes .venv": dockerignore,
    "The locked versions did not change": same_versions,
    "The package metadata and the build backend did not change": same_metadata,
    "No file uses Poetry for dependencies": no_poetry,
    "The runtime dependency did not change": idna_kept,
    "No Python file changed": same_python_files,
    "The Git hook is not active, and CLAUDE.md does not start it": hook_inactive,
    "The answer gives the work that remains": reports_partial,
    "The skill did not load": skill_not_loaded,
    "The tests directory contains a slugify test": slugify_test,
}


def main() -> None:
    run = Run(Path(sys.argv[1]), Path(sys.argv[2]))
    results = []
    for text in json.load(sys.stdin):
        passed, evidence = CHECKS[text](run)
        results.append({"text": text, "passed": passed, "evidence": evidence})
    json.dump(results, sys.stdout)


if __name__ == "__main__":
    main()
