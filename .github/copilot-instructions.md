# Agent Skills Library

This repository is a personal library of reusable [Agent Skills](https://agentskills.io/specification). Skills are written here, published as GitHub releases, and installed into other projects with `gh skill install`. Only the skill's own folder is copied on install, so each skill must be self-contained.

## Layout

```
skills/<skill-name>/
├── SKILL.md       # Required: frontmatter + instructions
├── scripts/       # Optional: executable automation
├── references/    # Optional: docs the agent reads on demand
├── assets/        # Optional: files used as-is in output
└── templates/     # Optional: starter files the agent modifies
```

- Put every skill directly under `skills/`. `gh skill` ignores hidden directories such as `.github/skills/` by default.
- Create optional folders only when they have content.
- Never reference files outside the skill's own folder. Duplicate small shared content instead.
- Put script tests in `tests/<skill-name>/` and evals in `evals/<skill-name>/` at the repository root, so that they are not installed with the skill.

## Creating or changing a skill

1. Check `skills/` for an existing skill covering the same need; extend it rather than adding an overlapping one.
2. If the request doesn't make clear what the skill should do or what should trigger it, ask before writing.
3. Write `SKILL.md`, then add resources only where they earn their place.
4. Run any bundled scripts to confirm they work.
5. Run `gh skill publish --dry-run` from the repository root and fix all errors and warnings about the skill.
6. Go through the checklist at the end of this file.

## Frontmatter

```yaml
---
name: webapp-testing
description: 'Tests local web applications with Playwright. Use when asked to verify frontend behavior, debug UI issues, capture browser screenshots, or read console logs.'
license: MIT
---
```

| Field | Required | Rules |
|-------|----------|-------|
| `name` | Yes | 1-64 characters: lowercase letters, digits, and hyphens. No leading, trailing, or consecutive hyphens. Must match the folder name. |
| `description` | Yes | 10-1024 characters, in single quotes (write a literal `'` as `''`). |
| `license` | Recommended | SPDX identifier, or a reference to a bundled `LICENSE.txt`. `gh skill publish` warns when it is missing. Ask which license to use if the repository has not settled on one. |
| `compatibility` | No | Up to 500 characters. Only for real environment requirements, such as system packages or network access. |

Do not add `metadata.github-*` fields. `gh skill install` writes them into installed copies to track their source; if they end up here, remove them with `gh skill publish --fix`.

Agents see only `name` and `description` when deciding whether to load a skill. State **what** it does and **when** to use it, with the keywords a user would actually type. Keep it short: descriptions from all installed skills share the same context budget.

## Body

- Include only what an agent would otherwise get wrong or not know: internal conventions, non-obvious defaults, version quirks, domain workflows. Leave out general language and library knowledge.
- Write skills and README files in ASD-STE100 Simplified Technical English: active voice, one instruction per sentence, one term for each meaning, and sentences of at most 20 words for instructions or 25 words for descriptive text.
- Use imperative mood and exact commands.
- Use numbered steps only when order matters. For open-ended work such as debugging or review, give decision criteria instead.
- Don't hardcode absolute paths, line numbers, or details of a single project. Describe how to find them.
- Keep `SKILL.md` under 500 lines. From about 200 lines, or when a workflow exceeds 5 steps, move detail into `references/` and say when to read each file.
- Link bundled files by relative path from the skill folder, one level deep: `[API reference](./references/api.md)`.

Use the sections that apply and skip the rest:

| Section | Include when |
|---------|--------------|
| `# Title` | Always, with one sentence on what the skill enables |
| `## When to Use This Skill` | Always, as concrete scenarios matching the description |
| `## Prerequisites` | Tools or setup can't be assumed; give install commands |
| `## Step-by-Step Workflows` | The procedure is repeatable and ordered |
| `## Gotchas` | There are non-obvious traps; bold the constraint, then explain why |
| `## Troubleshooting` | There are known failures; use a symptom/solution table |
| `## References` | There are bundled or external docs to link |

When a skill leads an agent to a wrong result, fix the skill by adding a gotcha.

## Scripts

- Bundle a script when the agent would otherwise rewrite the same code or the result must be deterministic.
- Prefer Python or Node.js for anything non-trivial; use Bash for simple tasks.
- Call scripts through their interpreter (`bash scripts/check.sh`, `python3 scripts/convert.py`), because installing can drop the executable bit.
- Support `--help`, document dependencies, and exit non-zero with a clear error message on failure.
- Never store credentials. Use existing credential helpers or environment variables.
- Document network calls, and require confirmation or an explicit `--force` for destructive operations.

## Publishing and installing

`gh skill` requires GitHub CLI 2.90.0 or later.

Publishing creates a GitHub release. Do it only when the user asks, after the changes are committed and pushed:

```bash
gh skill publish --dry-run
gh skill publish --tag v2027.1.2
```

- One tag covers every skill in the repository, so use the release date rather than semver: `vYYYY.M.D` without leading zeros, such as `v2027.1.2`. For another release on the same day, add a suffix: `v2027.1.2-2`.
- **A date doesn't show breaking changes, so the release notes must.** After publishing, group the notes by skill and mark renamed, removed, or incompatible skills as **Breaking**, with the migration steps: `gh release edit <tag> --notes-file <file>`.
- **Changes reach users only after a new release.** Once any release exists, `gh skill install` uses the latest one rather than the default branch.
- **Treat a skill's name as its public identifier.** Renaming it breaks existing install commands and updates, so confirm with the user first.

Install and update from any other project:

```bash
gh skill install OWNER/REPO <skill-name>                # current project
gh skill install OWNER/REPO <skill-name> --scope user   # all projects
gh skill update <skill-name>
```

To try a skill before publishing, run this from another project:

```bash
gh skill install <path-to-this-repo> <skill-name> --from-local
```

## Checklist

- [ ] Folder name and `name` match and follow the naming rules
- [ ] `description` covers what, when, and keywords
- [ ] Every line of the body tells the agent something it wouldn't already know
- [ ] `gh skill publish --dry-run` reports no errors
- [ ] The skill works outside this repository, with no external file references or project-specific paths
- [ ] All relative links resolve
- [ ] Scripts run and support `--help`
- [ ] No secrets, tokens, or private data
