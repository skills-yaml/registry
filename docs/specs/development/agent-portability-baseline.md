# Spec: Agent Portability Baseline For Registry Skills

Status: Development

Purpose: Guarantee that a skill published here installs and loads correctly in
every agent SKM links into, and record the compatibility rules that guarantee
holds.

## 1. Problem Statement

This registry publishes skills that SKM links into agent skill directories. As
of 2026-09-21 that means sixteen agents across seven vendors and nine
open-source projects, each with its own `SKILL.md` expectations.

Those expectations conflict:

- **`name` required**: Codex, Cursor, Copilot, OpenCode, Roo Code and Kilo Code
  require it. Claude Code, Antigravity and Grok treat it as optional and default
  to the directory name.
- **`name` must match its directory**: OpenCode requires it. Pi deliberately
  allows them to differ, calling the rule "suboptimal for shared skill
  directories used across multiple agent harnesses".
- **`name` character set**: Copilot requires lowercase with hyphens. OpenCode
  requires 1–64 characters, lowercase alphanumeric, single hyphen separators, no
  leading, trailing or consecutive hyphens.
- **`description` required**: Codex, Cursor, Copilot, OpenCode, Roo Code and
  Antigravity require it. Claude Code calls it recommended. Grok makes it
  optional.
- **`description` length**: Claude Code allows 1,536 characters including
  `when_to_use`. Roo Code documents 1–1024.
- **Unknown keys**: Grok and OpenCode ignore them explicitly. Others do not say.

Nothing in the repository records which of these the registry targets, so a
future change to `scripts/validate_registry.py` could relax a rule that some
agent depends on, and no reviewer would notice.

## 2. Goals and Non-Goals

### Goals

- State the portability baseline as the strict intersection of what the
  supported agents accept.
- Confirm the current validator already enforces it, or add what is missing.
- Record the conflicts above so the baseline can be re-derived when an agent
  changes its rules.
- Document how registry metadata survives agents that do not know about it.

### Non-Goals

- Changing where SKM links skills. That is
  `workspace/specs/backlog/agents/agent-skill-directory-integration.md` in the
  SKM repository.
- Publishing per-agent skill variants. One `SKILL.md` must satisfy every agent.
- Adopting any agent-specific frontmatter field, such as Claude Code's
  `allowed-tools` or Cursor's `icon`. A skill needing those is not portable and
  does not belong in this registry.

## 3. Proposed Design

### The baseline

A published `SKILL.md` must satisfy all of:

| Rule | Set by the strictest agent |
| --- | --- |
| `name` present | Codex, Cursor, Copilot, OpenCode, Roo, Kilo |
| `name` matches the containing directory | OpenCode |
| `name` is 1–64 chars, lowercase alphanumeric, single hyphens, no leading, trailing or consecutive hyphen | OpenCode, Copilot |
| `description` present and non-empty | Codex, Cursor, Copilot, OpenCode, Roo, Antigravity |
| `description` at most 1024 characters | Roo Code |
| Registry-specific values live under `metadata` as strings | Cursor, Grok, OpenCode |

Before this change, the validator enforced five of these six rules. It checked
for `name`, directory matching, the character set, `description` presence, the
1024-character description cap, and the string-typed `metadata` map.

**The 64-character name cap was missing.** `NAME_PATTERN` in
`scripts/validate_registry.py` is `[a-z0-9]+(?:-[a-z0-9]+)*`, which constrains
the character set and hyphen placement. A 70-character name passed the previous
validator and exceeds OpenCode's documented limit in the dated baseline.

Beyond it, the product is the written justification rather than new code: today
the rules look arbitrary, and the first person to find one inconvenient has no
way to know what it protects.

Pi's relaxation of the directory-match rule does not weaken the baseline. A
skill whose name matches its directory is valid in Pi too; the intersection
still holds.

### Metadata portability

Registry values are carried as strings under `metadata` (`skm-version`,
`skm-dependencies`, and Workspace provenance keys). Grok and OpenCode document
that unknown frontmatter is ignored, and `metadata` is an accepted field in
Cursor and Grok. No supported agent is documented to reject it. Agents that do
not understand the keys simply do not act on them, which is the intent.

### Recording the baseline

1. Enforce the 64-character cap on skill and namespace names, with a test that a
   65-character name is rejected.
2. Add a `## Agent Portability` section to `SKILL_STRUCTURE.md` holding the table
   above, each rule attributed to the agent that requires it, with links.
3. Add a comment block at the head of the frontmatter checks in
   `scripts/validate_registry.py` pointing at that section, so the next person to
   change a limit reads the reason first.
4. Record the supported-agent list and the date it was verified, because these
   rules move: this baseline is a snapshot of 2026-09-21 documentation.

### Review trigger

The baseline is re-derived when SKM adds an agent, or when a supported agent
changes its `SKILL.md` rules. Adding an agent that is stricter than the current
intersection is a breaking change for already-published skills and requires its
own spec; adding a more permissive one requires no change.

## 4. Verification and Acceptance Criteria

- [x] A name longer than 64 characters is rejected, with a regression test.
- [x] `SKILL_STRUCTURE.md` states the baseline, attributes each rule, and links
      to the documentation it came from.
- [x] The validator's frontmatter checks reference that section.
- [x] Every currently published skill satisfies the baseline with the length
      cap enforced.
- [x] The supported-agent list and verification date are recorded.
- [x] `task check` and `task test` pass.

## 5. Implementation Plan

- Add boundary tests in `scripts/test_validate_registry.py` for names of 64
  and 65 characters.
- Apply the cap to skill and namespace directory names in
  `scripts/validate_registry.py` and link the frontmatter checks to the
  portability rationale.
- Document the baseline and its sources in `SKILL_STRUCTURE.md`.
- Track the spec in `docs/specs/development/` and update `docs/specs/README.md`.

### Validation Gates

- `task test`
- `task check`, including registry validation and released-version immutability
  against `origin/main`
- `git diff --check`
- Review the baseline rules, agent attributions, source links, verification date,
  and review trigger. Check published name lengths on `origin/main`.

### Validation Results

- `task test` passed all 44 tests, including acceptance at 64 characters and
  rejection at 65 characters for skill and namespace names.
- `task check` passed registry and immutability validation against `origin/main`
  for 29 packages and 474 exact releases, then passed all 44 tests.
- `git diff --check` passed. The relocated spec also passed a whitespace check.
- Reviewed all six baseline rules and their source links, the sixteen-agent
  roster, the 2026-09-21 verification date, and the review trigger. The OpenCode
  link targets its v1 documentation for the dated baseline.
- The published skill tree matches `origin/main`. Its longest skill name is
  `coordinate-multi-agent-development` (34 characters), and its longest namespace
  is `software-development` (20 characters). No rename or withdrawal is required.

The portability decision is recorded in `SKILL_STRUCTURE.md`. This change
requires no separate agent memory entry.

### Integration and Release

- Integrated into `develop` through #98, merged 2026-12-17T17:32:55Z as
  `5cde6c9320a0f2587792e25682d63f50cb081e7c`. Registry CI passed on the pull
  request (run 50071884533) and on `develop` (run 50115080242).
- Released through `main` in #99, merged 2026-12-27T21:29:26Z as
  `020e0e7a557ca9e9af19cf8a637945e27f9d2eee`. Registry CI passed on the pull
  request (run 52174150272) and on `main` (run 52174277513).
- The move to `done` is pending as a separate change.

## 6. Risks and Mitigations

- *Risk*: The baseline is recorded once and rots as agents change their rules.
  *Mitigation*: The review trigger names the two events that invalidate it, and
  the recorded date makes staleness visible rather than silent.
- *Risk*: A contributor reads the baseline as the registry endorsing the
  strictest agent's preferences.
  *Mitigation*: Each rule is attributed, so the cost of relaxing it is legible:
  the agents that would break are named.
