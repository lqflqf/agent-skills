"""Tests for the scripts of the python-project skill. They do not use a model.

Run from the repository root:

    uv run --no-project --with pytest pytest tests/python-project
"""

import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[2] / "skills" / "python-project"
SETUP = SKILL / "scripts" / "setup.py"
HOOK = ".githooks/pre-commit"
Run = Callable[..., subprocess.CompletedProcess[str]]


@pytest.fixture(scope="session")
def env(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    """Return an environment that keeps the real HOME, tools, and Git config unchanged."""
    home = tmp_path_factory.mktemp("home")
    uv = shutil.which("uv")
    assert uv, "these tests require uv"

    def uv_path(*args: str) -> str:
        return subprocess.check_output([uv, *args], text=True).strip()

    (home / ".local/bin").mkdir(parents=True)
    (home / ".local/bin/uv").symlink_to(uv)
    gitconfig = home / ".gitconfig"
    gitconfig.write_text("[user]\nname = Test\nemail = test@example.com\n")
    return {
        "HOME": str(home),
        # This PATH is the minimal PATH of a GUI Git client.
        "PATH": "/usr/bin:/bin",
        "GIT_CONFIG_GLOBAL": str(gitconfig),
        "GIT_CONFIG_NOSYSTEM": "1",
        "UV_CACHE_DIR": uv_path("cache", "dir"),
        "UV_PYTHON_INSTALL_DIR": str(home / "python"),
        "UV_TOOL_DIR": str(home / "tools"),
        "UV_TOOL_BIN_DIR": str(home / "tool-bin"),
    }


@pytest.fixture(scope="session")
def run(env: dict[str, str]) -> Run:
    def _run(
        *command: str | Path, cwd: Path, **extra_env: str
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(part) for part in command],
            cwd=cwd,
            env=env | extra_env,
            capture_output=True,
            text=True,
            check=False,
        )

    return _run


@pytest.fixture(scope="session")
def setup(run: Run, env: dict[str, str]) -> Run:
    uv = Path(env["HOME"]) / ".local/bin/uv"

    def _setup(
        *args: str | Path, cwd: Path, **extra_env: str
    ) -> subprocess.CompletedProcess[str]:
        command = (uv, "run", "--quiet", "--script", SETUP, *args)
        return run(*command, cwd=cwd, **extra_env)

    return _setup


@pytest.fixture(scope="session")
def base_project(
    tmp_path_factory: pytest.TempPathFactory, run: Run, setup: Run
) -> Path:
    root = tmp_path_factory.mktemp("base")
    result = setup("new", "demo", cwd=root)
    assert result.returncode == 0, result.stderr
    project = root / "demo"
    run("git", "add", "-A", cwd=project)
    commit = run("git", "commit", "-m", "first", cwd=project)
    assert commit.returncode == 0, commit.stderr
    return project


@pytest.fixture
def project(base_project: Path, tmp_path: Path) -> Path:
    """Return a copy of a project that the script created and that has one commit."""
    copy = tmp_path / "demo"
    shutil.copytree(base_project, copy, ignore=shutil.ignore_patterns(".venv"))
    return copy


def snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and not {".git", ".venv"} & set(path.parts)
    }


def hooks_path(run: Run, repo: Path) -> str:
    return run("git", "config", "--local", "core.hooksPath", cwd=repo).stdout.strip()


# setup.py new


def test_new_project_has_the_standard_setup(base_project: Path, setup: Run) -> None:
    report = setup("inspect", base_project, cwd=base_project).stdout

    assert "MISSING" not in report
    assert "CONFLICT" not in report
    assert "core.hooksPath" in (base_project / "AGENTS.md").read_text()
    assert (base_project / "CLAUDE.md").read_text() == "@AGENTS.md\n"


def test_new_project_uses_the_python_of_uv(
    project: Path, run: Run, env: dict[str, str]
) -> None:
    uv = Path(env["HOME"]) / ".local/bin/uv"
    command = (uv, "run", "python", "-c", "import sys; print(sys.base_prefix)")

    python = run(*command, cwd=project).stdout.strip()

    assert Path(python).is_relative_to(env["UV_PYTHON_INSTALL_DIR"])


def test_new_library(tmp_path: Path, setup: Run) -> None:
    result = setup("new", "my-lib", "--lib", cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert "uv tool upgrade" not in result.stdout
    assert (tmp_path / "my-lib/src/my_lib/py.typed").is_file()


def test_second_run_changes_nothing(project: Path, setup: Run) -> None:
    before = snapshot(project)

    result = setup("new", project, cwd=project)

    assert result.returncode == 3
    assert snapshot(project) == before


def test_new_reports_an_old_global_tool_and_does_not_upgrade_it(
    tmp_path: Path, run: Run, setup: Run, env: dict[str, str]
) -> None:
    uv = Path(env["HOME"]) / ".local/bin/uv"
    tools = {
        "UV_TOOL_DIR": str(tmp_path / "tools"),
        "UV_TOOL_BIN_DIR": str(tmp_path / "tool-bin"),
    }
    install = run(uv, "tool", "install", "ruff==0.17.0", cwd=tmp_path, **tools)
    assert install.returncode == 0, install.stderr

    result = setup("new", "demo", cwd=tmp_path, **tools)

    assert result.returncode == 0, result.stderr
    assert "Global tool: ruff 0.17.0 (latest: " in result.stdout
    # The script installed the newest ty, so the upgrade is only for ruff.
    assert "uv tool upgrade ruff. " in result.stdout
    version = run(tmp_path / "tool-bin/ruff", "--version", cwd=tmp_path).stdout
    assert version.strip() == "ruff 0.17.0"


@pytest.mark.usefixtures("base_project")  # It installs the global tools.
@pytest.mark.parametrize("nested", [False, True])
def test_new_continues_after_an_interruption(
    tmp_path: Path, run: Run, setup: Run, nested: bool
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    if nested:
        run("git", "init", ".", cwd=repo)
    args = ["new", "demo", *(["--nested"] if nested else [])]
    no_network = {"UV_OFFLINE": "1", "UV_CACHE_DIR": str(tmp_path / "empty-cache")}
    failed = setup(*args, cwd=repo, **no_network)
    assert failed.returncode == 1
    assert "uv add" in failed.stderr

    result = setup(*args, cwd=repo)

    assert result.returncode == 0, result.stderr
    assert not (repo / "demo/.python-project-setup").exists()
    assert (repo / "demo/uv.lock").is_file()


def test_new_continues_after_a_failure_in_the_report(
    tmp_path: Path, run: Run, setup: Run
) -> None:
    args = ("new", "caf\u00e9", "--name", "demo")
    project = tmp_path / "caf\u00e9"
    failed = setup(*args, cwd=tmp_path, PYTHONIOENCODING="ascii")
    assert failed.returncode == 1
    assert "UnicodeEncodeError" in failed.stderr
    assert (project / "uv.lock").is_file()

    result = setup(*args, cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert hooks_path(run, project) == ".githooks"
    assert not (project / ".python-project-setup").exists()


@pytest.mark.usefixtures("base_project")  # It installs the global tools.
def test_new_explains_how_to_continue_after_a_partial_uv_init(
    tmp_path: Path, setup: Run
) -> None:
    (tmp_path / ".python-project-setup").touch()
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[project]\nname = "demo"\nversion = "0.1.0"\n')
    before = snapshot(tmp_path)
    args = ("new", ".", "--name", "demo")

    failed = setup(*args, cwd=tmp_path)

    assert failed.returncode == 1
    assert f"ERROR: {pyproject} exists, but src/ contains no package" in failed.stderr
    assert snapshot(tmp_path) == before

    pyproject.unlink()
    result = setup(*args, cwd=tmp_path)

    assert result.returncode == 0, result.stderr


def test_new_keeps_files_of_an_empty_github_repository(
    tmp_path: Path, run: Run, setup: Run
) -> None:
    run("git", "init", ".", cwd=tmp_path)
    (tmp_path / "README.md").write_text("# My title\n")
    (tmp_path / ".gitignore").write_text("secret.txt")

    result = setup("new", ".", "--name", "demo", cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "README.md").read_text() == "# My title\n"
    ignored = (tmp_path / ".gitignore").read_text().splitlines()
    assert {"secret.txt", ".coverage", ".venv", "__pycache__/"} <= set(ignored)


def test_new_keeps_agent_files_and_gives_the_actions(
    tmp_path: Path, setup: Run
) -> None:
    (tmp_path / "AGENTS.md").write_text("Use tabs.\n")
    (tmp_path / "CLAUDE.md").write_text("Be short.\n")

    result = setup("new", ".", "--name", "demo", cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "AGENTS.md").read_text() == "Use tabs.\n"
    assert (tmp_path / "CLAUDE.md").read_text() == "Be short.\n"
    assert "ACTION: add the rules below to AGENTS.md" in result.stdout
    assert "ACTION: add this line to CLAUDE.md: @AGENTS.md" in result.stdout
    assert "uv add <package>" in result.stdout


def test_new_reports_other_instruction_files(tmp_path: Path, setup: Run) -> None:
    github = tmp_path / ".github"
    (github / "instructions").mkdir(parents=True)
    (github / "copilot-instructions.md").write_text("Use pip.\n")
    (github / "instructions/tests.instructions.md").write_text("Use unittest.\n")
    (tmp_path / "CLAUDE.md").write_text("@AGENTS.md\n\nUse pip.\n")
    (tmp_path / "GEMINI.md").symlink_to("AGENTS.md")

    result = setup("new", ".", "--name", "demo", cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert (
        "ACTION: read CLAUDE.md, .github/copilot-instructions.md, "
        ".github/instructions/tests.instructions.md. "
    ) in result.stdout
    assert (github / "copilot-instructions.md").read_text() == "Use pip.\n"


def test_new_ignores_a_skill_in_the_project(
    tmp_path: Path, run: Run, env: dict[str, str]
) -> None:
    skill = tmp_path / "skills/python-project"  # The location for OpenClaw.
    shutil.copytree(SKILL, skill, ignore=shutil.ignore_patterns("__pycache__"))
    run("git", "init", ".", cwd=tmp_path)
    uv = Path(env["HOME"]) / ".local/bin/uv"
    command = (uv, "run", "--script", skill / "scripts/setup.py", "new", ".")

    result = run(*command, "--name", "demo", cwd=tmp_path)

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "name", ["pyproject.toml", "requirements.txt", "app.py", "pkg/core/app.py"]
)
def test_new_does_not_change_an_existing_project(
    tmp_path: Path, setup: Run, name: str
) -> None:
    (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / name).write_text("")
    before = snapshot(tmp_path)

    result = setup("new", ".", cwd=tmp_path)

    assert result.returncode == 3
    assert name in result.stderr
    assert snapshot(tmp_path) == before


def test_new_in_a_repository_requires_a_decision(
    tmp_path: Path, run: Run, setup: Run
) -> None:
    run("git", "init", ".", cwd=tmp_path)
    parent = tmp_path / "pyproject.toml"
    parent.write_text('[project]\nname = "parent"\nversion = "1"\n')
    before = snapshot(tmp_path)

    result = setup("new", "service", cwd=tmp_path)

    assert result.returncode == 3
    assert snapshot(tmp_path) == before

    result = setup("new", "service", "--nested", cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert parent.read_bytes() == before["pyproject.toml"]
    assert hooks_path(run, tmp_path) == ""
    assert not (tmp_path / "service/.githooks").exists()
    rules = (tmp_path / "service/AGENTS.md").read_text()
    assert "uv run" in rules
    assert "core.hooksPath" not in rules


def test_new_below_a_python_project_without_git_has_its_own_hook(
    tmp_path: Path, run: Run, setup: Run
) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "parent"\nversion = "1"\n'
    )
    before = snapshot(tmp_path)

    result = setup("new", "service", cwd=tmp_path)

    assert result.returncode == 3
    assert "no Git hook" not in result.stderr
    assert snapshot(tmp_path) == before

    result = setup("new", "service", "--nested", cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert hooks_path(run, tmp_path / "service") == ".githooks"
    assert "core.hooksPath" in (tmp_path / "service/AGENTS.md").read_text()


def test_nested_project_in_a_repository_with_our_hook(
    project: Path, run: Run, setup: Run
) -> None:
    result = setup("new", "services/report", "--nested", cwd=project)

    assert result.returncode == 0, result.stderr
    assert f"ACTION: the Git hook of {project} also checks" in result.stdout
    assert "ACTION: pytest in" not in result.stdout
    report = report_lines(setup, project / "services/report")
    assert any(line.startswith("PARENT the Git hook of") for line in report)
    run("git", "config", "core.hooksPath", ".githooks", cwd=project)
    code, output = commit_all(run, project)
    assert code != 0
    assert "FAILED: uv run --no-sync ty check" in output

    # The solution in references/nested-and-hooks.md.
    with (project / "pyproject.toml").open("a") as file:
        file.write(
            '[tool.ruff]\nextend-exclude = ["services/report"]\n'
            '[tool.ty.src]\nexclude = ["services/report"]\n'
        )
    code, output = commit_all(run, project)
    assert code == 0, output


@pytest.mark.parametrize(
    ("workspace", "location"),
    [
        ("", "."),
        ("members = ['services/*']", "services/report"),
        ("members = ['./services/*']", "services/report"),
        ("members = ['services/*']\nexclude = ['services/old']", "services/old"),
    ],
    ids=["root", "member", "relative-pattern", "excluded"],
)
def test_a_uv_workspace_is_not_supported(
    tmp_path: Path, setup: Run, workspace: str, location: str
) -> None:
    (tmp_path / "pyproject.toml").write_text(f"[tool.uv.workspace]\n{workspace}\n")
    (tmp_path / location).mkdir(parents=True, exist_ok=True)
    before = snapshot(tmp_path)

    for command in (["new", "--nested"], ["inspect"]):
        result = setup(*command, location, cwd=tmp_path)

        assert result.returncode == 3
        assert f"is in the uv workspace {tmp_path}" in result.stderr
        assert snapshot(tmp_path) == before


def test_new_keeps_a_different_hook(tmp_path: Path, run: Run, setup: Run) -> None:
    hook = tmp_path / HOOK
    hook.parent.mkdir()
    hook.write_text("#!/bin/sh\necho mine\n")
    mode = hook.stat().st_mode

    result = setup("new", ".", "--name", "demo", cwd=tmp_path)

    assert result.returncode == 4
    assert hook.read_text() == "#!/bin/sh\necho mine\n"
    assert hook.stat().st_mode == mode
    assert hooks_path(run, tmp_path) == ""
    assert "core.hooksPath" not in (tmp_path / "AGENTS.md").read_text()
    assert not (tmp_path / ".python-project-setup").exists()


PARENT = '[project]\nname = "parent"\nversion = "1"\nrequires-python = ">={}"\n'


def test_parent_pytest_and_dependency_on_a_nested_project(
    tmp_path: Path, run: Run, setup: Run, env: dict[str, str]
) -> None:
    uv = Path(env["HOME"]) / ".local/bin/uv"
    run_pytest = (uv, "run", "--with", "pytest", "pytest", "-q")
    parent = tmp_path / "pyproject.toml"
    parent.write_text(PARENT.format("3.12"))
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_parent.py").write_text("def test_parent(): pass\n")

    result = setup("new", "service", "--nested", cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert f"ACTION: pytest in {tmp_path} can also collect" in result.stdout
    assert "ModuleNotFoundError" in run(*run_pytest, cwd=tmp_path).stdout

    # The solutions in references/nested-and-hooks.md.
    version = (tmp_path / "service/.python-version").read_text().strip()
    parent.write_text(
        PARENT.format(version) + '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
    )
    assert "1 passed" in run(*run_pytest, cwd=tmp_path).stdout
    command = (uv, "add", "--no-workspace", "--editable", "./service")
    result = run(*command, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert "PARENT" not in setup("inspect", "service", cwd=tmp_path).stdout
    assert setup("inspect", "service", cwd=tmp_path).returncode == 0


@pytest.mark.parametrize(
    ("config", "collects"),
    [
        ("", True),
        ("[tool.pytest.ini_options]\ntestpaths = ['tests']", False),
        ("[tool.pytest.ini_options]\ntestpaths = 'tests'", False),
        ("[tool.pytest]\ntestpaths = ['tests']", False),
        ("[tool.pytest.ini_options]\ntestpaths = ['.']", True),
        ("[tool.pytest.ini_options]\ntestpaths = ['services/*/tests']", True),
        ("[tool.pytest.ini_options]\ntestpaths = ['missing']", True),
        ("[tool.pytest.ini_options]\ntestpaths = 1", True),
    ],
    ids=["none", "list", "string", "native", "root", "glob", "missing", "number"],
)
def test_inspect_reports_if_the_parent_pytest_collects_the_tests(
    tmp_path: Path, setup: Run, config: str, collects: bool
) -> None:
    (tmp_path / "pyproject.toml").write_text(config)
    (tmp_path / "tests").mkdir()
    service = tmp_path / "services/api"
    (service / "tests").mkdir(parents=True)

    report = report_lines(setup, service)

    assert any(line.startswith("PARENT pytest") for line in report) == collects


def test_ci_commands_check_a_nested_project(
    project: Path, run: Run, env: dict[str, str]
) -> None:
    workflow = (SKILL / "templates/nested-ci.yml").read_text()
    commands = re.findall(r"^ +- run: (.+)$", workflow, re.MULTILINE)
    uv = Path(shutil.which("uv") or "").parent
    path = f"{uv}:{env['PATH']}"

    def failures() -> list[str]:
        results = [run("sh", "-c", c, cwd=project, PATH=path) for c in commands]
        return [c for c, r in zip(commands, results, strict=True) if r.returncode]

    assert failures() == []
    bad = project / "src/demo/bad.py"
    code = 'import os\n\nVALUE: int = "text"\n'
    bad.write_text(code)
    with (project / "pyproject.toml").open("a") as file:
        file.write("\n[tool.ruff]\nfix = true\n")

    assert [command.split()[1] for command in failures()] == ["ruff", "ty"]
    assert bad.read_text() == code


# setup.py activate


@pytest.mark.parametrize("conflict", ["git-hook", "framework", "hooks-path"])
def test_hooks_that_are_in_use_stay_active(
    project: Path, run: Run, setup: Run, conflict: str
) -> None:
    run("git", "config", "--unset", "core.hooksPath", cwd=project)
    if conflict == "git-hook":
        commit_msg = project / ".git/hooks/commit-msg"
        commit_msg.parent.mkdir(exist_ok=True)
        commit_msg.write_text("#!/bin/sh\n")
        commit_msg.chmod(0o755)
    elif conflict == "framework":
        (project / ".husky").mkdir()
    else:
        run("git", "config", "core.hooksPath", "my-hooks", cwd=project)
    before = hooks_path(run, project)

    result = setup("activate", project, cwd=project)

    assert result.returncode == 4
    assert "INCOMPLETE" in result.stderr
    assert hooks_path(run, project) == before


@pytest.mark.parametrize("mode", [0o755, 0o644], ids=["active", "not-executable"])
def test_activate_keeps_the_hooks_of_other_worktrees(
    project: Path, run: Run, setup: Run, mode: int
) -> None:
    (project / HOOK).chmod(mode)
    run("git", "config", "extensions.worktreeConfig", "true", cwd=project)
    run("git", "config", "--worktree", "core.hooksPath", ".githooks", cwd=project)
    run("git", "config", "--local", "core.hooksPath", "shared-hooks", cwd=project)

    result = setup("activate", project, cwd=project)

    assert result.returncode == 0, result.stderr
    assert hooks_path(run, project) == "shared-hooks"
    assert (project / HOOK).stat().st_mode & 0o111


def test_activate_does_not_ask_for_a_hook_in_a_nested_project(
    tmp_path: Path, run: Run, setup: Run
) -> None:
    run("git", "init", ".", cwd=tmp_path)
    (tmp_path / "service").mkdir()

    result = setup("activate", "service", cwd=tmp_path)

    assert result.returncode == 1
    assert f"is inside the Git repository {tmp_path}" in result.stderr
    assert "Copy the template" not in result.stderr


def test_activate_starts_the_hook_in_a_clone(
    project: Path, tmp_path: Path, run: Run, setup: Run
) -> None:
    clone = tmp_path / "clone"
    run("git", "clone", project, clone, cwd=tmp_path)
    assert hooks_path(run, clone) == ""

    result = setup("activate", clone, cwd=clone)

    assert result.returncode == 0, result.stderr
    assert hooks_path(run, clone) == ".githooks"


# setup.py inspect


def test_inspect_reports_differences_and_changes_nothing(
    tmp_path: Path, setup: Run
) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "old"\nversion = "1"\ndependencies = ["Ruff>=0.1"]\n'
        '[dependency-groups]\ndev = ["pytest>=8", {include-group = "docs"}]\ndocs = []\n'
    )
    (tmp_path / "AGENTS.md").write_text("Use tabs.\n")
    before = snapshot(tmp_path)

    report = setup("inspect", ".", cwd=tmp_path).stdout

    assert "MISSING  ruff and ty not in the project" in report
    assert "OK       pytest in the dev group" in report
    assert "MISSING  pytest-cov in the dev group" in report
    assert "READ     AGENTS.md" in report
    assert snapshot(tmp_path) == before


def test_inspect_finds_rules_that_only_claude_reads(project: Path, setup: Run) -> None:
    (project / "AGENTS.md").rename(project / "CLAUDE.md")

    report = report_lines(setup, project)

    assert "MISSING uv rules in AGENTS.md" in report
    assert "OK AGENTS.md imported in CLAUDE.md" in report


def test_inspect_finds_rules_that_are_off(tmp_path: Path, setup: Run) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "old"\nversion = "1"\n'
        '[project.optional-dependencies]\nlint = ["ty"]\n'
        '[dependency-groups]\ndev = [{include-group = "test"}]\n'
        'test = ["pytest", "pytest-cov"]\n'
        '[tool.ruff.lint]\nselect = ["ALL"]\nignore = ["ANN"]\n'
        '[tool.ty.rules]\nmissing-type-argument = "ignore"\n'
    )

    report = setup("inspect", ".", cwd=tmp_path).stdout

    assert "MISSING  ruff and ty not in the project" in report
    assert "MISSING  ruff ANN rules" in report
    assert "MISSING  ty missing-type-argument rule" in report
    assert "OK       pytest in the dev group" in report
    assert "OK       pytest-cov in the dev group" in report


@pytest.mark.parametrize(
    "config",
    [
        "tool = 1",
        "project = 1\ndependency-groups = 1\nbuild-system = 1",
        "[tool]\nuv = 1\nruff = 1\nty = 1\npoetry = 1",
        "[tool]\nruff.lint = 1\nty.rules = 1\npoetry.group = 1",
        "[tool.ruff.lint]\nselect = 1\nextend-select = [[]]\nignore = 1",
        "[project]\ndependencies = 1\noptional-dependencies = 1\ndynamic = 1",
        "[project]\ndynamic = [1]\noptional-dependencies.a = 1",
        "[dependency-groups]\ndev = 1",
        "[dependency-groups]\ndev = [1, {include-group = [1]}]",
    ],
)
def test_inspect_accepts_values_of_an_incorrect_type(
    tmp_path: Path, setup: Run, config: str
) -> None:
    (tmp_path / "pyproject.toml").write_text(config)

    report = report_lines(setup, tmp_path)

    assert "OK pyproject.toml" in report
    assert "MISSING pytest in the dev group" in report


def test_inspect_gives_priority_to_uv_toml(tmp_path: Path, setup: Run) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[tool.uv]\npython-preference = 'only-managed'\n"
    )
    (tmp_path / "uv.toml").write_text("python-preference = 'system'\n")

    report = report_lines(setup, tmp_path)

    assert "MISSING Python managed by uv" in report


def report_lines(setup: Run, project: Path) -> list[str]:
    before = snapshot(project)
    result = setup("inspect", ".", cwd=project)
    assert result.returncode == 0, result.stderr
    assert snapshot(project) == before
    return [" ".join(line.split()) for line in result.stdout.splitlines()]


def test_inspect_has_no_recommendation_for_a_new_project(
    project: Path, run: Run, setup: Run
) -> None:
    run("git", "config", "core.hooksPath", ".githooks", cwd=project)

    report = report_lines(setup, project)

    assert "OK Git hook active" in report
    words = ("MISSING", "CONFLICT", "REVIEW", "PROJECT", "SKIPPED")
    assert [line for line in report if line.startswith(words)] == []


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        (
            {
                "pyproject.toml": "[tool.poetry.dependencies]\npython = '^3.11'\n"
                "[tool.poetry.group.dev.dependencies]\nruff = '*'\nblack = '*'\n"
                "[build-system]\nbuild-backend = 'poetry.core.masonry.api'\n",
                "poetry.lock": "",
            },
            [
                "SOURCE poetry: [tool.poetry], poetry.lock",
                "Build backend: poetry.core.masonry.api",
                "OK pyproject.toml",
                "MISSING [project] table",
                "MISSING ruff and ty not in the project",
                "REVIEW black: dependency",
            ],
        ),
        (
            {
                "Pipfile": "custom = true\n[dev-packages]\nmypy = '*'\n[scripts]\nblack = 'true'\n"
            },
            ["SOURCE pipenv: Pipfile", "REVIEW mypy: dependency"],
        ),
        (
            {"setup.py": "raise SystemExit(9)\n", "requirements/dev.txt": "flake8\n"},
            [
                "SOURCE setuptools: setup.py",
                "SOURCE requirements: requirements/dev.txt",
                "REVIEW flake8: dependency",
            ],
        ),
        (
            {"pyproject.toml": "[project]\nname = 'a'\ndynamic = ['version']\n"},
            [
                "SOURCE [project] table: pyproject.toml",
                "REVIEW dynamic metadata: version",
            ],
        ),
        (
            {
                "pyproject.toml": "[tool.black]\n",
                "requirements.in": "idna\n",
                ".github/workflows/ci.yml": "uses: actions/setup-python@v6\nrun: pip install tox && tox\n",
            },
            [
                "SOURCE requirements: requirements.in",
                "REVIEW black: [tool.black]",
                "REVIEW .github/workflows/ci.yml uses: actions/setup-python, pip install, tox",
            ],
        ),
    ],
    ids=["poetry", "pipenv", "setuptools", "dynamic", "requirements"],
)
def test_inspect_finds_what_to_migrate(
    tmp_path: Path, setup: Run, files: dict[str, str], expected: list[str]
) -> None:
    for name, content in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(content)

    report = report_lines(setup, tmp_path)

    assert [line for line in expected if line not in report] == []
    words = ("SOURCE", "REVIEW")
    found = [line for line in report if line.startswith(words)]
    assert found == [line for line in expected if line.startswith(words)]


def test_inspect_separates_the_projects_of_a_repository(
    tmp_path: Path, run: Run, setup: Run
) -> None:
    run("git", "init", cwd=tmp_path)
    service = tmp_path / "services/api"
    service.mkdir(parents=True)
    (service / "pyproject.toml").write_text("[project]\nname = 'api'\n")
    (service / "setup.cfg").write_text("")
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'parent'\n")
    (tmp_path / "jobs").mkdir()
    (tmp_path / "jobs/requirements.txt").write_text("idna\n")

    root_report = report_lines(setup, tmp_path)
    service_report = report_lines(setup, service)

    assert root_report.count("PROJECT services/api (can be another project)") == 1
    assert "PROJECT jobs (can be another project)" in root_report
    assert "MISSING Git hook active" in root_report
    assert f"Parent Python project: {tmp_path}" in service_report
    assert not any("Git hook active" in line for line in service_report)
    assert any(line.startswith("SKIPPED Git hook") for line in service_report)


# The pre-commit hook


def commit_all(run: Run, project: Path, **extra_env: str) -> tuple[int, str]:
    run("git", "add", "-A", cwd=project)
    result = run("git", "commit", "-m", "change", cwd=project, **extra_env)
    return result.returncode, result.stdout + result.stderr


@pytest.mark.parametrize(
    ("file", "content", "failed_check"),
    [
        ("src/demo/bad.py", "x=1\n", "ruff format"),
        ("src/demo/bad.py", "import os\n", "ruff check"),
        ("src/demo/bad.py", "def add(a, b):\n    return a + b\n", "ruff check"),
        ("src/demo/bad.py", 'VALUE: int = "text"\n', "ty check"),
        ("src/demo/bad.py", "def f(items: list) -> None: ...\n", "ty check"),
        ("tests/test_bad.py", "def test_bad() -> None:\n    assert False\n", "pytest"),
    ],
    ids=["format", "lint", "no-hints", "type-error", "bare-list", "test-failure"],
)
def test_hook_blocks_a_bad_commit(
    project: Path, run: Run, file: str, content: str, failed_check: str
) -> None:
    (project / file).write_text(content)

    code, output = commit_all(run, project)

    assert code != 0
    failures = [line for line in output.splitlines() if "FAILED:" in line]
    assert len(failures) == 1, output
    assert failed_check in failures[0]


def test_hook_permits_any(project: Path, run: Run) -> None:
    (project / "src/demo/good.py").write_text(
        "from typing import Any\n\n\ndef f(value: Any) -> Any:\n    return value\n"
    )

    code, output = commit_all(run, project)

    assert code == 0, output


@pytest.mark.parametrize("name", ["part file.py", 'tab\t"quote"\\.py', "[a]*.py"])
def test_hook_blocks_a_partly_staged_file(project: Path, run: Run, name: str) -> None:
    file = project / "src/demo" / name
    file.write_text('VALUE: int = "text"\n')
    run("git", "add", "-A", cwd=project)
    file.write_text("VALUE: int = 1\n")

    result = run("git", "commit", "-m", "change", cwd=project)

    assert result.returncode != 0
    assert f"src/demo/{name}" in result.stderr


def test_hook_does_not_change_an_old_lockfile(project: Path, run: Run) -> None:
    pyproject = project / "pyproject.toml"
    text = pyproject.read_text()
    pyproject.write_text(text.replace("dependencies = []", 'dependencies = ["idna"]'))
    lock = (project / "uv.lock").read_bytes()

    code, output = commit_all(run, project)

    assert code != 0
    assert "uv lock" in output
    assert (project / "uv.lock").read_bytes() == lock


def test_hook_does_not_fix_files(project: Path, run: Run) -> None:
    pyproject = project / "pyproject.toml"
    pyproject.write_text(pyproject.read_text() + "\n[tool.ruff]\nfix = true\n")
    bad = project / "src/demo/bad.py"
    bad.write_text("import os\n")

    code, _ = commit_all(run, project)

    assert code != 0
    assert bad.read_text() == "import os\n"


def test_hook_isolates_tests_from_git_and_other_environments(
    project: Path, run: Run, tmp_path: Path
) -> None:
    (project / "tests/test_env.py").write_text(
        "import os\n\n\n"
        "def test_env() -> None:\n"
        '    assert "GIT_INDEX_FILE" not in os.environ\n'
        '    assert "GIT_DIR" not in os.environ\n'
    )

    code, output = commit_all(run, project, VIRTUAL_ENV=str(tmp_path / "other"))

    assert code == 0, output
    assert "VIRTUAL_ENV" not in output
