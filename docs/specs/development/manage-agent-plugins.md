# Spec: Manage Agent Plugins In The Registry

Status: Development

Purpose: Let the registry host, validate, version and catalog multi-agent
plugin packages next to skills, so that agents can install them natively and
SKM can install them reproducibly.

Status rationale: Accepted proposal written on 2026-12-15 at the user's
request ("add also to the registry the management of plugins"). This request
also settles the hosting question in both companion specs: the registry hosts
the plugins. S2-T0 resolved Q1–Q4 through isolated native probes and the
specified defaults. Registry validation, generation, release tagging, and
documentation were integrated into `develop` through #98 and released through
`main` in #99 (§8). The hardening rules H1–H4 (§3) were released in #106, and
the tag ruleset is active. Bundle attachment rules were
released in #109. No plugin package has been released, and
the live evidence for A7–A9 is pending.

## Companion Specifications

This specification is the registry part of one coordinated change:

- Workspace: "Multi-Agent Plugin Distribution for the Workspace Toolkit"
  (`workspace/specs/development/developer-tooling/agent_plugin_distribution.md`),
  which generates the toolkit plugin and publishes it here.
- SKM: "Agent Plugin Installation"
  (`workspace/specs/development/agents/agent-plugin-support.md`), which installs
  plugins from this registry through each agent's native CLI.

All three must agree on:

- the package layout;
- coordinates, tags and version rules;
- the content policy;
- marketplace file locations;
- the rollout order.

## 1. Problem Statement

The registry publishes skills and is preparing to publish its first plugin
release. A plugin package bundles skills, agent definitions and per-vendor
manifests for Git-based distribution. The table shows the install sources
tested in §10.

| Agent | Plugin manifest | Registry install source |
| --- | --- | --- |
| Claude Code | `.claude-plugin/plugin.json` | `.claude-plugin/marketplace.json` with a relative source |
| Copilot CLI | root `plugin.json`, `.github/plugin/` or `.claude-plugin/` | `.claude-plugin/marketplace.json` with a relative source |
| Codex | `.codex-plugin/plugin.json` | `.agents/plugins/marketplace.json` with a relative source |
| Gemini CLI | `gemini-extension.json` | Local checkout of the exact version directory, without `--ref` |
| Antigravity | `plugin.json` | Relative catalog sources rejected |
| Cursor | `.cursor-plugin/plugin.json` or root `plugin.json` | Catalog probing blocked by authentication |

A separate hosting repository would duplicate the registry's existing review,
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
- A plugin ID is unique across all namespaces (H1). Both marketplaces name an
  entry by its plugin ID alone, so `<plugin-id>@skills-yaml` would otherwise be
  ambiguous. The generator refuses to write such a catalog, and the validator
  reports both coordinates.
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
   `LICENSE`, `skills/`, `agents/` and direct Markdown profiles under `com.github.copilot/agents/`. Failing examples: `commands/`,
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
  - A failure for one tag does not stop the others (H4). The run processes
    every version, reports every error and then fails. A protected tag cannot
    be moved, so stopping early would block all later tags permanently.
  - A manual dispatch backfills missed tags onto the commit that added each
    version, never onto the current head.
- An administrator sets up a repository ruleset before the first release. It
  lets the workflow create `plugin/**` tags and blocks updating or deleting
  them for everyone, including the workflow. The ruleset targets tags with the
  pattern `refs/tags/plugin/**/*`, has only the `update` and `deletion` rules,
  and has an empty bypass list. In ruleset patterns `*` does not cross `/`, so
  a bare `plugin/**` must not be relied on for these multi-segment tags. A
  `creation` rule would block the workflow and is left out on purpose.
- A tag and its commit SHA form the pin for one exact version. A verified
  pinned install can use the tag of an older version after the marketplace
  entry has moved on. Keep the slash-separated tag format (Q4).
- SKM requires both the tag and its commit SHA for reproducible installs and
  refuses unsupported or unverified pinned marketplace installs (Q3).
  Until pinned installation is verified, the README documents only
  explicitly unpinned manual registration of the confirmed catalogs from
  production `main`. Gemini uses a local checkout of the exact version
  directory (Q1).

### Marketplace files

`scripts/generate_manifests.py` (`task manifest`) writes the root vendor
marketplace files:

- `.claude-plugin/marketplace.json` for Claude Code and Copilot.
- `.agents/plugins/marketplace.json` for Codex.

Both use relative sources (Q2). Omit Cursor and Antigravity catalogs.
Gemini uses the package directory directly.

Each entry points at the newest exact version directory that has not been
withdrawn, never at `latest`. Plugin marketplaces are generated for every
namespace. They are not covered by the skill manifests' `GENERATED_ELSEWHERE`
exception.

`validate_registry.py` compares the committed marketplace files with the
generated output and fails when they differ. `task registry:check` runs this
freshness check locally and in CI through `task check`.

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
- A namespace manifest that exists lists every current plugin of that
  namespace, including in `workspace` (H2). The `plugins` map stays optional
  only for a namespace without plugins, and a namespace without a manifest
  still needs none.
- A namespace may contain only plugins. The current "must not exist without
  namespace packages" rule in `validate_namespace_manifest` is relaxed to
  "without namespace packages or plugins".
- For Workspace manifests without history, retain the `toolkit_version` check.
  With history, enforce it for current non-withdrawn attachments only.
  See [bundle releases](bundle-attached-plugin-releases.md).
- In Workspace, its packager writes the `plugins` entry, because it generates
  the `workspace` manifest.

SKM's `NamespaceManifest` does not deny unknown fields, so released SKM
ignores the key. A5 confirms this from the declared `minimum_skm_version`
(0.7.0) onwards. The manifest `schema_version` stays 2.

### Withdrawal

Plugin coordinates use the form `plugin:<namespace>/<plugin-id>@<version>`.

The validator uses plugin coordinates to check that the corresponding exact
directories have been removed from the tree. The immutability check covers
both `skills/` and `plugins/`. `WITHDRAWN.yaml` stays at `schema_version: 1`.

Ledger entries are permanent (H3). The validator reads the ledger from the
base ref and fails when a coordinate recorded there is missing from the current
ledger. Without this check, a withdrawn version could be published again with
different content while its old tag still pointed at the old bytes. A base ref
without a ledger is accepted. A base ledger that cannot be read or parsed fails
validation.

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
- `Taskfile.yml` and `.github/workflows/ci.yml`: existing `task check` entry
  points for Python validation, marketplace freshness, and tests
- `.github/workflows/tag-plugin-releases.yml` (new)
- `WITHDRAWN.yaml` format notes, `README.md`, `VERSIONING.md`,
  `PLUGIN_STRUCTURE.md` (new) and `docs/tech/project_structure.md`
- Repository tag-protection ruleset (an administrator prerequisite, not code)

## 5. Verification and Acceptance Criteria

| # | Criterion | Evidence |
| --- | --- | --- |
| A1 | A valid fixture plugin passes `task check`. Fixtures with a mismatched name or version, a bad `latest`, an internal symlink, an over-limit tree or a plugin ID that another namespace already uses each fail with a specific error. | `scripts/test_validate_registry.py` cases |
| A2 | Every content-policy rule fails on a fixture that violates it. Fixtures cover each rejected manifest key, a `..` or absolute path, `commands/`, `settings.json`, `.app.json`, a rejected agent frontmatter field, and an executable file outside an embedded skill. | One negative test per vector |
| A3 | An embedded skill that differs from its referenced published skill version, or that references no published version, fails validation. | Validator tests |
| A4 | A changed or removed exact plugin version fails against `origin/main` unless `WITHDRAWN.yaml` records it under its `plugin:` coordinate. After withdrawal, the marketplace entry falls back to the previous version. A skill withdrawal that leaves an embedding plugin version in the tree fails. A branch that adds two new versions of one plugin relative to `origin/main` fails. A branch that drops a ledger entry recorded on `origin/main` fails. | Immutability, cascade and release-cardinality tests plus generator tests |
| A5 | `task manifest` writes marketplace entries that point at exact version directories, and a stale committed marketplace file fails `task registry:check`. | `scripts/test_generate_manifests.py` and validator tests |
| A6 | Namespace manifests list plugins with values checked against `latest` (and against `toolkit_version` for Workspace under the namespace rules above). An existing manifest that omits a current plugin fails. A namespace with only plugins validates. SKM 0.7.0 and the current SKM read a fixture manifest that contains `plugins` without error. | Manifest tests plus `skm` reads |
| A7 | A release to `main` that adds a plugin version creates its tag on the commit that added the version. A rerun is a no-op. A backfill dispatch tags the adding commit. A failed tag does not stop the remaining tags, and the run still fails. Moving or deleting the tag is refused, including for the workflow. | Workflow runs plus a ruleset check |
| A8 | After the first toolkit plugin release, a clean install from this registry for each agent with a confirmed catalog (Q2) and verified pinned registration (Q3) loads a plugin skill. The install is pinned by tag or SHA. | Native install record linked from the Workspace evidence record |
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

- CI runs `task check`, which enforces Python registry validation and
  marketplace freshness through `task registry:check` and runs the test suite
  through `task test`.
- Native checks are supplemental. In Q2, `claude plugin validate` failed to
  start its check even though native registration and installation succeeded.
  Antigravity's strict validator rejected the tested relative catalog sources.
- A7 still requires live workflow runs and a refused tag move and deletion. The
  `plugin/**` ruleset is active (§8). A8 native installs and the A9 release diff are also pending.

### Validation Evidence

| Criteria | Evidence |
| --- | --- |
| A1–A3 | `9990101` added layout, content policy, and embedded-skill identity validation with regression tests. |
| A4 | `0666737` added immutability, withdrawals, cascading withdrawal checks, and release cardinality tests. |
| A5–A6 | `20d7cf0` added generated catalogs, freshness checks, namespace manifest support, and tests. The supplied manifest-read probe passed with SKM 0.7.0 and 0.10.0. |
| A7 | `bce2526` added release tagging and tests for the adding commit, idempotent reruns, mismatched tags, and backfill. |

On 2026-12-17, `task check` validated 29 packages and 474 exact releases
against `origin/main` and passed all 82 tests.

On 2026-12-27, a review of the released range `62c9f06..5cde6c9` led to rules
H1–H4 and eight new tests. Seven failed against the scripts at `5cde6c9` and
passed after the fixes. The eighth, which adds a ledger entry (H3), is an
acceptance check and passed before and after:

| Rule | Evidence |
| --- | --- |
| H1 (A1, A5) | `728bdac`: generator and validator tests for a plugin ID shared by two namespaces. |
| H2 (A6) | `728bdac`: validator tests for `workspace` and other manifests that omit a current plugin. |
| H3 (A4) | `17bc918`: tests that reject removed ledger entries and report an unreadable base ledger. A separate acceptance check confirms that adding an entry is still allowed. |
| H4 (A7) | `6b7e5bf`: a tagging test with a mismatched tag and a refused tag that sort before valid new ones. |

`task check` on that branch validated 30 packages and 499 exact releases
against `origin/main` (`a04debe`) and passed all 90 tests.

## 8. Integration And Release

| Event | Evidence |
| --- | --- |
| Spec integrated into `develop` | #96, merged 2026-12-17T10:38:02Z as `cdd1747cc2c8fca71c5d692b7c47d881f0be3770`. Registry CI passed on the pull request (run 49499755918) and on `develop` (run 50033403548). |
| Registry tooling integrated into `develop` | #98, merged 2026-12-17T17:32:55Z as `5cde6c9320a0f2587792e25682d63f50cb081e7c`. Registry CI passed on the pull request (run 50071884533) and on `develop` (run 50115080242). |
| Registry tooling released through `main` | #99, merged 2026-12-27T21:29:26Z as `020e0e7a557ca9e9af19cf8a637945e27f9d2eee`. Registry CI passed on the pull request (run 52174150272) and on `main` (run 52174277513). Tag Plugin Releases passed with nothing to tag (run 52174277455). |
| Hardening rules H1–H4 integrated into `develop` | #103, merged 2026-12-27T22:59:10Z as `67b9d00b005d7bc50decfc04b7f58a8e253d0ec4`. Registry CI passed on the pull request (run 52184634804) and on `develop` at `f3e94a9` (run 52184819381). |
| Hardening rules H1–H4 released through `main` | #106, merged 2026-12-28T13:05:48Z as `0b3142f0150e010e35518e029e6fca1a2895d285`. Registry CI passed on the pull request (run 52295354160) and on `main` (run 52301095670). Tag Plugin Releases passed with nothing to tag (run 52301095713). |
| Tag protection configured | On 2026-12-28, ruleset 30702315 "Protect plugin release tags" became active for `refs/tags/plugin/**/*`. It refuses updates and deletions and has no bypass actors. |
| Bundle attachment amendments integrated into `develop` | #108, merged 2026-12-28T23:09:27Z as `1555b193e7c9e072d783b74d3a2831c925a188e5`. Registry CI passed on the pull request (run 52405266433) and on `develop` (run 52405605974). See [bundle releases](bundle-attached-plugin-releases.md#implementation-status). |
| Bundle attachment amendments released through `main` | #109, merged 2026-12-28T23:19:33Z as `acbb5438da9855c6c57a97ae723f884e263dac4e`. Registry CI passed on `main` (run 52407152795). Tag Plugin Releases passed with nothing to tag (run 52407152776). |

GitHub holds no review of #96, #98, #99, #103, #106, #108 or #109.

Pending:

- The first plugin release, and with it live evidence for A7, A8 and A9. No
  `plugins/` directory exists on `main`, so no plugin has been released.

The spec moves to `done` only after it is merged to `develop` and then
released through `main`, with both events recorded with commit SHAs and CI
runs.

Rollout order:

1. Registry validator, generator, tag workflow and docs (this spec).
2. Workspace generator and publisher changes.
3. The first generated toolkit plugin release to `develop`, then to `main`.
4. SKM installation against the released registry.

## 9. Risks and Mitigations

| Risk | Mitigation |
| --- | --- |
| A vendor marketplace cannot resolve subdirectory sources, or pinned registration is unsupported or unverified | Generate only the catalogs confirmed in Q2. SKM refuses unverified or unsupported pins (Q3). README pinned support claims are limited to the agents confirmed in A8. |
| A plugin smuggles executable behavior | A closed allow-list (A2). Scripts enter only through published skills (A3). Relaxing the policy needs its own security-reviewed spec. |
| Marketplace files drift from package folders | Freshness check in `task registry:check` (A5) |
| A release tag is moved or deleted | Tag-protection ruleset (A7). Consumers also lock the commit SHA. |
| The repository grows from full plugin copies per version | Package limits per version. Deduplicating embedded skills is deferred until size becomes a problem. |
| Consumers who track `main` receive updates without asking | README pinning guidance. SKM pins a tag and SHA by default. |

## 10. Resolved Questions

The probes ran with disposable homes and configuration under `/tmp`, using
no user credentials. Here `$repo` is the fixture root,
`$pkg` is `$repo/plugins/workspace/probe/v1.0.0`, and the fixture skill
contains `REGISTRY_PROBE_100`. The fixture and CLI state were removed.

| Version command | Output version |
| --- | --- |
| `gemini --version` | 0.74.0 |
| `claude --version` | 2.1.351 (Claude Code) |
| `copilot --version` | GitHub Copilot CLI 1.0.128 |
| `codex --version` | codex-cli 0.178.0 |
| `cursor-agent --version` | 2026.12.15-99da7c2 |
| `agy --version` | 1.5.32 |

### Q1 — Gemini repository subdirectories

`gemini extensions install --help` advertises a Git URL or local path and
`--ref` for Git. It shows no repository subdirectory selector.
`gemini extensions install "$pkg" --consent` first exited 1 at the folder
trust prompt. Repeating it with `y` on standard input succeeded.
`gemini extensions list` showed local extension `probe` at 1.0.0 and its
skill. The installed skill contained the marker. Use the local checkout of
the exact version directory without `--ref`.

### Q2 — Relative marketplace sources

Claude Code and Copilot used `"source": "./plugins/workspace/probe/v1.0.0"`
in `.claude-plugin/marketplace.json`. Codex used
`"source": {"source": "local", "path": "./plugins/workspace/probe/v1.0.0"}`
in `.agents/plugins/marketplace.json`.

- `claude plugin validate --help` advertised manifest validation.
  `claude plugin validate "$repo/.claude-plugin/marketplace.json"` and
  `claude plugin validate --json "$repo/.claude-plugin/marketplace.json"`
  exited 1 with “couldn't start the check.” The JSON report attributed this
  to the validator. `claude plugin marketplace add "$repo"` and
  `claude plugin install probe@probe-market` succeeded and the installed skill
  contained the marker.
- `copilot plugin install --help` advertised marketplace installs and the
  separate direct `owner/repo:path` form. `copilot plugin marketplace add "$repo"`
  and `copilot plugin install probe@probe-market` succeeded. Copilot reported
  one installed skill, loaded directly from `$pkg`.
- `codex plugin add --help` advertised installation by marketplace selector.
  `codex plugin marketplace add "$repo"` and `codex plugin add probe@probe-market`
  initially failed because the temporary Codex config directory was missing.
  With the directory created, both succeeded and the installed skill contained
  the marker.
- `cursor-agent plugin --help` listed marketplace commands and
  `cursor-agent plugin marketplace add --help` advertised a Git URL.
  `cursor-agent plugin marketplace add "$repo"` with the candidate
  `.cursor-plugin/marketplace.json` exited 1 with “Authentication required”
  before catalog verification.
- `agy plugin validate --help` documented validation of a catalog at an
  explicit path. `agy plugin validate "$repo/.claude-plugin/marketplace.json" --strict --json`
  rejected the string source. The same command with
  `"$repo/.agents/plugins/marketplace.json"` rejected the object source
  because it had no URL. `agy plugin validate "$repo/marketplace.json" --strict --json`
  rejected both the relative and `file://` values of `source.url` as “not
  https.” Each validation exited 1 with an empty plugin list. No required
  catalog location was established.

Generate the two catalog files confirmed above. Omit Cursor and Antigravity
catalogs.

### Q3 — Pinned marketplace registration

`codex plugin marketplace add --help` advertises `--ref` and
`cursor-agent plugin marketplace add --help` advertises `--git-ref` for a
branch, tag or commit. Neither `claude plugin marketplace add --help` nor
`copilot plugin marketplace add --help` advertises ref syntax.
`agy plugin --help` lists installation, import, validation and link
generation, with no marketplace registration or pin syntax.
`agy plugin install --help`, `agy plugin link --help` and
`agy plugin import --help` treated `--help` as an argument and returned no
additional syntax.

The ref probes used an offline Git clone without committing the fixture.
`git clone --shared --no-checkout "$worktree" "$tmp/git-source"` cloned the
existing registry, and `git -C "$tmp/git-source" tag "$tag" HEAD` created
`$tag` (`plugin/workspace/probe/v1.0.0`). The output of
`git -C "$tmp/git-source" rev-parse HEAD` set `$sha` to
`cdd1747cc2c8fca71c5d692b7c47d881f0be3770`. That commit has no marketplace
catalog or Gemini extension at its root.

```bash
git_url="file://$tmp/git-source"
codex plugin marketplace add "$git_url" --ref "$tag"
codex plugin marketplace add "$git_url" --ref "$sha"
cursor-agent plugin marketplace add "$git_url" --git-ref "$tag"
cursor-agent plugin marketplace add "$git_url" --git-ref "$sha"
gemini extensions install "$git_url" --ref "$tag" --consent
```

Codex rejected the source format for both refs. Cursor required
authentication for both. Gemini classified the source as local and reported
that `--ref` does not apply.

```bash
git_url=https://registry-probe.invalid/marketplace.git
git ls-remote "$git_url" "$tag"
codex plugin marketplace add "$git_url" --ref "$tag"
codex plugin marketplace add "$git_url" --ref "$sha"
gemini extensions install "$git_url" --ref "$tag" --consent
```

An isolated Git `insteadOf` rule mapped this HTTPS URL to the local clone.
`git ls-remote` returned the expected tag and SHA. Codex reached catalog
validation for both refs, then failed because the checkout lacked a
supported manifest. Gemini reported a missing root `gemini-extension.json`.
Gemini's `--ref` is an extension source option.

No pinned marketplace install completed. SKM refuses pinned marketplace
installs until verified. The README documents only explicitly unpinned
manual registration for the confirmed catalogs. No agent qualifies for A8
yet, and native verification remains due after the first toolkit release.

### Q4 — Slash-separated release tags

Keep `plugin/<namespace>/<plugin-id>/v<semver>`. The slash-separated fixture
tag resolved through Git. Codex and Gemini proceeded to manifest checks with
the offline Git transport. Cursor stopped at authentication. No CLI
specifically rejected slashes, so the tag format stands under the specified
default.

## Memory Impact

Status: recorded

The [hosting, tag, and content policy decision](../../../agents/memory/decisions.md#2026-12-17---host-immutable-agent-plugins-in-the-registry)
and the [native compatibility findings](../../../agents/memory/facts.md#2026-12-17---native-plugin-compatibility-findings)
are recorded in project memory.
