# Spec: Review The Docs For skm 0.10.0 And Workspace Toolkit 0.20.0

Status: Done

Purpose: Clear the backlog of open `docs-review` issues by making the registry
documentation match what users can install now, and hand over the edits that
belong to other repositories.

## 1. Problem Statement

Seventeen `docs-review` issues are open. The registry documentation was last
reviewed against skm 0.7.0, while production skm is 0.10.0. Several documented
commands no longer exist (`skm bundle add`, `skm versions`, `skm use`,
`skm update-skill`), the `--source` option of `skm add` is no longer part of its
help, and `skm add` does not link the skill it adds. The README also described an
older set of Workspace facades.

The review was planned against Workspace toolkit 0.19.0. While it was being
planned, #100 and #101 published toolkit 0.20.0 to `main` and #102 was opened.
This spec therefore covers #102 as well.

## 2. Scope

- `README.md`, `VERSIONING.md`, `SKILL_STRUCTURE.md`,
  `docs/namespaces/workspace.md`, `docs/guides/build-and-manage-skills.md`
- `docs/upstream/skm-cli.txt`
- This spec and its entry in `docs/specs/README.md`

### Non-Goals

- Changes to scripts, workflows, skill payloads, manifests or other specs.
- Changes to the site, skm or Workspace repositories. Sections 6 and 7 list
  the edits they need.
- Closing the issues.

## 3. Acceptance Criteria

1. A table covers every issue and checklist item with one of: updated, already
   correct, superseded by a named later release, or needs site work.
2. `docs/upstream/skm-cli.txt` names the current production skm version and is
   identical to the verified release capture.
3. Every skm command and flag in the edited documents exists in that snapshot,
   and commands removed since 0.7.0 do not appear as current usage.
4. Toolkit version, package count, facades and example versions match
   `skills/workspace/manifest.yaml` on `origin/main`.
5. The required site edits are listed with file and replacement text.
6. `task check` and `task test` pass and only the files in scope change.

## 4. Evidence

Checked on 2026-12-27 with `origin/main` at `a04debe` and `origin/develop` at
`9ab665e`.

- Production `skm-release.json`: version 0.10.0, commit
  `3a2e359e71e83f342e21cdcded73fecfb22eda5d`.
- `skm-linux-x86_64.tar.gz` SHA-256:
  `56d33491a09d28a7b64c647d13271770d343b3b9af0ad1c3f7e71f961628055a`. It matches
  `skm-release.json`, the published `.sha256` file and the GitHub asset digest.
- Snapshot SHA-256:
  `a6936dfd272c3a01b4ca9471d40cf778bd5ea175523d3150ef7989eb45731e6f`. The
  `skm-cli.txt` artifact of the [run linked in #97](https://github.com/skills-yaml/registry/actions/runs/49657424464) and a fresh capture
  from the verified binary are byte-identical.
- The README and `workspace.md` bundle sequences were run with that binary, each
  from its own empty `HOME` and new project: `skm init --non-interactive`, the
  four documented commands, then `skm check`. Every command exited 0. The site
  `build_catalog.py` sequence in section 6 passed the same way. These runs used
  the machine's SSH access to GitHub: skm clones the default registry from
  `git@github.com:skills-yaml/registry.git`, and with SSH disabled
  `skm cache refresh default` exits 1.
  Behavior the help text does not show:
  - `skm add` writes `skills.yaml` only; `skm install` links.
  - `skm add --dry-run` reads only the local cache and fails if the registry is
    not cached. `skm cache refresh default` fixes it.
  - `skm add --yes` fetches what it needs but does not keep it in the cache, so a
    later `--dry-run` still fails.
  - `skm install --yes` fetches the registry itself. `skm install --dry-run`
    fails on an empty cache.
  - `skm add` needs a `skills.yaml`; `skm cache refresh` does not.
  - A bundle is one `kind: bundle` entry. An exact bundle version is rejected
    because this registry publishes no `bundle_versions`.
  - `skm skill use` needs the `v` prefix and rejects `default`. `skills.yaml`
    accepts exact versions without the prefix, and `default`.
  - `skm skill use` and `skm skill upgrade` exit with an error that asks for
    `skm install` when the dependencies change.
  - The lockfile has no per-skill integrity value. It records `latest` rather
    than an exact version for the two packages that declare their version only
    in the legacy top-level field.
  - `skm add --source` still works as a hidden alias, and `skm search` prints
    it. It is not in the help, so the docs use `--registry`, available since
    0.9.0.
- No plugin is published: `origin/main` has no `plugins/`, `.claude-plugin/` or
  `.agents/`.

## 5. Issue Review

"Updated" means changed by this spec. "Needs site work" refers to section 6.

### skm releases

| Issue | `README.md` | `VERSIONING.md` | `SKILL_STRUCTURE.md` | `docs/namespaces/` | Site `index.html` | Site `guide.html` | Snapshot |
| --- | --- | --- | --- | --- | --- | --- | --- |
| #32 (skm 0.8.0) | superseded by skm 0.10.0 (#97) | superseded by skm 0.10.0 (#97) | superseded by skm 0.10.0 (#97) | superseded by skm 0.10.0 (#97) | needs site work | needs site work | superseded by skm 0.10.0 (#97) |
| #39 (skm 0.8.1) | superseded by skm 0.10.0 (#97) | superseded by skm 0.10.0 (#97) | superseded by skm 0.10.0 (#97) | superseded by skm 0.10.0 (#97) | needs site work | needs site work | superseded by skm 0.10.0 (#97) |
| #43 (skm 0.9.0) | superseded by skm 0.10.0 (#97) | superseded by skm 0.10.0 (#97) | superseded by skm 0.10.0 (#97) | superseded by skm 0.10.0 (#97) | needs site work | needs site work | superseded by skm 0.10.0 (#97) |
| #68 (skm 0.9.1) | superseded by skm 0.10.0 (#97) | superseded by skm 0.10.0 (#97) | superseded by skm 0.10.0 (#97) | superseded by skm 0.10.0 (#97) | needs site work | needs site work | superseded by skm 0.10.0 (#97) |
| #97 (skm 0.10.0) | updated | updated | updated | updated | needs site work | needs site work | updated |

### Workspace toolkit releases

| Issue | `docs/namespaces/workspace.md` | `README.md` Workspace entry and Bundles | Site `guide.html` `workspace` note |
| --- | --- | --- | --- |
| #64 (toolkit 0.11.0) | superseded by toolkit 0.20.0 (#102) | superseded by toolkit 0.20.0 (#102) | already correct |
| #67 (toolkit 0.12.0) | superseded by toolkit 0.20.0 (#102) | superseded by toolkit 0.20.0 (#102) | already correct |
| #71 (toolkit 0.13.0) | superseded by toolkit 0.20.0 (#102) | superseded by toolkit 0.20.0 (#102) | already correct |
| #74 (toolkit 0.13.1) | superseded by toolkit 0.20.0 (#102) | superseded by toolkit 0.20.0 (#102) | already correct |
| #77 (toolkit 0.14.0) | superseded by toolkit 0.20.0 (#102) | superseded by toolkit 0.20.0 (#102) | already correct |
| #80 (toolkit 0.14.1) | superseded by toolkit 0.20.0 (#102) | superseded by toolkit 0.20.0 (#102) | already correct |
| #83 (toolkit 0.15.0) | superseded by toolkit 0.20.0 (#102) | superseded by toolkit 0.20.0 (#102) | already correct |
| #86 (toolkit 0.16.0) | superseded by toolkit 0.20.0 (#102) | superseded by toolkit 0.20.0 (#102) | already correct |
| #89 (toolkit 0.17.0) | superseded by toolkit 0.20.0 (#102) | superseded by toolkit 0.20.0 (#102) | already correct |
| #92 (toolkit 0.18.0) | superseded by toolkit 0.20.0 (#102) | superseded by toolkit 0.20.0 (#102) | already correct |
| #95 (toolkit 0.19.0) | superseded by toolkit 0.20.0 (#102) | superseded by toolkit 0.20.0 (#102) | already correct |
| #102 (toolkit 0.20.0) | version data already correct (published by #100 and #101); command syntax updated | updated | already correct |

The `workspace` note in the site's `guide.html` says that an external packager
generates the namespace and that `task manifest` never changes it. That is
still true, so toolkit releases need no change there.

## 6. Handoff: Site Edits

For `skills-yaml/skills-yaml.github.io`, against `main` at `2810389`. Line
numbers refer to that commit.

`catalog.html`, `data/`, `metapackages/` and the preview list in `index.html`
are regenerated on deploy and need no hand edits.

### `index.html`

| Line | Current text | Replacement |
| --- | --- | --- |
| 174 | `records the resolved versions, integrity hashes and every path skm manages, so a second install on another machine is byte-for-byte identical.` | `records the resolved skills, their sources and versions, and every path skm manages. Pin exact versions in <code>skills.yaml</code> when every machine must install the same release.` |
| 248 | `It records the resolved versions, integrity hashes and every path skm manages.` | `It records the resolved skills, their sources and versions, and every path skm manages.` |
| 258 | `These are the commands in skm 0.7.0.` | `These are the commands in skm 0.10.0.` |
| 261 | `Add <code>--json</code> to <code>install</code>, <code>search</code>, <code>versions</code> or a bundle add when` | `Add <code>--json</code> to <code>install</code>, <code>search</code>, <code>add</code> or <code>skill versions</code> when` |
| 271 | `Adds one skill to the manifest and links it.` | `Adds one skill to the manifest. Run <code>skm install</code> afterwards to link it.` |
| 272 | `Adds every skill in a published bundle, each pinned to an exact version, as one change that is rolled back if any part fails. <code>--dry-run</code> shows what would change, and <code>--yes</code> applies it.` | `Adds a published bundle to the manifest as one entry. Run <code>skm install</code> afterwards to link its skills and record their exact versions in the lockfile. <code>--dry-run</code> shows what would change and needs a cached registry, so run <code>skm cache refresh</code> first. <code>--yes</code> applies it without asking.` |
| 283 | `<code>--dry-run</code> shows every write first` | `<code>--dry-run</code> shows every write first, once <code>skm cache refresh</code> has fetched the registry` |
| 286 | `<code>skm update</code></th><td>Updates the <code>skm</code> binary itself. <code>--check</code> only reports whether a new release is available, and <code>--channel prod\|development</code> switches release channel.` | `<code>skm self check</code>, <code>skm self upgrade</code></th><td>Checks for a newer <code>skm</code> binary, or installs it. <code>--channel prod\|development</code> selects the release channel.` |
| 296 | `<code>skm versions &lt;skill&gt;</code>` | `<code>skm skill versions &lt;skill&gt;</code>` |
| 297 | `<code>skm use &lt;skill&gt;@&lt;version&gt;</code></th><td>Switches a skill to a specific version and re-links it.` | `<code>skm skill use &lt;skill&gt;@v&lt;version&gt;</code></th><td>Switches a skill to a specific version and re-links it. Run <code>skm install</code> afterwards if its dependencies changed.` |
| 298 | `<code>skm update-skill &lt;skill&gt;</code></th><td>Moves a skill to its newest release and re-links it.` | `<code>skm skill upgrade &lt;skill&gt;</code></th><td>Moves a pinned skill to its newest release and re-links it. <code>skm skill outdated --refresh</code> lists the skills that have one.` |
| 309 | `<code>skm dev list</code>, <code>show</code>, <code>mode</code></th><td>Shows what is linked in development, and turns development mode on or off.` | `<code>skm dev list</code>, <code>show</code></th><td>Shows what is linked in development.` |

In line 286 the `\|` is an escaped `|` for this table; write a plain `|`.

### `guide.html`

| Line | Current text | Replacement |
| --- | --- | --- |
| 179 | `Install it with <code>skm add skills-yaml/skill-reviewer --source default</code>.` | `Add it with <code>skm add skills-yaml/skill-reviewer --registry default</code>, then run <code>skm install</code>.` |
| 262 | `skm add &lt;namespace&gt;/release-notes --source default` | `skm add &lt;namespace&gt;/release-notes --registry default` |
| 265 | `skm 0.7.0 supports sixteen agents.` | `skm 0.10.0 supports sixteen agents.` |
| 382 | `With skm 0.7.0 or later, preview the bundle first, and then add it to the project:` | `These commands were checked with skm 0.10.0. In a project with a <code>skills.yaml</code>, refresh the registry cache, preview the bundle, add it, and then install it. The preview reads only the local cache:` |
| 385-386 | `skm add skills-yaml/authoring-toolkit --source default --kind bundle --dry-run` and the same command with `--yes` | four lines, in this order: `skm cache refresh default`, `skm add skills-yaml/authoring-toolkit --registry default --kind bundle --dry-run`, `skm add skills-yaml/authoring-toolkit --registry default --kind bundle --yes`, `skm install --yes` |
| 388-391 | the paragraph `The second command is equivalent to the following command:` and the `<div class="code">` block with `skm bundle add` | delete |
| 393 | `Adding a bundle writes each of its skills into <code>skills.yaml</code> as a separate entry, pinned to an exact version. From then on, those entries behave like any others, so <code>skm install</code>, <code>skm check</code> and version changes all work as usual.` | `Adding a bundle writes one entry with <code>kind: bundle</code> into <code>skills.yaml</code>. <code>skm install</code> then links each member skill and records its exact version in <code>skills.lock.yaml</code>.` |
| 396 | `skm does not remember that the entries came from a bundle, so it will not update them automatically if the bundle changes later.` | `The bundle entry follows the registry, so its members can change. <code>skm cache refresh</code> followed by <code>skm install</code> picks up the current ones. To stay on an exact version of a skill, add that skill on its own and pin it.` |

### `scripts/build_catalog.py`

| Line | Current text | Replacement |
| --- | --- | --- |
| 296 | `scope, each pinned to an exact version: ` | `scope: ` |
| 399 | `Adding a metapackage requires skm 0.7.0 or later.` | `These commands were checked with skm 0.10.0. Run them in a project that has a <code>skills.yaml</code>.` |
| after 400 | none | a first `<li class="step">` with `<h4>Refresh the registry cache</h4>`, `<p>The preview reads only the local cache, so fetch the registry first:</p>` and `<p class="entry-add"><code>skm cache refresh</code><button class="copy" type="button" data-copy="skm cache refresh">Copy</button></p>` |
| after 410 | none | a fourth `<li class="step">` with `<h4>Install the skills</h4>`, `<p>This command links the skills into your agents:</p>` and `<p class="entry-add"><code>skm install</code><button class="copy" type="button" data-copy="skm install">Copy</button></p>` |
| 414 | `skm writes each skill into <code>skills.yaml</code> as its own entry, pinned to the version listed below.` | `skm writes the metapackage into <code>skills.yaml</code> as one entry. <code>skm install</code> records the exact version of each skill in <code>skills.lock.yaml</code>.` |

## 7. Handoff: Workspace Packager

`docs/namespaces/workspace.md` is generated by
`scripts/package_workspace_skills.py` in `skills-yaml/workspace`. This spec
edits its command syntax by hand because the published commands were outdated.
No version, dependency or provenance data was touched. The next toolkit
publication overwrites the edit unless `render_namespace_docs` changes too
(lines 141-152 at `5fa0eaa`):

```diff
-            "To add every package at once, use the `workspace/all-workspace-skills` bundle:",
+            "To add every package at once, use the `workspace/all-workspace-skills` bundle.",
+            "Refresh the registry cache first, because the preview reads only the local cache",
+            "(`skm add --registry` needs SKM 0.9.0 or later):",
             "",
             "```sh",
-            "skm add workspace/all-workspace-skills --source default --kind bundle --dry-run",
-            "skm add workspace/all-workspace-skills --source default --kind bundle --yes",
+            "skm cache refresh default",
+            "skm add workspace/all-workspace-skills --registry default --kind bundle --dry-run",
+            "skm add workspace/all-workspace-skills --registry default --kind bundle --yes",
+            "skm install --yes",
             "```",
             "",
             "## Adopting Workspace Docs",
             "",
             "SKM has no `skm workspace` command. For Workspace Docs assessment,",
             "adoption, upgrade or repair, add the `workspace/wk-adopt` skill with",
-            "`skm add workspace/wk-adopt --source default` and invoke it in your agent.",
+            "`skm add workspace/wk-adopt --registry default`, run `skm install`, and invoke",
+            "it in your agent.",
```

## 8. Validation Gates

- `task check` and `task test`
- Byte comparison of the snapshot with the #97 artifact and a fresh capture
- Search for removed commands and `--source` in the edited documents
- Check of every documented skm command and flag against the snapshot
- Comparison of `docs/namespaces/workspace.md` and the README with
  `skills/workspace/manifest.yaml` on `origin/main`
- Run the README and `workspace.md` sequences from an empty `HOME`
- Relative link check and `git diff --check`

## 9. Risks

- A new skm or toolkit release can make this review stale before it ships.
  Repeat the checks in section 4 before release.
- The next toolkit publication restores the old command syntax in
  `docs/namespaces/workspace.md` until section 7 is done.

## 10. Lifecycle Record

- Integrated into `develop` through #105, merged 2026-12-27T22:59:38Z as
  `f3e94a98e3f256261fe0aeb12300d509413ca2f7`. Registry CI passed on the pull
  request (run 52184641766) and on `develop` (run 52184819381).
- Released through `main` in #106, merged 2026-12-28T13:05:48Z as
  `0b3142f0150e010e35518e029e6fca1a2895d285`. Registry CI passed on the pull
  request (run 52295354160) and on `main` (run 52301095670).
- Site edits (section 6) merged in skills-yaml/skills-yaml.github.io#5 as
  `67e72d602a218f295de21ebdbb9bfd664a6bc1f1` and deployed (run 52301127672).
- Packager change (section 7) merged in skills-yaml/workspace#174 as
  `1d53e73d3f96f3854b4970fe365343f5329829f3`. Its output is identical to
  `docs/namespaces/workspace.md`.
- All 17 issues were closed on 2026-12-28, after the release and deployment.
- Moved to `done` on 2026-12-28.
