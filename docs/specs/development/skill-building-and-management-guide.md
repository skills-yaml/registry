# Build and Manage Skills Guide

Status: Development

Purpose: Give registry contributors one source-backed guide for designing,
testing, publishing, updating, and consuming portable Agent Skills.

## Problem and scope

`SKILL_STRUCTURE.md` and `VERSIONING.md` define this registry's contracts, but
there is no end-to-end authoring guide that connects those contracts to current
vendor guidance and practical evaluation. Contributors need to know which
advice is portable, which features belong to a specific agent, and how a skill
reaches consumers through this registry.

This is a documentation-only change. Readers are skill authors, reviewers, and
maintainers. It does not change package format, validation, versions, CI, or
published skill payloads.

## Affected areas

- Add `docs/guides/build-and-manage-skills.md`.
- Link the guide from `README.md`.
- Update `docs/specs/README.md` and this spec with validation and release
  evidence as the work proceeds.

## Plan

1. Review the Agent Skills format and current primary documentation from
   Anthropic, OpenAI, Google Antigravity and Gemini CLI, Cursor, Grok Build,
   GitHub Copilot/VS Code, and OpenCode.
2. Write an actionable guide that distinguishes portable skill authoring from
   registry-specific publication and vendor-specific installation or hosting.
3. Check every local command and contract against repository docs, task entry
   points, and the validator; check external links and claims against sources.
4. Run the available repository gates and record any skipped gate with a reason.

## Acceptance criteria and validation

- [x] The guide covers use-case selection, discovery metadata, `SKILL.md`
      structure, supporting files, safety, evaluation, local development,
      publishing, version maintenance, and consumer installation. Inspect its
      sections against this list.
- [x] A platform comparison includes official sources for the named vendors
      and makes product-specific behavior distinguishable from the portable
      format. Check each claim against its linked source.
- [x] Registry rules point to `SKILL_STRUCTURE.md`, `VERSIONING.md`, and
      `AGENTS.md`; examples agree with current validator and task commands.
      Review examples and run `task check` and `task test`.
- [x] `README.md` links to the guide, and all new relative links resolve.
      Inspect links and run a local link check.
- [x] Integration into `develop` and release through `main` are recorded here.
      Keep this spec in `development` until the release is confirmed.

## Risks and boundaries

- Vendor discovery paths and commands may change. Record a review date and link
  to primary sources; keep the registry's own contract authoritative locally.
- Some vendors add frontmatter fields with different meanings. The guide uses
  only the portable core in its example and labels optional extensions.
- Documentation can accidentally imply that an OpenAI API upload publishes a
  package in this registry. Describe those as separate delivery mechanisms.

## Version and memory impact

No package or agent version changes. No new durable project decision is needed;
the guide documents existing contracts. Memory impact: none.

## Validation evidence

On 2026-11-30, reviewed the cited official platform guides and checked the
guide against local policy, the validator, and `docs/upstream/skm-cli.txt`.

On 2026-12-17, verified the updated Codex skills link. All 33 relative Markdown
links in the affected documents resolved. `git diff --check` passed.
`task check` validated 29 packages and 474 exact releases, and its `task test`
stage passed all 41 tests. A separate `task test` run was skipped because
`task check` already ran it on the candidate.

## Integration and release

- Integrated into `develop` through #98, merged 2026-12-17T17:32:55Z as
  `5cde6c9320a0f2587792e25682d63f50cb081e7c`. Registry CI passed on the pull
  request (run 50071884533) and on `develop` (run 50115080242).
- Released through `main` in #99, merged 2026-12-27T21:29:26Z as
  `020e0e7a557ca9e9af19cf8a637945e27f9d2eee`. Registry CI passed on the pull
  request (run 52174150272) and on `main` (run 52174277513).
- The move to `done` is pending as a separate change.
