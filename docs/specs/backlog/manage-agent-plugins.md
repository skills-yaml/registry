# Spec: Manage Agent Plugins In The Registry

Status: Backlog

Purpose: Let the registry host, validate, version and catalog multi-agent
plugin packages next to skills, so that agents can install them natively and
SKM can install them reproducibly.

Status rationale: Accepted proposal written on 2026-12-15 at the user's
request ("add also to the registry the management of plugins"). This request
also settles the hosting question in both companion specs: the registry hosts
the plugins. Implementation has not started. The open questions below must be
resolved before this spec moves to `development`.

## Companion Specifications

This specification is the registry part of one coordinated change:

- Workspace: "Multi-Agent Plugin Distribution for the Workspace Toolkit"
  (`workspace/specs/backlog/developer-tooling/agent_plugin_distribution.md`),
  which generates the plugin package and publishes it here.
- SKM: "Agent Plugin Installation"
  (`workspace/specs/backlog/agents/agent-plugin-support.md`), which installs
  plugins from this registry through each agent's native CLI.

All three must agree on the package layout, coordinates, version rules,
marketplace file locations and rollout order.

## 1. Problem Statement

The registry publishes skills only. Plugin packages bundle skills, agent
definitions and per-vendor manifests. Six coding agents can install them
natively, but each install needs the plugin committed to a git repository and
listed in that agent's marketplace file:

| Agent | Plugin manifest | Marketplace file it reads |
| --- | --- | --- |
| Claude Code | `.claude-plugin/plugin.json` | `.claude-plugin/marketplace.json` |
| Copilot CLI | root `plugin.json`, `.github/plugin/` or `.claude-plugin/` | `.claude-plugin/marketplace.json` |
| Codex | `.codex-plugin/plugin.json` | `.agents/plugins/marketplace.json` |
| Gemini CLI | `gemini-extension.json` | None; installs a git URL or a local path with `--ref` |
| Antigravity | `plugin.json` | Not yet confirmed |
| Cursor | `.cursor-plugin/plugin.json` or root `plugin.json` | Not yet confirmed |

These were observed on 2026-12-14 during the Workspace plugin research.

The registry has none of this today:

- no place for plugin packages;
- no validation;
- no exact-version immutability for them;
- no marketplace files.

A separate hosting repository would duplicate the registry's existing
review, CI, immutability and withdrawal rules, and its develop-to-main
release path.

## 2. Goals and Non-Goals

### Goals

- Add a plugin package type with append-only exact-version directories under
  the same immutability, withdrawal and branch rules as skills.
- Validate plugin packages deterministically in `task check` and CI.
- Generate the vendor marketplace files from the package folders, so that a
  Claude Code, Copilot or Codex user can add this repository as a marketplace
  and install a plugin natively.
- Record plugins in the namespace manifest, so that SKM and the website can
  discover them alongside skills.
- Accept Workspace toolkit plugin releases through the existing generated
  publication pull requests to `develop`.

### Non-Goals

- Generating plugin packages. Publishers build them; Workspace builds its own
  toolkit plugin.
- Installing plugins. That is the SKM companion spec.
- Executable plugin components: hooks, MCP servers, LSP servers, binaries,
  install scripts or `bin/` entries. The validator rejects them. Allowing any
  of them needs its own spec with a security review.
- Submitting to vendor-curated marketplaces (Anthropic, OpenAI, Cursor,
  awesome-copilot).
- Changing existing skill packages, aliases or the skill validation rules.

## 3. Proposed Design

### Package layout

```text
plugins/<namespace>/<plugin-id>/
  v<semver>/                    # immutable exact version, the published unit
    plugin.json                 # Agent Plugins 1.0.0 manifest
    .claude-plugin/plugin.json  # optional per-vendor manifests
    .codex-plugin/plugin.json
    gemini-extension.json
    skills/<skill-id>/SKILL.md  # each skill meets the registry skill baseline
    agents/                     # optional rendered agent definitions
    README.md
  latest -> v<semver>           # alias for humans and SKM; marketplaces never use it
```

- `<namespace>` reuses the skill namespaces, and `<plugin-id>` follows the
  same name rules as a skill id (`NAME_PATTERN`, at most 64 characters).
- Every manifest that is present declares the same `name` (equal to
  `<plugin-id>`) and the same `version` (equal to the directory's semver).
- Version directories are real directories. Symlinks inside a plugin version
  are rejected, because vendor installers copy or clone trees and may resolve
  links differently.

### Validation (`scripts/validate_registry.py`)

The validator extends `task registry:check` so that it:

1. checks the layout, the names, version equality across manifests, and the
   `latest` alias target;
2. validates every skill inside a plugin against the same frontmatter and
   portability rules as top-level skills;
3. rejects executable components:
   - `hooks` keys or `hooks/` directories;
   - `mcpServers` keys, `mcp.json` or `.mcp.json`;
   - `lspServers`;
   - `bin/`;
   - files with the executable bit;
4. applies the existing `MAX_PACKAGE_FILES` and `MAX_PACKAGE_BYTES` limits per
   plugin version;
5. holds every exact plugin version byte-identical to `origin/main`, as it
   does for skills, and accepts removal only with a `WITHDRAWN.yaml` record.
   Plugin coordinates use the `plugin:<namespace>/<plugin-id>@<version>` form,
   so they cannot collide with skill coordinates.

Native validators (`claude plugin validate`,
`gemini extensions validate`, `agy plugin validate --strict`) run in CI where
they can be installed. Missing runtimes are reported as skipped, never as
passed.

### Marketplace files (`task manifest`)

`scripts/generate_manifests.py` also writes the vendor marketplace files at
the repository root:

- `.claude-plugin/marketplace.json`, read by Claude Code and Copilot;
- `.agents/plugins/marketplace.json`, read by Codex;
- Cursor and Antigravity catalogs, once open question 2 confirms their format.

Each entry names the plugin and points at its newest exact version directory,
for example `./plugins/workspace/workspace-toolkit/v0.20.0`, never at
`latest`. The validator fails if a committed marketplace file differs from the
generated output, as it already does for namespace manifests.

Pinning works as follows:

- Because version directories are immutable, a marketplace entry never
  changes content under a given path. An update moves the entry to a new path.
- A reproducible install registers the marketplace at a production commit SHA,
  so it never follows a moving branch. SKM does this.
- Consumers that register `skills-yaml/registry` without a ref follow
  production `main`, and therefore only released versions.

Gemini CLI installs a repository whose root is the extension. Until open
question 1 confirms subdirectory support, Gemini users install from a local
checkout of the exact version directory, and SKM automates that.

### Namespace manifest

Namespace manifests gain an optional `plugins` map from plugin id to
current version, with the same form as `packages`, for example
`workspace-toolkit: "0.20.0"`. The bump is additive. A schema version is
raised only if open question 3 finds that SKM rejects unknown keys.

### Publication

- Workspace's generated publication pull request stages the plugin version
  directory, the `latest` alias, the marketplace files and the namespace
  manifest entry, all from the same source revision as the skills.
- It targets `develop` and passes registry CI. Release to consumers happens
  by merging `develop` into `main`, as for skills. A plugin merged only to
  `develop` is not released.
- This spec does not change the registry-side steps of that workflow. Its
  Workspace-side changes belong to the Workspace companion spec.

### Documentation

- `README.md` gains a "Plugins" section with native install commands per
  agent and the pinning guidance above.
- `VERSIONING.md` covers plugin versions.
- A new `PLUGIN_STRUCTURE.md` holds the package contract and the list of
  rejected components.
- `docs/tech/project_structure.md` records `plugins/` and the root
  marketplace files.

## 4. Verification and Acceptance Criteria

| # | Criterion | Evidence |
| --- | --- | --- |
| A1 | A valid fixture plugin passes `task check`. Fixtures with mismatched name or version, a bad alias, an internal symlink or an over-limit tree each fail with a specific error. | `scripts/test_validate_registry.py` cases |
| A2 | Each executable component listed in the Validation section fails validation. | Negative tests, one per component |
| A3 | A changed or removed exact plugin version on a branch fails against `origin/main` unless `WITHDRAWN.yaml` records it under its `plugin:` coordinate. | Immutability tests |
| A4 | `task manifest` produces marketplace files whose entries point at exact version directories, and a stale committed file fails validation. | `scripts/test_generate_manifests.py` cases |
| A5 | Namespace manifests list plugins, and SKM 0.10 still reads the manifests without error. | Manifest tests plus an `skm` read of a fixture manifest |
| A6 | After the first toolkit plugin release reaches `main`, a clean Claude Code, Codex and Copilot install from this repository's marketplace at a pinned SHA loads a plugin skill. | Native install record linked from the Workspace evidence record |
| A7 | Existing skill packages, aliases and manifests are unchanged apart from the new `plugins` entries. | `task check` plus the diff of the release pull request |

## 5. Integration And Release

The spec moves to `development` after its open questions are resolved. It
moves to `done` only after the change is merged to `develop` and then
released through `main`. The spec records both events with commit SHAs and
the CI runs.

Rollout order:

1. Registry validator, generator and docs (this spec).
2. Workspace generator and publisher changes.
3. First generated toolkit plugin release to `develop`, then to `main`.
4. SKM installation against the released registry.

## 6. Risks and Mitigations

| Risk | Mitigation |
| --- | --- |
| A vendor marketplace cannot resolve a subdirectory path, or follows symlinks in a way we do not expect | Real exact directories only. Native installs are confirmed in A6 before the README claims support. |
| A plugin smuggles executable behavior through a manifest key | An allow-list check of manifest keys and file types (A2), and a separate security-reviewed spec for any relaxation |
| Marketplace files drift from the package folders | Generated output is checked in CI (A4) |
| Repository growth from full plugin copies per version | Existing package limits per version. Skills inside a plugin duplicate top-level skill versions; deduplication is deferred until size becomes a problem. |
| Consumers who track `main` get updates without asking | README pinning guidance, and SKM pins a SHA by default |

## 7. Open Questions

| # | Question | Default if not answered | Blocks |
| --- | --- | --- | --- |
| 1 | Can Gemini CLI install an extension from a repository subdirectory? | No. Install from a local checkout of the exact version directory. | Gemini install docs |
| 2 | Which catalog files do Cursor and Antigravity need, and do they accept relative subdirectory sources? | Omit their catalogs until native tests confirm them | Marketplace generation for those agents |
| 3 | Does SKM 0.10 tolerate an unknown `plugins` key in namespace manifests? | Assume yes, and verify in A5 before release | Namespace manifest schema version |
| 4 | Should plugin releases also get git tags such as `plugin/workspace/workspace-toolkit/v0.20.0`? | No. An immutable path plus a production SHA is sufficient. | None |

## Memory Impact

Status: pending

Rationale: Proposal only. When delivered, record in `agents/memory/` the
decision that the registry hosts plugins, and the rejected-component policy.
