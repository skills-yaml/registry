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
  which generates the toolkit plugin and publishes it here.
- SKM: "Agent Plugin Installation"
  (`workspace/specs/backlog/agents/agent-plugin-support.md`), which installs
  plugins from this registry through each agent's native CLI.

All three must agree on:

- the package layout;
- coordinates, tags and version rules;
- the content policy;
- marketplace file locations;
- the rollout order.

## 1. Problem Statement

The registry publishes skills only. A plugin package bundles skills, agent
definitions and per-vendor manifests. Six coding agents can install plugins
natively, but each one needs the plugin committed to a git repository and,
for most of them, listed in that agent's marketplace file. The list below was
observed during the Workspace plugin research on 2026-12-14:

| Agent | Plugin manifest | Marketplace file it reads |
| --- | --- | --- |
| Claude Code | `.claude-plugin/plugin.json` | `.claude-plugin/marketplace.json` |
| Copilot CLI | root `plugin.json`, `.github/plugin/` or `.claude-plugin/` | `.claude-plugin/marketplace.json` |
| Codex | `.codex-plugin/plugin.json` | `.agents/plugins/marketplace.json` |
| Gemini CLI | `gemini-extension.json` | None. It installs from a git URL (optionally with `--ref`) or from a local path |
| Antigravity | `plugin.json` | Not yet confirmed |
| Cursor | `.cursor-plugin/plugin.json` or root `plugin.json` | Not yet confirmed |

Whether these marketplaces resolve relative subdirectory sources, and whether
they can be registered at a fixed commit, is untested. See open questions 2
and 3.

The registry currently has no place for plugin packages. It also has no
plugin validation, no plugin immutability and no marketplace files. A
separate hosting repository would duplicate the registry's existing review,
CI, immutability and withdrawal rules, and its `develop` → `main` release
path.

## 2. Goals and Non-Goals

### Goals

- Add a plugin package type, with append-only exact-version directories under
  the same immutability, withdrawal and branch rules as skills.
- Enforce a closed, allow-list content policy for plugins in `task check` and
  CI.
- Generate vendor marketplace files from the package folders, and fail CI
  when they are stale.
- Give every released plugin version a resolvable immutable reference: a
  release tag and its commit.
- Record plugins in namespace manifests, so that SKM and the website can
  discover them.
- Accept Workspace toolkit plugin releases through the existing generated
  publication pull requests to `develop`.

### Non-Goals

- Generating plugin packages. Workspace builds its own toolkit plugin.
- Installing plugins. That belongs to the SKM companion spec.
- Hooks, MCP servers, LSP servers, apps, commands, settings, binaries or
  install scripts. The content policy rejects them, and relaxing it needs its
  own security-reviewed spec.
- Submitting to vendor-curated marketplaces (Anthropic, OpenAI, Cursor,
  awesome-copilot).
- Changing existing skill packages, skill aliases or skill validation rules.

## 3. Proposed Design

### Package layout

```text
plugins/<namespace>/<plugin-id>/
  v<semver>/                    # immutable exact version, the published unit
    plugin.json                 # Agent Plugins 1.0.0 manifest
    .claude-plugin/plugin.json  # optional per-vendor manifests
    .codex-plugin/plugin.json
    gemini-extension.json
    skills/<skill-id>/          # embedded skills, see the content policy
    agents/                     # optional rendered agent definitions
    README.md
  latest -> v<semver>           # symlink alias, like skills; marketplaces never use it
```

Plugin packages differ from skill packages:

- They have no `default` alias.
- They have no root or current payload; only exact-version directories and
  `latest` exist.
- The validator and the generator (`current_packages`) treat them as their
  own type and do not reuse the skill package paths.

Naming and version rules:

- `<namespace>` reuses the skill namespaces.
- `<plugin-id>` follows `NAME_PATTERN` and is at most 64 characters.
- Every manifest that is present declares `name` equal to `<plugin-id>` and
  `version` equal to the directory's semver.
- The existing `MAX_PACKAGE_FILES` and `MAX_PACKAGE_BYTES` limits apply per
  plugin version.
- Symlinks inside a version directory are rejected, as they already are for
  skill packages.

### Content policy (allow-list)

`PLUGIN_STRUCTURE.md` holds the policy, and SKM's refusal list references it.
Anything not allowed below fails validation:

1. **Manifest keys.** Each vendor manifest has an allow-list of descriptive
   keys (name, version, description, author, homepage, repository, license,
   keywords), plus the path keys for `skills` and `agents`. Every other key
   fails. Examples: `hooks`, `mcpServers`, `lspServers`, `commands`, `apps`,
   `settings`, `excludeTools`, `contextFileName`.
2. **Path values.** Every path value is relative, normalized and inside the
   version directory. `..` segments, absolute paths and URLs fail.
3. **Files and directories.** Allowed: the manifests above, `README.md`,
   `LICENSE`, `skills/` and `agents/`. Failing examples: `commands/`,
   `hooks/`, `bin/`, `settings.json`, `mcp.json`, `.mcp.json`, `.app.json`.
4. **Agent definitions.** Files under `agents/` are Markdown or YAML. Their
   frontmatter is limited to an allow-list (name, description, model, tools,
   skills). Fields such as `hooks`, `mcpServers` and `permissionMode` fail.
5. **Embedded skills.** Each `skills/<id>/` must be byte-identical, file modes
   included, to a published exact skill version under
   `skills/<namespace>/<id>/v<version>/`. The version is read from the
   embedded `SKILL.md` (`metadata.skm-version`, or the legacy top-level
   `version`, as `parse_release` already reads it). That version must exist
   on the same branch, either already released or staged in the same pull
   request. The plugin README lists each embedded skill coordinate, and the
   validator checks that this list matches. Embedded
   skills therefore carry exactly what skill links already deliver, including
   agent-invoked `scripts/` that `SKILL_STRUCTURE.md` requires to be
   executable. Skill provenance, integrity and frontmatter rules, including
   the `workspace` namespace's `skm-*` metadata, are enforced once on the
   referenced skill version, never re-derived inside the plugin. This is the
   only path by which helper scripts can enter a plugin. Executable files
   anywhere else fail.

### Release tags and pinning

- Releasing a plugin version to `main` creates the annotated tag
  `plugin/<namespace>/<plugin-id>/v<semver>` on the first `main` commit that
  contains that version.
- Each release to `main` may add at most one new version per plugin.
  Otherwise two versions would share a tag commit, and at that commit the
  marketplace would list only the newer one. The validator enforces this
  against `origin/main`.
- A new `.github/workflows/tag-plugin-releases.yml` creates the tags:
  - It runs on pushes to `main`, with `contents: write` limited to that job.
    The CI workflow stays read-only.
  - Reruns are idempotent: an existing tag on the expected commit is a no-op,
    and a tag on any other commit fails the run.
  - A manual dispatch backfills missed tags onto the commit that added each
    version, never onto the current head.
- An administrator sets up a repository ruleset before the first release. It
  lets the workflow create `plugin/**` tags and blocks updating or deleting
  them for everyone, including the workflow.
- A tag and its commit SHA form the pin for one exact version. Older versions
  stay installable by tag, even after the marketplace entry has moved on.
- Reproducible installs must pin a tag and SHA, and SKM refuses agents that
  cannot pin. A person who registers `skills-yaml/registry` by hand without a
  ref follows production `main`. They get only released versions, but no
  pin. The README labels this as unpinned.

### Marketplace files

`scripts/generate_manifests.py` (`task manifest`) writes the root vendor
marketplace files:

- `.claude-plugin/marketplace.json`, for Claude Code and Copilot;
- `.agents/plugins/marketplace.json`, for Codex;
- Cursor and Antigravity catalogs, once open question 2 confirms their
  formats.

Each entry points at the newest exact version directory that has not been
withdrawn, never at `latest`. Plugin marketplaces are generated for every
namespace. They are not covered by the skill manifests' `GENERATED_ELSEWHERE`
exception.

`validate_registry.py` compares the committed marketplace files with the
generated output and fails when they differ. This puts freshness inside
`task registry:check` and CI. Today `generate_manifests.py --check` is not
part of `task check`, so this check is new.

Ownership: the Workspace publisher runs the registry's `task manifest` in its
registry checkout and commits the result in the generated pull request.
Registry CI then rejects any stale file.

### Namespace manifest

Namespace manifests gain an optional `plugins` map from plugin id to the
current version, for example `workspace-toolkit: "0.20.0"`.

This requires changes:

- In the registry, the allowed-key set in `validate_registry.py`
  (`allowed = {...}`) and `AUTHOR_KEYS` in `generate_manifests.py`.
- A new check that each `plugins` value equals the plugin's `latest` target.
- A namespace may contain only plugins. The current "must not exist without
  namespace packages" rule in `validate_namespace_manifest` is relaxed to
  "without namespace packages or plugins".
- For the `workspace` namespace, a check that the value equals
  `toolkit_version`.
- In Workspace, its packager writes the `plugins` entry, because it generates
  the `workspace` manifest.

SKM's `NamespaceManifest` does not deny unknown fields, so released SKM
ignores the key. A5 confirms this from the declared `minimum_skm_version`
(0.7.0) onwards. The manifest `schema_version` stays 2.

### Withdrawal

Plugin coordinates use the form `plugin:<namespace>/<plugin-id>@<version>`.

Supporting them requires changes:

- `DEPENDENCY_PATTERN`, or a separate plugin pattern, for ledger entries.
- `split_coordinate`, the removed-from-tree check and `withdrawn_roots`,
  which must build `plugins/...` paths.
- The immutability check, which runs `ls-tree` over `skills` only today and
  must also cover `plugins`.

These changes are additive, and `WITHDRAWN.yaml` stays at `schema_version: 1`.

Withdrawals cascade. Withdrawing a skill version requires withdrawing, in the
same change, every plugin version that embeds it. Otherwise the withdrawn
content would stay published inside an immutable plugin. The validator fails
a skill withdrawal that leaves an embedding plugin version in the tree.
A withdrawn version is removed from the tree, and the marketplace entry falls
back to the previous version. Its tag stays as history, and SKM refuses it
through the ledger.

### Publication

- Workspace's generated publication pull request stages the plugin version
  directory, the `latest` alias, the regenerated marketplace files and the
  namespace manifest entry. They come from the same source revision as the
  embedded skills, which are staged in the same pull request.
- The pull request targets `develop` and must pass registry CI. Releasing
  `develop` to `main` publishes the plugin and creates its tag. A plugin that
  has reached only `develop` is not released.

### Documentation

- `README.md` gains a "Plugins" section with native install commands and
  pinning guidance.
- `VERSIONING.md` covers plugin versions and tags.
- A new `PLUGIN_STRUCTURE.md` holds the package contract and the content
  policy.
- `docs/tech/project_structure.md` records `plugins/`, the marketplace files
  and the tag workflow.

## 4. Affected Areas

- `scripts/validate_registry.py`, `scripts/generate_manifests.py` and their
  tests
- `Taskfile.yml` and `.github/workflows/ci.yml`: native validators where
  installable; `--check` coverage
- `.github/workflows/tag-plugin-releases.yml` (new)
- `WITHDRAWN.yaml` format notes, `README.md`, `VERSIONING.md`,
  `PLUGIN_STRUCTURE.md` (new) and `docs/tech/project_structure.md`
- Repository tag-protection ruleset (an administrator prerequisite, not code)

## 5. Verification and Acceptance Criteria

| # | Criterion | Evidence |
| --- | --- | --- |
| A1 | A valid fixture plugin passes `task check`. Fixtures with a mismatched name or version, a bad `latest`, an internal symlink or an over-limit tree each fail with a specific error. | `scripts/test_validate_registry.py` cases |
| A2 | Every content-policy rule fails on a fixture that violates it. Fixtures cover each rejected manifest key, a `..` or absolute path, `commands/`, `settings.json`, `.app.json`, a rejected agent frontmatter field, and an executable file outside an embedded skill. | One negative test per vector |
| A3 | An embedded skill that differs from its referenced published skill version, or that references no published version, fails validation. | Validator tests |
| A4 | A changed or removed exact plugin version fails against `origin/main` unless `WITHDRAWN.yaml` records it under its `plugin:` coordinate. After withdrawal, the marketplace entry falls back to the previous version. A skill withdrawal that leaves an embedding plugin version in the tree fails. A branch that adds two new versions of one plugin relative to `origin/main` fails. | Immutability, cascade and release-cardinality tests plus generator tests |
| A5 | `task manifest` writes marketplace entries that point at exact version directories, and a stale committed marketplace file fails `task registry:check`. | `scripts/test_generate_manifests.py` and validator tests |
| A6 | Namespace manifests list plugins with values checked against `latest` (and against `toolkit_version` for `workspace`). A namespace with only plugins validates. SKM 0.7.0 and the current SKM read a fixture manifest that contains `plugins` without error. | Manifest tests plus `skm` reads |
| A7 | A release to `main` that adds a plugin version creates its tag on the commit that added the version. A rerun is a no-op. A backfill dispatch tags the adding commit. Moving or deleting the tag is refused, including for the workflow. | Workflow runs plus a ruleset check |
| A8 | After the first toolkit plugin release, a clean install from this registry for each agent that open questions 2 and 3 confirm loads a plugin skill. The install is pinned by tag or SHA. | Native install record linked from the Workspace evidence record |
| A9 | Existing skill packages, aliases and manifests are unchanged apart from the new `plugins` entries. | `task check` plus the release pull request diff |

## 6. Implementation Plan

1. Content policy, layout validation and the embedded-skill identity check
   (A1–A3).
2. Withdrawal and immutability coverage for `plugins/` (A4).
3. Marketplace generation and the freshness check (A5).
4. The namespace manifest `plugins` map (A6).
5. The tag workflow and the ruleset prerequisite (A7).
6. Documentation.
7. After Workspace publishes, native installs (A8, A9).

## 7. Validation Gates

- `task check`, which runs `task registry:check` and `task test`. It must
  pass for every step, with new tests per criterion.
- Native validators (`claude plugin validate`, `gemini extensions validate`,
  `agy plugin validate --strict`) run in CI where they are installable.
  Missing runtimes are reported as skipped, never as passed.
- A7 and A8 run outside unit tests. Their records go into this spec when it
  moves to `done`.

## 8. Integration And Release

The spec moves to `development` once its open questions are resolved. It
moves to `done` only after it is merged to `develop` and then released through
`main`, with both events recorded with commit SHAs and CI runs.

Rollout order:

1. Registry validator, generator, tag workflow and docs (this spec).
2. Workspace generator and publisher changes.
3. The first generated toolkit plugin release to `develop`, then to `main`.
4. SKM installation against the released registry.

## 9. Risks and Mitigations

| Risk | Mitigation |
| --- | --- |
| A vendor marketplace cannot resolve subdirectory sources, or cannot be registered at a fixed ref | Open questions 2 and 3. README support claims are limited to the agents confirmed in A8. |
| A plugin smuggles executable behavior | A closed allow-list (A2). Scripts enter only through published skills (A3). Relaxing the policy needs its own security-reviewed spec. |
| Marketplace files drift from package folders | Freshness check in `task registry:check` (A5) |
| A release tag is moved or deleted | Tag-protection ruleset (A7). Consumers also lock the commit SHA. |
| The repository grows from full plugin copies per version | Package limits per version. Deduplicating embedded skills is deferred until size becomes a problem. |
| Consumers who track `main` receive updates without asking | README pinning guidance. SKM pins a tag and SHA by default. |

## 10. Open Questions

| # | Question | Default if not answered | Blocks |
| --- | --- | --- | --- |
| 1 | Can Gemini CLI install an extension from a repository subdirectory? | No. Install from a local checkout of the exact version directory, without `--ref`. | Gemini install docs |
| 2 | Do the Claude Code, Codex, Copilot, Cursor and Antigravity marketplaces accept relative subdirectory sources, and which catalog files do Cursor and Antigravity need? | Generate only the formats that native tests confirm | Marketplace generation for each agent; A8 |
| 3 | Which CLIs can register a marketplace at a tag or commit SHA? | An agent that cannot is unsupported for pinned installs; SKM refuses it and the README documents only an explicitly unpinned manual install | A8; SKM pinning |
| 4 | Is the `plugin/<ns>/<id>/v<ver>` tag form acceptable for every CLI that takes a ref? | Yes, unless a native test rejects slashes in refs | A7, A8 |

## Memory Impact

Status: pending

Rationale: Proposal only. When delivered, record in `agents/memory/` the
decision that the registry hosts plugins, the tag convention and the content
policy.
