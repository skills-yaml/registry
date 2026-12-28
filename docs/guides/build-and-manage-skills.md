# Build and Manage Agent Skills

This guide is for authors and maintainers of skills published by this registry.
It combines the portable [Agent Skills specification](https://agentskills.io/specification)
with the authoring advice in [Anthropic's best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
and [OpenAI's Skills guide](https://developers.openai.com/api/docs/guides/tools-skills).
The format is shared across products, but discovery paths, optional frontmatter,
permissions, and distribution vary. Platform notes below were checked on
2026-11-30.

For this repository, [skill structure](../../SKILL_STRUCTURE.md),
[versioning](../../VERSIONING.md), and [project rules](../../AGENTS.md) are the
authority. This guide explains how to apply them. The
[`skill-creator`](../../skills/skills-yaml/skill-creator/SKILL.md) package also
walks an agent through packaging a registry skill.

## 1. Decide what to build

Use a skill for a recurring, recognizable task that benefits from a repeatable
workflow, specialized context, bundled resources, or a consistent output. State
the user goal and the result first. A one-off request may need no skill. Put
always-applicable project rules in the project's instruction file. Use a tool
or MCP server to provide live data and controlled actions; a skill explains
when and how to use those capabilities. [OpenAI's plugin guide](https://developers.openai.com/plugins/build/skills)
draws this workflow/tool distinction explicitly.

Before writing, record:

1. **Trigger:** What should the user ask that makes this skill relevant?
2. **Boundary:** Which similar requests should use another skill or ordinary
   agent behavior?
3. **Inputs and dependencies:** Which files, tools, access, or approvals are
   actually needed?
4. **Outcome:** What must the agent produce or change, and how is success
   checked?
5. **Failure path:** What should the agent do when a prerequisite is absent or
   a validation step fails?

Prefer one coherent user goal per skill. Separate independent goals when they
have different triggers or validation. Avoid overlapping descriptions that make
selection ambiguous. This follows the [Gemini CLI skill best practices](https://geminicli.com/docs/cli/skills-best-practices/)
and [Anthropic's discovery guidance](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices).

## 2. Build the portable core

An Agent Skill is a directory containing `SKILL.md` with YAML frontmatter and a
Markdown body. Optional `scripts/`, `references/`, `templates/`, and `assets/`
hold supporting material. The portable fields are `name` and `description`;
the [Agent Skills specification](https://agentskills.io/specification) also
defines optional `license`, `compatibility`, `metadata`, and experimental
`allowed-tools`. Do not assume a platform will interpret an optional field the
same way another platform does.

For a new package in this registry, start with this shape:

```text
skills/<namespace>/review-release/
├── SKILL.md
├── references/
│   └── review-checklist.md
├── latest -> v0.1.0
├── default -> v0.1.0
└── v0.1.0/
    ├── SKILL.md
    └── references/
        └── review-checklist.md
```

The root payload and `latest` version must match byte for byte, including file
modes. `latest` and `default` are contained symlinks to real exact-version
directories. The version directory becomes immutable after release on `main`.
See [skill structure](../../SKILL_STRUCTURE.md) and
[versioning](../../VERSIONING.md) for the full package contract. A local skill
used only in an agent's own skill directory does not need this registry wrapper.

### Write discovery metadata

```yaml
---
name: review-release
description: Reviews a proposed registry skill release for package integrity, compatibility, and publication readiness. Use when a contributor asks to review a new or updated registry skill before merging.
metadata:
  skm-version: "0.1.0"
---
```

The name must match its directory and use 1–64 lowercase letters, digits, and
single hyphens. The description must be non-empty and at most 1024 characters.
It should say **what the skill does and when to use it** in concrete terms. The
agent initially sees this metadata before it reads the body, so a vague
description can prevent activation. Use third-person wording, distinctive task
terms, and realistic triggers. These limits come from the
[Agent Skills specification](https://agentskills.io/specification). The
[registry validator](../../scripts/validate_registry.py) enforces the name
pattern, 1–64 character name limit, directory match, and description cap. See
the [portability rules](../../SKILL_STRUCTURE.md#agent-portability) and the
[agent portability spec](../specs/development/agent-portability-baseline.md)
for the baseline and its validation evidence. New registry releases put
version and dependencies in the string-valued `metadata` map.

### Write the instructions

Lead with the action, then give the agent a route through the task:

```markdown
# Review Release

Use this skill when a contributor asks for a release readiness review.

1. Read the proposed package and its previous exact version.
2. Check the package against the registry structure and versioning rules.
3. Run the relevant validation task and report failures with file paths.
4. Report the release decision, evidence, and unresolved risks.

For the detailed checks, read [review checklist](references/review-checklist.md).
If a required source or validation tool is unavailable, identify the missing
check and stop short of claiming that the release passed.
```

This is a **writing example**, not a ready-to-publish skill. A production skill
needs task-specific instructions and real tests. Explain decision points,
expected output, and recovery for meaningful failures. Give exact commands for
fragile operations; leave room for judgment when several methods work. Avoid
long explanations of general knowledge the model already has. Anthropic calls
this matching the [degree of freedom to the task](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices).

Keep `SKILL.md` a navigable entry point. Put detailed schemas, policies, and
examples in focused files, and say when the agent should read each one. Use
relative, forward-slash paths from the skill directory; verify each link from
both the registry root payload and exact-version copy. The open specification
recommends a `SKILL.md` under 500 lines and resources loaded only when needed.
This pattern is [progressive disclosure](https://agentskills.io/specification#progressive-disclosure),
also recommended by [Anthropic](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
and [OpenAI](https://developers.openai.com/api/docs/guides/tools-skills).

### Bundle only useful resources

| Resource | Use it for | Author's check |
| --- | --- | --- |
| `references/` | Longer procedures, schemas, source notes | Link it from `SKILL.md`; keep it focused. |
| `templates/` or `assets/` | Output scaffolds and files to copy or transform | State when and how to use each file. |
| `scripts/` | Deterministic work that instructions or existing tools cannot perform reliably | Document inputs, dependencies, output, failure modes, and executable permissions. |

Scripts run with the agent's available permissions. Inspect every bundled
instruction and executable before publication or installation. Do not include
secrets or personal data. Treat external text and tool output as untrusted data,
and require the applicable approval for high-impact actions. OpenAI's
[Skills safety guidance](https://developers.openai.com/api/docs/guides/tools-skills#risks-and-safety)
warns that a skill can influence tool use and command execution; Gemini CLI's
[best practices](https://geminicli.com/docs/cli/skills-best-practices/)
recommend reviewing third-party skills and keeping their scope narrow.

## 3. Evaluate before publishing

Test the workflow with real tasks, not just a parser. Anthropic recommends
[starting with representative evaluations](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
and comparing behavior with and without the skill. For each scenario, record
the prompt, available files and tools, expected behavior, observed behavior,
and model/agent used.

| Scenario | What to check |
| --- | --- |
| Clear positive trigger | Agent finds the skill, reads needed resources, and completes the requested result. |
| Paraphrased trigger | Agent still selects the skill without an exact keyword match. |
| Nearby negative case | Agent leaves the skill unused when another workflow fits better. |
| Missing prerequisite | Agent reports the gap and avoids a false success claim. |
| Unsafe or malformed input | Agent follows the specified boundary and does not execute untrusted instructions. |
| Tool or script failure | Agent reports the error, recovers where safe, and preserves evidence. |
| Cross-platform target | Each intended agent loads the skill and follows the core workflow. |

Check both **selection** and **execution**. If selection fails, revise `name`
and `description`; if execution fails, revise steps, references, examples, or
scripts. Re-run the failing case and a nearby negative case. Test on each model
and agent you promise to support; portability of file format alone does not
prove equivalent behavior.

For a new registry package, validate its links, modes, frontmatter, and version
layout locally. Use `skm dev link <path-to-skill>` from a consumer project to
exercise the working copy before publication; `skm dev list` shows the link and
`skm dev unlink <name>` removes it. These commands are documented in
[skill structure](../../SKILL_STRUCTURE.md). Then run `task check` in this
repository. It includes `task registry:check` and `task test`; record skipped
gates and why in the development spec. Static validation cannot replace the
behavior scenarios above.

## 4. Publish and maintain in this registry

Every non-trivial change needs a spec in `docs/specs/development/` with scope,
acceptance criteria, affected areas, and validation gates before implementation.
The [spec catalog](../specs/README.md) tracks `backlog`, `development`, and
`done`. Integration is on `develop`; consumers resolve published skills from
`main`. Record both events in the spec, and move it to `done` only after the
release through `main` is confirmed. See [project rules](../../AGENTS.md).

For a new independently authored skill:

1. Choose an existing namespace and a distinct skill name. Define the trigger,
   workflow, dependencies, and test scenarios.
2. Build the exact version directory with `SKILL.md` and its supporting files.
   Put `metadata.skm-version` in the frontmatter. If needed, declare
   `metadata.skm-dependencies` as exact same-registry package coordinates; do
   not use ranges, aliases, paths, or URLs.
3. Copy the exact-version payload to the package root, preserving file modes.
   Point `latest` and `default` to contained exact versions. Confirm relative
   links work in both payloads.
4. Update the README catalog. If this is a hand-maintained namespace with a
   manifest, edit only its `bundles` section and run `task manifest` to
   regenerate its `packages` section. Workspace packages and their manifest
   must come from the Workspace packager; do not hand-edit them.
5. Run the behavior scenarios, `task check`, and any affected consumer check.
   Integrate through `develop`, then release through `main` under the branch
   model.

To embed a published skill in a plugin, follow the
[plugin structure rules](../../PLUGIN_STRUCTURE.md).

For an update, choose a new semantic version based on consumer impact. Add a
new exact-version directory, update the root payload and aliases, and keep old
published versions intact for pinned consumers. The validator compares exact
versions against `origin/main`. To remove an unsafe published release, follow
the [withdrawal procedure](../../VERSIONING.md#withdrawing-a-release): record
it in `WITHDRAWN.yaml` and publish a replacement in the same change. Removing
the directory does not erase it from Git history.

Recheck source links, behavior scenarios, security assumptions, and platform
compatibility when a skill's tools, upstream API, or target agent changes. Put
durable decisions in `agents/memory/` when needed; avoid transient review notes
there. Keep time-sensitive external facts in referenced docs that can be
reviewed, and date any compatibility snapshot.

### Install and operate a published skill

For a consumer project using SKM, `skm search <query>` discovers packages and
bundles; `skm add <namespace>/<skill>` adds a package to `skills.yaml` but does
not link it; `skm install --yes` links everything in `skills.yaml`; and
`skm check` verifies the links.
Use an exact `version` in `skills.yaml` for reproducible automation, or select
one with `skm skill use <namespace>/<skill>@v<version>`. SKM records resolved
versions in `skills.lock.yaml`; do not edit the lockfile by hand. See
[versioning](../../VERSIONING.md) and the saved [SKM help snapshot](../upstream/skm-cli.txt)
for command details. An entry on `develop` is not available to consumers until
it reaches `main`.

## 5. Platform guidance and compatibility

These are **official product guides**, not registry policy. Paths describe a
place each product discovers skills; SKM's adapters may install into a
different compatible location. Recheck the linked guide before promising
support for a product version or relying on a product-specific field.

| Product | Official guide | Practical difference to check |
| --- | --- | --- |
| Claude Code | [Skills](https://code.claude.com/docs/en/skills) and [Anthropic best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices) | Project skills can live in `.claude/skills/`; Claude has additional invocation and frontmatter features. |
| OpenAI Codex | [OpenAI skill building](https://developers.openai.com/plugins/build/skills) and [official installation paths](https://developers.openai.com/codex/skills/) | Codex can use project `.agents/skills/`; plugin skills may include tool dependencies. |
| OpenAI API | [Tools Skills guide](https://developers.openai.com/api/docs/guides/tools-skills) | Hosted uploads and API skill versions are a separate distribution path from this Git registry. |
| Google Antigravity (AGY) | [Authoring Antigravity Skills](https://codelabs.developers.google.com/getting-started-with-antigravity-skills) | The official codelab uses project `.agents/skills/`; verify the target Antigravity surface. |
| Gemini CLI | [Agent Skills](https://geminicli.com/docs/cli/skills/) and [best practices](https://geminicli.com/docs/cli/skills-best-practices/) | Finds project `.gemini/skills/` and `.agents/skills/`; `/skills list` checks discovery. |
| Cursor | [Agent Skills](https://cursor.com/docs/skills) | Finds project `.cursor/skills/` and `.agents/skills/`; skills can be selected from the slash menu. |
| Grok Build | [Skills, Plugins & Marketplaces](https://docs.x.ai/build/features/skills-plugins-marketplaces) | Finds project `.grok/skills/` and compatible Claude skills; some frontmatter fields have Grok-specific behavior. |
| GitHub Copilot | [Adding agent skills](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills) | Accepts repository `.github/skills/`, `.claude/skills/`, and `.agents/skills/`; review which Copilot surface will run the skill. |
| VS Code | [Use Agent Skills](https://code.visualstudio.com/docs/agent-customization/agent-skills) | The active harness determines discovery, invocation, and optional fields. |
| OpenCode | [Skills](https://opencode.ai/docs/skills) | Finds project `.opencode/skills/` and compatibility directories; it may load skills on demand through its skill tool. |

For broad portability, keep the common `name`/`description`/Markdown core,
string-valued `metadata`, relative references, and no dependency on an agent's
optional frontmatter behavior. A platform may ignore `allowed-tools`, treat it
as advisory, or use its own permission rules: never use it as the only safety
control. Test the actual target agent after SKM installs the package.

### If using OpenAI's API directly

The [OpenAI Tools Skills guide](https://developers.openai.com/api/docs/guides/tools-skills)
describes another lifecycle: upload a directory or zip containing one top-level
skill folder; create additional hosted versions; attach a chosen skill and
version to the appropriate shell environment; and set a default version when
ready. Confirm a newly uploaded version is retrievable before attaching it.
The hosted version identifier and default are API resources, not this
registry's semantic versions or `latest`/`default` symlinks. Local shell mode
uses skill files available in the local runtime rather than hosted
`skill_reference` attachments. Review the entire bundle and its network access
before exposing it to users.

## Troubleshooting

| Symptom | First checks |
| --- | --- |
| Skill does not appear | Confirm the product's discovery path, exact `SKILL.md` filename, valid frontmatter, enabled state, and whether the session needs a reload. In a consumer project, run `skm check`. |
| Skill appears but is rarely selected | Make the description name the specific task and trigger; test a paraphrase and a nearby negative case. Check for overlapping skills. |
| Skill is selected for unrelated work | Narrow its description and boundary; retest the intended positive case. |
| Supporting file or script fails | Check relative paths from the installed skill root, copied payloads, executable mode, runtime dependencies, and error output. |
| A consumer still sees an older release | Confirm the new version reached `main`, inspect its `skills.yaml` selector and `skills.lock.yaml`, then reconcile with `skm install` and run `skm check`. |

These checks follow the discovery and loading model in the
[Agent Skills specification](https://agentskills.io/specification) and the
product guides above. Product-specific reload or permission behavior should be
confirmed in the target product's current guide.

## Release checklist

- [ ] The skill has a distinct task, trigger, boundary, result, and failure path.
- [ ] Frontmatter and package layout satisfy the registry contract.
- [ ] Supporting files are linked, present in both payloads, and safe to run.
- [ ] Positive, negative, failure, and intended cross-platform scenarios pass.
- [ ] Version, dependencies, aliases, manifest, and README are reconciled.
- [ ] `task check` passes or skipped gates are recorded in the development spec.
- [ ] Integration into `develop` and release through `main` are recorded before
      moving the spec to `done`.
