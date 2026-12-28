# Bundle-Attached Plugin Releases in the Registry

State: development
Status Rationale: Stages 1–4 were integrated into `develop` through #108 and released through `main` in #109 on 2026-12-28. The Workspace minimum SKM version and a live tag run with a real plugin are open. See [Implementation status](#implementation-status) and [Owner decisions](#owner-decisions).

## Problem and Outcome

SKM is unifying its multi-skill UX around **metapackages (`kind: bundle`)**, where native plugin delivery is an optional feature of a published bundle release ("it has it or not"). At the original baseline, `scripts/generate_manifests.py` and `scripts/validate_registry.py` publish `bundles` and `packages` in `skills/<ns>/manifest.yaml`, but do **not** yet publish or validate `bundle_versions` history or associate exact bundle releases with immutable plugin releases.

Original baseline (Registry `afe0f0a`; these scripts are unchanged on `develop` `9ab665e`):

- `validate_namespace_manifest` rejects `bundle_versions` and `bundle_plugins` as unknown fields, and `AUTHOR_KEYS` in `generate_manifests.py` lacks both, so the generator refuses a manifest that contains them.
- SKM already parses and strictly validates `bundle_versions` (`validate_manifest` in `src/linker.rs`, on SKM `main` `3a2e359` and `development` `bd91194`). A malformed history entry therefore breaks every bundle in that namespace for those clients, not only the affected release.
- Toolkit 0.20.0 is published on `main` (`a04debe`) as a link-only release: its manifest has no `bundle_versions` and the tree has no `plugins/` directory.

**Outcome:** Establish `bundle_versions` history support in the Registry first, extend schema-2 namespace manifests with an optional ID-only `bundle_plugins` mapping (including validated optional `enhancements`), align withdrawal and `PLUGIN_STRUCTURE.md` content rules with `manage-agent-plugins.md`, and keep **Registry as validator, catalog generator, and release tagger** while **Workspace remains the plugin artifact producer**.

**Non-goals:**
- Breaking existing schema-2 `bundles` or `packages` fields used by SKM `0.10.0` and older clients.
- Having the Registry synthesize or materialize plugin artifacts independently of the publisher (Workspace produces artifacts; Registry validates, projects catalogs, and tags releases).
- Allowing mutable tags, symlinks, gitlinks, hooks, MCP servers, or LSP servers in plugin packages.

## Manifest, Ownership & Storage Contract

### 1. Stage 1 Prerequisite: `bundle_versions` History (`skills/<ns>/manifest.yaml`)

Before `bundle_plugins` can reference exact releases, `scripts/validate_registry.py` MUST validate `bundle_versions`, and `scripts/generate_manifests.py` MUST preserve it in the manifests it generates (see [Producer Boundary](#3-producer-boundary-tagging--immutability) for who writes each manifest). The `0.21.0` release in the examples is illustrative:

```yaml
bundle_versions:
  all-workspace-skills:
    "0.21.0":
      example-skill: "1.2.3"
```

- Release keys and member versions are exact numeric `MAJOR.MINOR.PATCH` versions without a `v` prefix. The Registry's `SEMVER_PATTERN` also accepts prerelease and build versions for packages; those cannot be bundle releases or bundle members, and a plugin with such a version cannot be attached to a bundle.
- Match SKM's strict reading: every history ID has a current `bundles` entry, histories and releases are non-empty, and duplicate keys are rejected at every level. SKM also requires a numeric version for every `packages` entry of a bundle manifest, so a namespace with `bundle_versions` cannot make a prerelease a package's current version.
- The greatest numeric release MUST match the legacy `bundles` membership and `packages` versions. Changing a bundle's members or a member's current version therefore requires a new bundle release in the same change.
- **History immutability:** every `bundle_versions` and `bundle_plugins` entry present on the base ref (`origin/main`) MUST be present and unchanged. The current `validate_immutability` covers only exact-version directories, so this needs a new check. A bundle ID with published history consequently cannot be removed from `bundles`.
- Legacy bundles without `bundle_versions` history remain link-only and MUST NOT declare `bundle_plugins`.

### 2. Optional ID-Only `bundle_plugins` & Enhancement Projection

Alongside `bundle_versions`, schema-2 namespace manifests may declare `bundle_plugins` keyed by bundle ID and exact release version:

```yaml
bundle_plugins:
  all-workspace-skills:
    "0.21.0":
      id: workspace-toolkit
      enhancements: [agents] # derived from the artifact; omitted when nothing is derived
```

- Every `(bundle-id, release-version)` key in `bundle_plugins` MUST exist in `bundle_versions`.
- `bundle_plugins` is strictly **ID-only** (no separate `version` field): the plugin version is inherited directly from the `bundle_versions` release key. An attached plugin therefore always has a numeric version equal to its bundle release.
- Derived immutable coordinates:
  - Directory: `plugins/<ns>/<id>/v<version>/`
  - Annotated Git tag on `main` ancestry: `plugin/<ns>/<id>/v<version>`
- **Coexistence with current `plugins` projection:** Historical `bundle_plugins` associations remain valid when a newer bundle or toolkit release is link-only, or when the newest plugin is withdrawn. Each `plugins` value always equals the plugin's `latest` target, the greatest non-withdrawn version, and the entry is absent when no version remains. Today the validator also requires every `workspace` value to equal `toolkit_version`, which would fail in both cases. Stage 3 amends that rule and [manage-agent-plugins.md](../development/manage-agent-plugins.md) ("Namespace manifest" and A6): equality with `toolkit_version` applies only when the current toolkit release has a non-withdrawn attachment.
- **Enhancement projection (`enhancements`):** A list from a closed vocabulary, currently only `agents`, that lets `skm search` and `skills-yaml.tech` disclose native-only enhancements. The validator derives `agents` when `agents/` or `com.github.copilot/agents/` in the plugin version contains a file. The field MUST be present and exact when anything is derived and MUST be omitted otherwise, so an omission means "none", not "unknown". A withdrawn release has no tree to derive from, so its entry keeps the base-ref value. *The companions call this field optional without a presence rule; this rule is a proposed clarification that they have not yet adopted.*

### 3. Producer Boundary, Tagging & Immutability

- **Single producer ownership:** Publishers (such as `skills-yaml/workspace`) produce and stage the complete plugin artifact directory (`plugins/<ns>/<id>/v<version>/`). The Registry validates the staged artifact, rejects stale manifests and marketplace files, integrates via `develop` -> `main`, and creates the annotated release tag `plugin/<ns>/<id>/v<version>` on `main` pointing to the commit introducing the release (preserving idempotent reruns and backfills per `docs/specs/development/manage-agent-plugins.md`).
- **Manifest ownership:** `generate_manifests.py` lists `workspace` in `GENERATED_ELSEWHERE` and never writes `skills/workspace/manifest.yaml`.
  - For `workspace`, the Workspace packager and stager write `bundle_versions`, `bundle_plugins`, and `plugins`, preserving earlier history. The publisher then runs `task manifest` in its Registry checkout and commits the regenerated marketplace files (`.claude-plugin/marketplace.json`, `.agents/plugins/marketplace.json`), as `manage-agent-plugins.md` ("Marketplace files" and "Publication") requires.
  - For other namespaces, the publisher authors `bundle_versions` and `bundle_plugins` next to `bundles`, and the generator preserves both sections while it regenerates `packages` and `plugins`.
- **Pre-merge vs. post-merge validation:** Pre-merge CI on `develop`/PRs validates staged artifacts, manifests, equivalence, and immutability against `origin/main`; post-merge release verification on `main` validates annotated tag creation and commit-SHA reachability.

### 4. Content Policy, Equivalence & Withdrawals (`PLUGIN_STRUCTURE.md` & `WITHDRAWN.yaml`)

- **Exact member-set equivalence:** Embedded plugin skills under `plugins/<ns>/<id>/v<version>/skills/` MUST match the exact published member set of the corresponding `bundle_versions` release by canonical `<namespace>/<skill>` ID, exact version, relative paths, file bytes, **and executable file modes**. The validator already compares each embedded skill with its published release; the comparison with the bundle's full member set is new.
- **Content policy (`PLUGIN_STRUCTURE.md`):** Regular files and directories only — no symlinks, gitlinks, path traversal, hooks, MCP servers, or LSP servers; maximum **256 files** and **10 MiB** total size.
- **Copilot overlay allowlist (User decision 2026-12-23):** Extend `PLUGIN_STRUCTURE.md` and `scripts/validate_registry.py` to explicitly allowlist `com.github.copilot/agents/*.md` (Markdown agent profiles only, subject to the same regular-file, size, and no-hooks/MCP/LSP rules) alongside `agents/*.md`.
  - Files sit directly under `com.github.copilot/agents/`, end in `.md`, are not executable, and use the same frontmatter allow-list as `agents/` (`name`, `description`, `model`, `tools`, `skills`). Any other entry under `com.github.copilot/` is rejected.
- **Manifest path values:** SKM requires each `skills` or `agents` path in a plugin manifest to exist inside the `skills/` or `agents/` directory respectively. The Registry checks only that paths are relative and normalized. Stage 2 adds SKM's rule so that a package accepted here is not refused at install.
- **Withdrawals (`WITHDRAWN.yaml`):** Follow `docs/specs/development/manage-agent-plugins.md` and `scripts/validate_registry.py` strictly, using the plugin coordinate `plugin:<ns>/<id>@<version>`:
  - Preserve immutable Git history and historical annotated tags.
  - Remove withdrawn live plugin directories from `main`, apply cascading withdrawals, and fall back vendor marketplace entries to the latest non-withdrawn release. When the only version of a plugin is withdrawn, remove the whole `plugins/<ns>/<id>/` directory, because a plugin package needs at least one version; its `bundle_plugins` keys stay.
  - Withdrawn member skills: historical `bundle_versions` keys stay. Each member of a historical release MUST either exist in the tree or be listed in `WITHDRAWN.yaml`. The greatest release MUST NOT contain a withdrawn member, so withdrawing a current member ships a new bundle release in the same change.
  - Keep historical `bundle_plugins` keys unchanged and auditable. `WITHDRAWN.yaml`, not a manifest marker, makes withdrawn releases ineligible for current delivery, search badges, and restoration (current `WITHDRAWN.yaml` governs eligibility, including for historical exact pins).

## Prerequisites and Rollout Order

1. Stages 1–3 are released through Registry `main` before Workspace emits `bundle_versions`, `bundle_plugins`, or an attached plugin. Until then the Registry rejects the new fields.
2. The SKM `com.github.copilot/agents/*.md` allowlist is released before any artifact containing the overlay is published. SKM `bd91194` refuses that directory.
3. An administrator creates the `plugin/**` tag ruleset required by `manage-agent-plugins.md` (A7) before the first plugin release. The repository rulesets query returned an empty list on 2026-12-27.
4. Each release to `main` adds at most one new version per plugin, as the validator already enforces.

The Registry tooling these stages extend (plugin validator, marketplace generator, and tag workflow) reached `main` through PR #99 (`020e0e7`). This change has not been released.

## Acceptance Criteria

Release evidence is tracked separately from local checks.

| ID | Criterion | Planned evidence |
| --- | --- | --- |
| AC-1 | `validate_registry.py` validates `bundle_versions` under the section 1 rules, `generate_manifests.py` preserves `bundle_versions` and `bundle_plugins` for the namespaces it generates and leaves `workspace` untouched, and existing schema-2 manifests stay valid. | Generator round-trip tests; validator tests for prerelease, `v`-prefixed, empty, duplicate, and orphaned entries and for a greatest-release mismatch; SKM reads of a fixture manifest at its declared minimum version and at the current release. |
| AC-2 | `validate_registry.py` validates ID-only `bundle_plugins`, rejecting unknown fields, missing `bundle_versions` keys, missing non-withdrawn plugin trees, and `enhancements` that are missing, extra, or unknown compared with the artifact. It enforces the overlay, path, and 256-file / 10-MiB rules in `PLUGIN_STRUCTURE.md`. | One negative test per rule, including a nested, non-Markdown, executable, or disallowed-frontmatter overlay file, another entry under `com.github.copilot/`, and a manifest path outside its area or missing from the tree. |
| AC-3 | Embedded plugin skills equal the exact published member set of the bundle release: canonical IDs, versions, relative paths, file bytes, and executable modes. | Validator tests for a missing member, an extra member, a wrong version, changed bytes, and a changed mode. |
| AC-4 | A changed or removed `bundle_versions` or `bundle_plugins` entry fails against the base ref. Withdrawals remove live directories and keep tags and history keys, cascade, fall back marketplace entries, and handle a plugin's only version and a withdrawn member as section 4 describes. | Base-ref tests for each changed or removed entry; withdrawal tests for the newest version, the only version, a historical member, and a current member with and without a new bundle release. |
| AC-5 | `plugins` always equals `latest`, and equals `toolkit_version` only when the current toolkit release has a non-withdrawn attachment. Pre-merge artifact validation and post-merge tag verification stay separate, and `task check` passes. | Validator tests for an attached release followed by a link-only release and for a withdrawn newest plugin; existing tag-workflow tests plus a live `main` run. |

## Implementation Status

As of 2026-12-28, at `develop` `1555b19`. Test names are in
`scripts/test_validate_registry.py` unless a file is named.

| ID | State | Evidence and gaps |
| --- | --- | --- |
| AC-1 | Released; compatibility open | `test_numeric_history_and_projection`; `test_preserves_authored_history_and_rejects_duplicate_keys` in `scripts/test_generate_manifests.py`. SKM 0.10.0, the production release, resolved the fixture. SKM 0.7.0, the minimum the `workspace` manifest declares, rejects `bundle_versions`. |
| AC-2 | Released | `test_attachment_contract`, `test_profile_projection_and_overlay_policy`, `test_manifest_paths_and_schema_stay_strict`. |
| AC-3 | Released | `test_attached_member_set` covers missing and extra members. Versions, bytes and modes rely on the existing embedded-skill identity check (A3 in `manage-agent-plugins.md`). |
| AC-4 | Released | `test_history_cannot_be_removed_changed_or_backfilled`, `test_no_late_attachment`, `test_cannot_invent_withdrawn_attachment`, `test_withdrawn_history_survives_member_replacement`. |
| AC-5 | Released; live run open | `test_workspace_link_only_and_withdrawn_latest`; `test_rejects_lightweight_tag_even_at_correct_commit` in `scripts/test_tag_plugin_releases.py`. A tag workflow run on `main` with a real plugin is pending. |

Prerequisites from [Prerequisites and Rollout Order](#prerequisites-and-rollout-order):

- Item 1 is met by #109.
- Item 2 no longer blocks the first toolkit plugin. Workspace #176 removed the
  Copilot overlay from the package, with the user's approval on 2026-12-28. The
  Registry still accepts the overlay from any publisher.
- Item 3 is met. Ruleset 30702315 has been active since 2026-12-28.

Open decision: whether to raise the Workspace `minimum_skm_version` from 0.7.0
to 0.10.0. Until it is raised, `skills/workspace/manifest.yaml` must not contain
`bundle_versions` or `bundle_plugins`.

## Affected Areas & Ordered Plan

1. **Stage 1 — `bundle_versions` history (`scripts/generate_manifests.py`, `scripts/validate_registry.py`, `scripts/test_*.py`):** Validate `bundle_versions`, including base-ref immutability, in all schema-2 namespace manifests. Preserve it in generated ones; `workspace` is written by its packager.
2. **Stage 2 — Content policy & withdrawal reconciliation (`PLUGIN_STRUCTURE.md`, `scripts/validate_registry.py`, `docs/specs/development/manage-agent-plugins.md`):** Allowlist `com.github.copilot/agents/*.md`, require manifest paths to exist inside their area, reconcile withdrawal rules for bundle members and `bundle_plugins`, and enforce exact member-set + executable-mode equivalence.
3. **Stage 3 — `bundle_plugins`, `enhancements`, & tag verification (`scripts/generate_manifests.py`, `scripts/validate_registry.py`, `.github/workflows/`, `docs/specs/development/manage-agent-plugins.md`):** Add ID-only `bundle_plugins` with base-ref immutability and derived `enhancements`, amend the `plugins` / `toolkit_version` rule, and separate pre-merge validation from post-merge tag verification.
4. **Stage 4 — Documentation (`README.md`, `VERSIONING.md`, `PLUGIN_STRUCTURE.md`):** Document `bundle_versions`, `bundle_plugins`, `enhancements`, and withdrawal eligibility.

If `manage-agent-plugins.md` is already in `done/` when Stage 2 or 3 starts, record the amendments here instead of rewriting completed history.

## Owner decisions

- B1. Keep the root manifest strict. Workspace must omit `$schema`.
- B2. Keep normalized paths. Workspace must emit `skills` in the Codex manifest.
- B3. Once a bundle has published history, append only greater release keys and attach plugins only with a new release. Initial history may include multiple releases.

## Risks

| Risk | Handling |
| --- | --- |
| A malformed `bundle_versions` history breaks bundle resolution for the whole namespace in released SKM. | The Stage 1 validator is at least as strict as SKM and is released before any publisher emits history. |
| **Tag window:** the tag is created after the merge to `main`, and SKM fails closed on a missing tag. Installs of a just-released attached bundle fail under `delivery: auto` until the tag workflow finishes. | Keep tagging immediate and backfillable. SKM is asked to confirm the behaviour (see actions). |
| A withdrawn plugin on the latest bundle release also fails closed under `auto`. | Ship a new bundle release with the withdrawal. Users can choose `delivery: links` meanwhile. |
| **File limit:** the Workspace plugin generated for 0.20.0 had 236 of the 256 allowed files, 213 of them in embedded skills. Without the Copilot overlay (Workspace #176) it has 227. | Workspace checks the limit while packaging. Raising it needs a coordinated Registry and SKM change. |

## Validation Gates

- `task check` (`task registry:check` against `origin/main` + `task test`).
- Integration into `develop` first, then release through `main` per `AGENTS.md`.

## Cross-Repository Re-Review

Performed on 2026-12-27 by Claude Opus 5.6 (Claude Code agents). This is an agent review, not a human or GitHub review. It compared spec text and read the current code; the only execution was of the Registry plugin validator against a generated Workspace package. "Resolved" below means resolved in spec text. Nothing is implemented.

### References

| Repository | Path | Commit |
| --- | --- | --- |
| `skills-yaml/skm` | `workspace/specs/backlog/workspace-toolkit/bundle-plugin-delivery.md` | `9b5d5a38aac818d4bc25bd2e4b6f7d9911de6f6f` (PR #97, open, no reviews) |
| `skills-yaml/skm` | `src/linker.rs`, `src/registry/plugin.rs` | `bd91194bed62133321c043c2179931b9b16658e7` (`development`); `src/linker.rs` also at `3a2e359` (`main`) |
| `skills-yaml/workspace` | `workspace/specs/backlog/developer-tooling/metapackage_plugin_alignment.md` | `dcff02b4f18375d51b52726b52f2892ff5666e09` (last content change; on `main` through PR #165, merge `9a500fd`, no GitHub reviews) |
| `skills-yaml/workspace` | `scripts/package_workspace_plugins.py`, `scripts/stage_workspace_registry_release.py`, `.github/workflows/publish-workspace-registry.yml`, `workspace/specs/development/developer-tooling/agent_plugin_distribution.md` | `5afdedc4d0087943c73d30d1e1c5e5842a8ad563` (`main`) |
| `skills-yaml/registry` | This spec, `manage-agent-plugins.md`, `PLUGIN_STRUCTURE.md`, `WITHDRAWN.yaml`, scripts | `afe0f0a` |
| `skills-yaml/registry` | Published `skills/workspace/manifest.yaml` | `a04debe5fe2648a28d40c3e00b1c87cc72a05669` (`main`) |

### Contract Comparison

"SKM" and "WS" cite numbered sections of the companion specs unless a file is named. "§" refers to this spec's contract sections.

| Point | Registry | SKM | Workspace | Result |
| --- | --- | --- | --- | --- |
| Field names and shape | §1, §2 | §2: same `bundle_plugins` shape, `id` + `enhancements` | Scope 5: same | Agree |
| Version inheritance | §2: release key | §2: release key | Scope 5: release key | Agree; numeric-only limit added in §1 |
| Path and tag | §2 | §2: same path and annotated tag | Scope 1: same path, Registry tags | Agree |
| Producer, manifest writer, tagger | §3 | §2: "schema-2 publishers" declare it; producer not named | Scope 1, 5: Workspace produces and stages | Fixed: §3 no longer says the Registry regenerates the `workspace` manifest |
| Member equivalence and modes | §4 | §3 | Scope 2 | Agree |
| Content limits | §4: 256 files / 10 MiB | §2; `plugin.rs` constants | Scope 3 | Agree |
| Manifest keys and path values | §4; `PLUGIN_MANIFEST_KEYS`, `validate_plugin_manifest` | `plugin.rs` `PluginManifest`, `validate_manifest` | `package_workspace_plugins.py` `manifest_documents` | Path rule fixed in §4; B1 and B2 open |
| Copilot overlay | §4 | §2 | Scope 3 | Decision agreed; detail added in §4; allowlists pending in Registry and SKM |
| Enhancements | §2 | §2: optional validated projection | Scope 4: optional validated metadata | Vocabulary and presence rule defined in §2; companions to adopt |
| Withdrawal | §4 | §2, §5: ledger governs, remove and links stay possible | Not covered; `agent_plugin_distribution.md` "Compatibility and Migration" defers to the ledger | Agree; member and only-version cases added in §4 |
| History preservation | §1 | §2 reads history; `linker.rs` `validate_manifest` | Scope 5: stager preserves it | Fixed: base-ref check added in §1; B3 open |
| Legacy compatibility | §1: no history means link-only | §2: same | Not stated | Agree |
| `plugins` projection | §2 | Not used | `agent_plugin_distribution.md` "Hosting, pinning and catalog" | Fixed: `toolkit_version` rule amended in Stage 3 |
| Staging and prerequisites | Prerequisites and Rollout Order | "Approval and Dependencies" | Status Rationale: waits for Registry Stages 1–3 | Agree; order made explicit here |
| Trusted origin | Not a Registry rule | §2: only `skills-yaml/registry` | Not stated | Agree; owned by SKM |

### Earlier Findings (R1–R10)

The original `gpt-6.3-astra` review text was not found in the three repositories. Meanings are inferred from the labels in the specs.

| Finding | Inferred meaning | State in spec text |
| --- | --- | --- |
| R1 | Global bundles | Resolved in SKM §4; no Registry part |
| R2 | Shared skill directories | Resolved in SKM §4; no Registry part |
| R3 | Copilot overlay allowlist | Resolved; §4 adds the file rules |
| R4 | Single producer and single release resolution | Resolved after the §3 ownership fix |
| R5 | ID-only association and history; lockfile migration in SKM | Partly open: history check added in §1, B3 undecided |
| R6 | Exact equivalence and trusted origin | Resolved |
| R7 | Enhancement metadata and lifecycle planning | Partly open: Registry rule defined in §2, companions must adopt it |
| R8 | Operation-aware withdrawal | Resolved in SKM §5; two SKM clarifications requested below |
| R9 | No description found in any of the three specs | **Open:** cannot be verified without the original review |
| R10 | Package limits | Resolved; file-limit headroom recorded under Risks |

### Actions for Other Repositories

Status on 2026-12-28. The lists below keep the 2026-12-27 wording.

- Workspace 1: `$schema`, the overlay and the README are fixed in #176
  (`31c9d29`). That change also dropped the Codex `skills` field, which B2
  requires, so the field must be restored as a normalized `skills` path. The
  validator does not reject its absence.
- Workspace 2, 3, 4 and 7 are open. Workspace 5 is open in the spec text.
  Workspace 6 is met by ruleset 30702315.
- SKM 1–4 are open. SKM 5 no longer blocks the first package, which has no
  overlay.

**`skills-yaml/workspace`**

1. The plugin package generated for 0.20.0 fails the Registry plugin validator on `$schema` (B1), `"./skills/"` (B2), the `com.github.copilot` directory (Registry Stage 2), and a README that lists none of the embedded `<ns>/<id>@<version>` coordinates. The README fix belongs to Workspace.
2. `publish-workspace-registry.yml` allows and commits changes only under `skills/workspace/`, `docs/namespaces/workspace.md`, and `README.md`, and never runs `task manifest`. It needs the plugin tree and both marketplace files. Its path trigger also omits `scripts/package_workspace_plugins.py`.
3. `parse_namespace_manifest` rejects `plugins`, `bundle_versions`, and `bundle_plugins`, and staging copies the generated manifest over the published one, which would drop history.
4. Toolkit 0.20.0 is published, so the spec's condition for a new 0.21.0 reservation is met.
5. `agent_plugin_distribution.md` cites `docs/specs/backlog/manage-agent-plugins.md`; that spec is in `docs/specs/development/`.
6. The publisher merges its own pull requests into Registry `develop` and `main`, so the tag ruleset must exist before it stages a plugin.
7. Adopt the `enhancements` vocabulary and presence rule.

**`skills-yaml/skm`**

1. Replace the 0.20.0 `bundle_plugins` example, because that release is published link-only.
2. Define what an exact pin does when a member skill of that historical bundle release is withdrawn.
3. Confirm that `delivery: auto` fails closed, rather than falling back to links, both for a tag that does not exist yet and for a withdrawn plugin on the latest release.
4. Adopt the `enhancements` vocabulary and presence rule.
5. Release the overlay allowlist, already planned there, before the first package that contains it.

## Lifecycle Events

- **2026-12-22:** Backlog spec drafted to pair with SKM `bundle-plugin-delivery.md` and Workspace `metapackage_plugin_alignment.md`.
- **2026-12-23:** Updated with `gpt-6.3-astra` cross-repo review fixes (R1–R7, R10) and user decisions (`com.github.copilot/agents/*.md` allowlist, ID-only `bundle_plugins` + `enhancements`).
- **2026-12-27:** Cross-repo re-review performed by Claude Opus 5.6 (Claude Code agents) against SKM `9b5d5a3` and `bd91194`, Workspace `dcff02b` and `5afdedc`, and Registry `afe0f0a`. Registry-side fixes applied; open decisions and companion actions listed. This is not a human or GitHub review.
- **2026-12-28:** Started development. The local SKM 0.10.0 add and install preview resolved both skills in an authoring-toolkit fixture containing both history fields. SKM 0.7.0 built from production commit `ce15050` rejected `bundle_versions` in both add and bundle add previews. AC-1 minimum-client compatibility remains open. Keep live manifests free of these fields pending a compatible client or a revised support floor.
- **2026-12-28:** Stages 1–4 integrated into `develop` through #108, merge commit `1555b193e7c9e072d783b74d3a2831c925a188e5`. Registry CI passed on the pull request (run 52405266433) and on `develop` (run 52405605974). GitHub holds no review of #108.
- **2026-12-28:** Confirmed that production SKM is 0.10.0 (`prod-latest`, commit `3a2e359`, published 2026-12-15). The #108 description calls 0.7.0 the production version; 0.7.0 is only the declared Workspace minimum.
- **2026-12-28:** Released through `main` in #109, merge commit `acbb5438da9855c6c57a97ae723f884e263dac4e`. Registry CI (run 52407152795) and Tag Plugin Releases (run 52407152776, nothing to tag) passed on `main`. GitHub holds no review of #109.
- **Pending:** the minimum SKM version decision, a live tag run with a real plugin, and the companion follow-ups.
