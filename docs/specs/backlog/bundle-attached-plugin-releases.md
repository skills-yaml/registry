# Bundle-Attached Plugin Releases in the Registry

State: backlog
Status Rationale: Backlog specification updated on 2026-12-23 to incorporate `gpt-6.3-astra` cross-repository review findings (R1–R10) and user decisions (ID-only `bundle_plugins` with optional `enhancements`, `com.github.copilot/agents/*.md` allowlist, single Workspace producer ownership, `bundle_versions` Stage 1 prerequisite, and alignment with `manage-agent-plugins.md` withdrawal rules).

## Problem and Outcome

SKM is unifying its multi-skill UX around **metapackages (`kind: bundle`)**, where native plugin delivery is an optional feature of a published bundle release ("it has it or not"). Today, `scripts/generate_manifests.py` and `scripts/validate_registry.py` publish `bundles` and `packages` in `skills/<ns>/manifest.yaml`, but do **not** yet publish or validate `bundle_versions` history or associate exact bundle releases with immutable plugin releases.

**Outcome:** Establish `bundle_versions` history support in the Registry first, extend schema-2 namespace manifests with an optional ID-only `bundle_plugins` mapping (including validated optional `enhancements`), align withdrawal and `PLUGIN_STRUCTURE.md` content rules with `manage-agent-plugins.md`, and keep **Registry as validator, catalog generator, and release tagger** while **Workspace remains the plugin artifact producer**.

**Non-goals:**
- Breaking existing schema-2 `bundles` or `packages` fields used by SKM `0.10.0` and older clients.
- Having the Registry synthesize or materialize plugin artifacts independently of the publisher (Workspace produces artifacts; Registry validates, projects catalogs, and tags releases).
- Allowing mutable tags, symlinks, gitlinks, hooks, MCP servers, or LSP servers in plugin packages.

## Manifest, Ownership & Storage Contract

### 1. Stage 1 Prerequisite: `bundle_versions` History (`skills/<ns>/manifest.yaml`)

Before `bundle_plugins` can reference exact releases, `scripts/generate_manifests.py` and `scripts/validate_registry.py` MUST support, preserve, and validate `bundle_versions`:

```yaml
bundle_versions:
  all-workspace-skills:
    "0.20.0":
      example-skill: "1.2.3"
```

- Release keys and member versions are exact numeric semantic versions.
- Historical `bundle_versions` entries are preserved across subsequent publishes; the greatest numeric release MUST match the legacy `bundles` membership and `packages` versions.
- Legacy bundles without `bundle_versions` history remain link-only and MUST NOT declare `bundle_plugins`.

### 2. Optional ID-Only `bundle_plugins` & Enhancement Projection

Alongside `bundle_versions`, schema-2 namespace manifests may declare `bundle_plugins` keyed by bundle ID and exact release version:

```yaml
bundle_plugins:
  all-workspace-skills:
    "0.20.0":
      id: workspace-toolkit
      enhancements: [agents] # optional, validated against artifact contents
```

- Every `(bundle-id, release-version)` key in `bundle_plugins` MUST exist in `bundle_versions`.
- `bundle_plugins` is strictly **ID-only** (no separate `version` field): the plugin version is inherited directly from the `bundle_versions` release key.
- Derived immutable coordinates:
  - Directory: `plugins/<ns>/<id>/v<version>/`
  - Annotated Git tag on `main` ancestry: `plugin/<ns>/<id>/v<version>`
- **Coexistence with current `plugins` projection:** Historical `bundle_plugins` associations remain valid even if a newer bundle/toolkit release is link-only (no `bundle_plugins` entry for the newer release); validation of the current `plugins` projection applies to the greatest numeric release that has a non-withdrawn plugin, rather than failing when a newer link-only release follows an attached release.
- **Enhancement projection (`enhancements`):** Optional validated list (e.g., `[agents]`) computed/verified deterministically from the published plugin artifact's allowed non-skill payload directories (`agents/`, `com.github.copilot/agents/`) so `skm search` and `skills-yaml.tech` can reliably disclose native-only enhancements.

### 3. Producer Boundary, Tagging & Immutability

- **Single producer ownership:** Publishers (such as `skills-yaml/workspace`) produce and stage the complete plugin artifact directory (`plugins/<ns>/<id>/v<version>/`). The Registry validates the staged artifact, regenerates vendor marketplace catalogs and namespace manifests, integrates via `develop` -> `main`, and creates the annotated release tag `plugin/<ns>/<id>/v<version>` on `main` pointing to the commit introducing the release (preserving idempotent reruns and backfills per `docs/specs/development/manage-agent-plugins.md`).
- **Pre-merge vs. post-merge validation:** Pre-merge CI on `develop`/PRs validates staged artifacts, manifests, equivalence, and immutability against `origin/main`; post-merge release verification on `main` validates annotated tag creation and commit-SHA reachability.

### 4. Content Policy, Equivalence & Withdrawals (`PLUGIN_STRUCTURE.md` & `WITHDRAWN.yaml`)

- **Exact member-set equivalence:** Embedded plugin skills under `plugins/<ns>/<id>/v<version>/skills/` MUST match the exact published member set of the corresponding `bundle_versions` release by canonical `<namespace>/<skill>` ID, exact version, relative paths, file bytes, **and executable file modes**.
- **Content policy (`PLUGIN_STRUCTURE.md`):** Regular files and directories only — no symlinks, gitlinks, path traversal, hooks, MCP servers, or LSP servers; maximum **256 files** and **10 MiB** total size.
- **Copilot overlay allowlist (User decision 2026-12-23):** Extend `PLUGIN_STRUCTURE.md` and `scripts/validate_registry.py` to explicitly allowlist `com.github.copilot/agents/*.md` (Markdown agent profiles only, subject to the same regular-file, size, and no-hooks/MCP/LSP rules) alongside `agents/*.md`.
- **Withdrawals (`WITHDRAWN.yaml`):** Follow `docs/specs/development/manage-agent-plugins.md` and `scripts/validate_registry.py` strictly:
  - Preserve immutable Git history and historical annotated tags.
  - Remove withdrawn live plugin directories from `main`, apply cascading withdrawals, and fall back vendor marketplace entries to the latest non-withdrawn release.
  - Keep historical `bundle_plugins` keys auditable while marking withdrawn releases ineligible for current delivery, search badges, and restoration (current `WITHDRAWN.yaml` governs eligibility, including for historical exact pins).

## Acceptance Criteria

- **AC-1:** `scripts/generate_manifests.py` and `scripts/validate_registry.py` support, preserve, and validate `bundle_versions` history without breaking existing schema-2 consumers.
- **AC-2:** `scripts/validate_registry.py` validates optional ID-only `bundle_plugins` entries (plus optional `enhancements` projection), rejecting missing `bundle_versions` keys, missing non-withdrawn `plugins/<ns>/<id>/v<version>/` trees, invalid `enhancements`, or `PLUGIN_STRUCTURE.md` violations (256 files / 10 MiB, with `com.github.copilot/agents/*.md` allowlisted).
- **AC-3:** Registry validation enforces exact published member-set equality between embedded plugin skills and `bundle_versions` members (canonical IDs, versions, relative paths, file bytes, and executable modes).
- **AC-4:** Withdrawal handling removes withdrawn live plugin directories while retaining Git history/tags, preserves cascading withdrawals and marketplace fallback, and ensures `WITHDRAWN.yaml` governs eligibility for `bundle_plugins` entries.
- **AC-5:** Pre-merge artifact validation and post-merge annotated tag verification on `main` are cleanly separated, coexistence of historical `bundle_plugins` with newer link-only releases is tested, and `task check` (`registry:check` + `test`) passes.

## Affected Areas & Ordered Plan

1. **Stage 1 — `bundle_versions` history (`scripts/generate_manifests.py`, `scripts/validate_registry.py`, `scripts/test_*.py`):** Implement, preserve, and validate `bundle_versions` in schema-2 namespace manifests.
2. **Stage 2 — Content policy & withdrawal reconciliation (`PLUGIN_STRUCTURE.md`, `scripts/validate_registry.py`, `docs/specs/development/manage-agent-plugins.md`):** Allowlist `com.github.copilot/agents/*.md`, reconcile withdrawal rules for `bundle_plugins`, and enforce exact member-set + executable-mode equivalence.
3. **Stage 3 — `bundle_plugins`, `enhancements`, & tag verification (`scripts/generate_manifests.py`, `scripts/validate_registry.py`, `.github/workflows/`):** Add ID-only `bundle_plugins` + `enhancements` projection, coexist with current `plugins` projection, and separate pre-merge validation from post-merge tag verification.
4. **Stage 4 — Documentation (`README.md`, `VERSIONING.md`, `PLUGIN_STRUCTURE.md`):** Document `bundle_versions`, `bundle_plugins`, `enhancements`, and withdrawal eligibility.

## Validation Gates

- `task check` (`task registry:check` against `origin/main` + `task test`).
- Integration into `develop` first, then release through `main` per `AGENTS.md`.

## Lifecycle Events

- **2026-12-22:** Backlog spec drafted to pair with SKM `bundle-plugin-delivery.md` and Workspace `metapackage_plugin_alignment.md`.
- **2026-12-23:** Updated with `gpt-6.3-astra` cross-repo review fixes (R1–R7, R10) and user decisions (`com.github.copilot/agents/*.md` allowlist, ID-only `bundle_plugins` + `enhancements`).
- **Pending:** Cross-repo re-review, transition to `development`, integration into `develop`, and release through `main`.
