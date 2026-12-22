# Bundle-Attached Plugin Releases in the Registry

State: backlog
Status Rationale: Backlog specification drafted on 2026-12-22 to attach immutable plugin releases directly to published metapackage (`bundle_versions`) releases, aligned with SKM's `bundle-plugin-delivery.md` contract and `gpt-6.3-astra` review findings.

## Problem and Outcome

SKM is unifying its multi-skill UX around **metapackages (`kind: bundle`)**, where native plugin delivery is an optional feature of a published bundle release ("it has it or not"). Today, `skills/<ns>/manifest.yaml` publishes `bundles` and `bundle_versions`, but has no machine-readable association linking an exact bundle release to an immutable plugin release.

**Outcome:** Extend schema-2 namespace manifests with an optional `bundle_plugins` mapping alongside `bundle_versions`, automatically materialize immutable plugin release trees and annotated tags on `main`, and enforce strict equivalence and safety checks in Registry CI.

**Non-goals:**
- Breaking existing schema-2 `bundles` or `bundle_versions` fields used by SKM `0.10.0` and older clients.
- Allowing mutable tags, symlinks, gitlinks, hooks, MCP servers, or LSP servers in plugin packages.

## Manifest & Storage Contract

### 1. Optional `bundle_plugins` Mapping (`skills/<ns>/manifest.yaml`)

Alongside `bundle_versions`, publishers may declare `bundle_plugins` keyed by bundle ID and exact release version:

```yaml
bundle_plugins:
  all-workspace-skills:
    "0.20.0":
      id: workspace-toolkit
```

- Every `(bundle-id, release-version)` key in `bundle_plugins` MUST exist in `bundle_versions`.
- Legacy bundles without `bundle_versions` history MUST NOT declare `bundle_plugins` and remain link-only.
- The plugin release path and tag are derived deterministically from the namespace, plugin `id`, and exact `version`:
  - Directory: `plugins/<ns>/<id>/v<version>/`
  - Annotated Git tag on `main` ancestry: `plugin/<ns>/<id>/v<version>`

### 2. Automatic Materialization & Immutability

- When publishing a metapackage release with plugin support, the Registry workflow materializes `plugins/<ns>/<id>/v<version>/` from the exact pinned member skills in `bundle_versions` plus the generated vendor plugin manifests (Agent Plugins 1.0, Claude, Codex, Gemini, Copilot), regenerates vendor marketplace catalogs, commits to `develop` -> `main`, and creates the annotated release tag `plugin/<ns>/<id>/v<version>` on `main`.
- Released plugin directories and tags on `origin/main` are strictly immutable.
- Withdrawals are recorded in `WITHDRAWN.yaml` without deleting or rewriting historical tags or directories.

### 3. Content Policy & Equivalence (`PLUGIN_STRUCTURE.md`)

- Embedded plugin skills MUST match the corresponding `bundle_versions` members by canonical skill ID (`<namespace>/<skill>`), exact version, and file content bytes.
- Every plugin directory MUST contain regular files and directories only: no symlinks, no gitlinks, no path traversal, no hooks, no MCP servers, no LSP servers, max 256 files, and max 10 MB total size.

## Acceptance Criteria

- **AC-1:** `scripts/generate_manifests.py` and `scripts/validate_registry.py` support optional `bundle_plugins` alongside `bundle_versions` without breaking existing schema-2 consumers.
- **AC-2:** Registry validation rejects any `bundle_plugins` entry missing a matching `bundle_versions` release, missing `plugins/<ns>/<id>/v<version>/` directory, missing/unannotated tag on `main` (at release time), or failing `PLUGIN_STRUCTURE.md` constraints.
- **AC-3:** Registry validation verifies embedded plugin skills match the exact `bundle_versions` member canonical IDs, versions, and file contents.
- **AC-4:** `WITHDRAWN.yaml` supports withdrawing a plugin release without mutating historical tags, and `task check` (`registry:check` + `test`) passes.

## Affected Areas & Implementation Plan

1. **Validator & manifest generator (`scripts/validate_registry.py`, `scripts/generate_manifests.py`, `scripts/test_*.py`):** Add `bundle_plugins` schema, equivalence, immutability, and `PLUGIN_STRUCTURE.md` validation.
2. **Plugin release generator & workflows (`scripts/`, `.github/workflows/`):** Automate materializing `plugins/<ns>/<id>/v<version>/`, marketplace catalogs, and annotated tags on `main` release.
3. **Documentation (`README.md`, `VERSIONING.md`, `PLUGIN_STRUCTURE.md`):** Document `bundle_plugins`, immutability, and `WITHDRAWN.yaml` withdrawal rules.

## Validation Gates

- `task check` (`task registry:check` against `origin/main` + `task test`).
- Integration into `develop` first, then release through `main` per `AGENTS.md`.

## Lifecycle Events

- **2026-12-22:** Backlog spec drafted to pair with SKM `bundle-plugin-delivery.md` and Workspace `metapackage_plugin_alignment.md`.
- **Pending:** Review, transition to `development`, integration into `develop`, and release through `main`.
