"""Run the evals of the python-project skill with Copilot CLI in containers.

    python3 evals/python-project/run.py build
    python3 evals/python-project/run.py triggers [--runs 3] [--only 1,7]
    python3 evals/python-project/run.py full [--runs 1] [--only new-project,docker]

The `triggers` and `full` commands use AI credits. Each run has a credit limit.
Dependencies: Docker, and a Copilot CLI binary for Linux. Set COPILOT_GITHUB_TOKEN.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SKILL_NAME = "python-project"
SKILL = HERE.parents[1] / "skills" / SKILL_NAME
IMAGE = "python-project-evals"
TOKEN = "COPILOT_GITHUB_TOKEN"
# These tools can find the skill, but they cannot do the task. Thus, a run is short.
READ_ONLY_TOOLS = ("skill", "view", "glob", "grep")
IMAGE_CHECKS = {
    "The image starts and does not run as root",
    "The image contains no uv and no pytest",
}


def container(
    mounts: dict[Path, str], command: list[str], options: tuple[str, ...] = ()
) -> list[str]:
    volumes = [f"--volume={host}:{target}" for host, target in mounts.items()]
    return ["docker", "run", "--rm", "-i", *options, *volumes, IMAGE, *command]


def build(_: argparse.Namespace) -> None:
    subprocess.run(["docker", "build", "-t", IMAGE, str(HERE)], check=True)


def prepare(run_dir: Path, fixture: str) -> Path:
    work = run_dir / "work"
    work.mkdir(parents=True)
    # The skill is mounted only for this step. A run without the skill cannot find it.
    command = ["/evals/fixture.sh", fixture, "/skill/scripts/setup.py"]
    mounts = {work: "/work", SKILL: "/skill:ro"}
    subprocess.run(container(mounts, ["sh", *command]), check=True)
    return work


def run_agent(
    args: argparse.Namespace,
    run_dir: Path,
    prompt: str,
    fixture: str,
    with_skill: bool,
    tools: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Run one prompt, and return the time, the credits, and the skills that loaded."""
    work = prepare(run_dir, fixture)
    output = run_dir / "output"
    output.mkdir()
    mounts = {
        work: "/work",
        output: "/output",
        Path(args.copilot).resolve(): "/usr/local/bin/copilot:ro",
    }
    if with_skill:
        mounts[SKILL] = f"/root/.copilot/skills/{SKILL_NAME}:ro"
    command = ["copilot", "--prompt", prompt, "--allow-all", "--no-ask-user"]
    command += ["--output-format", "json", "--disable-builtin-mcps"]
    command += ["--max-ai-credits", str(args.max_credits)]
    command += ["--usage-output-file", "/output/usage.json"]
    command += ["--model", args.model] if args.model else []
    command += [f"--available-tools={','.join(tools)}"] if tools else []

    start = time.monotonic()
    with (
        (run_dir / "events.jsonl").open("w") as events,
        (run_dir / "stderr.txt").open("w") as errors,
    ):
        result = subprocess.run(
            container(mounts, command, (f"--env={TOKEN}",)),
            stdin=subprocess.DEVNULL,
            stdout=events,
            stderr=errors,
            check=False,
        )
    usage_file = output / "usage.json"
    usage = json.loads(usage_file.read_text()) if usage_file.exists() else {}
    skills = []
    for line in (run_dir / "events.jsonl").read_text().splitlines():
        if line.startswith("{"):
            event = json.loads(line)
            data = event.get("data", {})
            if event["type"] == "tool.execution_start" and data["toolName"] == "skill":
                skills.append(data["arguments"]["skill"])
    return {
        "exit_code": result.returncode,
        "seconds": round(time.monotonic() - start, 1),
        "skills": skills,
        "models": list(usage.get("modelMetrics", {})),
        "credits": round(usage.get("totalNanoAiu", 0) / 1e9, 2),
    }


def check_image(work: Path, tag: str) -> dict[str, tuple[bool, str]]:
    """Build and start the image that the agent wrote."""

    def docker(*command: str) -> tuple[bool, str]:
        result = subprocess.run(
            ["docker", *command],
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        return result.returncode == 0, (result.stdout + result.stderr).strip()[-600:]

    built, output = docker("build", "--tag", tag, str(work))
    if not built:
        return {text: (False, f"build failed: {output}") for text in IMAGE_CHECKS}
    try:
        started, output = docker("run", "--rm", tag)
        shell = ("run", "--rm", "--entrypoint", "sh", tag, "-c")
        user_found, user = docker(*shell, "id -u")
        probed, tools = docker(*shell, "command -v uv; command -v pytest; true")
    finally:
        docker("rmi", "--force", tag)
    return {
        "The image starts and does not run as root": (
            started and user_found and user.isdigit() and user != "0",
            f"user: {user}, output: {output}",
        ),
        "The image contains no uv and no pytest": (
            probed and not tools,
            f"found: {tools!r}",
        ),
    }


def grade(run_dir: Path, assertions: list[str]) -> list[dict[str, Any]]:
    work = run_dir / "work"
    file_checks = [text for text in assertions if text not in IMAGE_CHECKS]
    mounts = {work: "/work", run_dir / "events.jsonl": "/events.jsonl:ro"}
    result = subprocess.run(
        container(mounts, ["python3", "/evals/grade.py", "/work", "/events.jsonl"]),
        input=json.dumps(file_checks),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        sys.exit(f"ERROR: grade.py failed:\n{result.stderr}")
    results = json.loads(result.stdout)
    if len(file_checks) < len(assertions):
        tag = f"{IMAGE}-{os.getpid()}"
        for text, (passed, evidence) in check_image(work, tag).items():
            results.append({"text": text, "passed": passed, "evidence": evidence})
    return results


def results_dir(kind: str) -> Path:
    path = HERE / "results" / f"{datetime.now():%Y%m%d-%H%M%S}-{kind}"
    path.mkdir(parents=True)
    return path


def save(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n")


def triggers(args: argparse.Namespace) -> None:
    queries = json.loads((HERE / "trigger_queries.json").read_text())
    selected = {int(item) for item in args.only.split(",")} if args.only else None
    root = results_dir("triggers")
    summary = []
    for number, query in enumerate(queries, start=1):
        if selected and number not in selected:
            continue
        runs = [
            run_agent(
                args,
                root / f"query-{number}" / f"run-{index + 1}",
                query["query"],
                query["fixture"],
                with_skill=True,
                tools=READ_ONLY_TOOLS,
            )
            for index in range(args.runs)
        ]
        correct = sum(
            run["exit_code"] == 0
            and (SKILL_NAME in run["skills"]) == query["should_trigger"]
            for run in runs
        )
        passed = correct * 3 >= args.runs * 2
        summary.append(query | {"correct": correct, "passed": passed, "runs": runs})
        save(root / "summary.json", summary)
        print(
            f"{'PASS' if passed else 'FAIL'} {correct}/{args.runs} {query['query'][:70]}"
        )
    print(
        f"Credits: {sum(run['credits'] for item in summary for run in item['runs']):.1f}"
    )
    print(f"Results: {root}")


def full(args: argparse.Namespace) -> None:
    evals = json.loads((HERE / "evals.json").read_text())["evals"]
    selected = set(args.only.split(",")) if args.only else None
    root = results_dir("full")
    summary: list[dict[str, Any]] = []
    for item in evals:
        if selected and item["id"] not in selected:
            continue
        configurations = ["with_skill"]
        if item.get("baseline", True) and not args.no_baseline:
            configurations.append("without_skill")
        for configuration in configurations:
            for index in range(args.runs):
                run_dir = root / item["id"] / configuration / f"run-{index + 1}"
                run = run_agent(
                    args,
                    run_dir,
                    item["prompt"],
                    item["fixture"],
                    with_skill=configuration == "with_skill",
                )
                checks = grade(run_dir, item["assertions"])
                checks.append(
                    {
                        "text": "The agent run is complete",
                        "passed": run["exit_code"] == 0,
                        "evidence": f"exit code: {run['exit_code']}, see stderr.txt",
                    }
                )
                passed = sum(check["passed"] for check in checks)
                summary.append(
                    {"id": item["id"], "configuration": configuration}
                    | run
                    | {"passed": passed, "total": len(checks), "checks": checks}
                )
                save(root / "summary.json", summary)
                print(f"{item['id']:17} {configuration:14} {passed}/{len(checks)}")
                for check in checks:
                    if not check["passed"]:
                        print(f"    FAIL {check['text']}")
    print(f"Credits: {sum(item['credits'] for item in summary):.1f}")
    print(f"Results: {root}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build", help="build the container image").set_defaults(
        action=build
    )
    triggers_parser = commands.add_parser("triggers", help="test when the skill loads")
    triggers_parser.set_defaults(action=triggers, runs=3, max_credits=30)
    full_parser = commands.add_parser("full", help="test complete tasks")
    full_parser.set_defaults(action=full, runs=1, max_credits=50)
    full_parser.add_argument(
        "--no-baseline", action="store_true", help="do not run without the skill"
    )
    for subparser in (triggers_parser, full_parser):
        subparser.add_argument("--runs", type=int, help="number of runs for each test")
        subparser.add_argument("--only", help="query numbers or eval ids, with commas")
        subparser.add_argument("--model", help="Copilot model (default: automatic)")
        subparser.add_argument(
            "--max-credits",
            type=float,
            help="AI credit limit for each run (minimum: 30)",
        )
        subparser.add_argument(
            "--copilot",
            default=shutil.which("copilot"),
            help="path of the Copilot CLI binary",
        )
    args = parser.parse_args()
    if not shutil.which("docker"):
        sys.exit("ERROR: docker is not found.")
    if args.command != "build":
        if not os.environ.get(TOKEN):
            sys.exit(f"ERROR: set {TOKEN}.")
        if not args.copilot:
            sys.exit("ERROR: the Copilot CLI is not found. Use --copilot PATH.")
    args.action(args)


if __name__ == "__main__":
    main()
