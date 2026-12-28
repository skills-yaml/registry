# Registry

Central registry of versioned skills and agents for the SKM ecosystem.

## Structure

For the complete skill structure specification, see [SKILL_STRUCTURE.md](./SKILL_STRUCTURE.md).

## Versioning

For versioning rules and best practices for skills and agents, see [VERSIONING.md](./VERSIONING.md).

```
registry/
├── skills/
│   ├── software-development/
│   │   └── spec/          # Spec writing skill
│   │       ├── SKILL.md
│   │       ├── latest -> v1.0.0    # Symlink to latest
│   │       ├── default -> v1.0.0   # Symlink to default
│   │       └── v1.0.0/    # Pinned version
│   ├── system/
│   │   └── devops-manager/ # System monitoring and management
│   │       ├── SKILL.md
│   │       ├── latest -> v1.1.0
│   │       ├── default -> v1.1.0
│   │       └── v1.1.0/
│   └── workspace/
│       ├── manifest.yaml # Workspace release-set manifest
│       └── wk-spec/      # Explicit Workspace lifecycle facade
│           ├── SKILL.md
│           ├── latest -> v0.5.2
│           ├── default -> v0.5.2
│           └── v0.5.2/
└── agents/
    └── claude/         # Agent integration
        └── MANIFEST.md
```

## Skills

### Software Development
- **spec** - Write clear, reviewable software specs with Symphony-style structure

### System
- **devops-manager** - Manage system services, health, security, and updates on Debian/Docker machines
- **gcp-debug** - Debug GCP services with Cloud Logging queries and status checks across Cloud Run, Cloud Functions, GKE and Compute Engine

### Skills-yaml

Authoring tools for this registry's own contract.

- **skill-creator** - Author a skill package that passes the registry gates on the first attempt
- **skill-reviewer** - Review a package for registry compliance, then for unsafe or malicious behavior in its scripts and instructions

### Workspace

Skills from the [Workspace toolkit](https://github.com/skills-yaml/workspace),
including the eight `wk-*` lifecycle facades such as `workspace/wk-spec` and
`workspace/wk-deliver`. See [docs/namespaces/workspace.md](./docs/namespaces/workspace.md)
for the package list, provenance rules, and Workspace Docs adoption.

## Bundles

Schema-2 namespace manifests can publish named bundles, which are groups
of skills that are offered together. Two bundles are published today:
`workspace/all-workspace-skills`, which contains every current Workspace
package, and `skills-yaml/authoring-toolkit`, which contains `skill-creator` and
`skill-reviewer`. A bundle installs no extra skill of its own.

In a project that has a `skills.yaml` (`skm init` creates one), refresh the
registry cache, preview the bundle, add it, and then install it. The preview
reads only the local cache, so it fails if the registry has never been fetched.
These commands were checked with SKM 0.10.0; `skm add --registry` needs SKM
0.9.0 or later:

```sh
skm cache refresh default
skm add skills-yaml/authoring-toolkit --registry default --kind bundle --dry-run
skm add skills-yaml/authoring-toolkit --registry default --kind bundle --yes
skm install --yes
```

`skm add` only writes to `skills.yaml`. It records the bundle as one entry with
`kind: bundle` and `version: latest`. `skm install` links the member skills and
records their exact versions in `skills.lock.yaml`. Bundles in this registry
have no version history of their own, so they can follow `latest` or `default`
but cannot be pinned to an exact version. To pin a skill, add it on its own.

`skm search <query>` lists skills and bundles from your registries in one
result list, with the `skm add` command for each result. It never changes your
project.

To publish a bundle in a namespace you maintain by hand, write the
`bundles` section of `skills/<namespace>/manifest.yaml` and run `task manifest`.
The command fills in the rest of the file from the package folders, so you never
have to copy version numbers into it yourself. Run it again whenever you publish
a new version of a package in that namespace; `task check` fails if the manifest
is out of date.

### Optional release history

For a versioned bundle, author `bundle_versions` alongside `bundles`. Attach
a plugin to a release by adding its ID under the same bundle and version in
`bundle_plugins`. This example assumes a bundle named `tools` with one member
and an attached plugin that contains agent profiles.

```yaml
bundle_versions:
  tools:
    "1.0.0":
      runner: "2.0.0"
bundle_plugins:
  tools:
    "1.0.0":
      id: tools-plugin
      enhancements: [agents]
```

Run `task manifest` and `task check`. The generator preserves both sections.
Workspace generates its own namespace manifest. See [versioning rules](VERSIONING.md#bundle-history).
SKM 0.7.0 rejects these fields. Keep them out of namespaces that still
support that client until the compatibility requirement is resolved.
SKM 0.10.0 can resolve the skills from this format.

## Plugins

Plugins package skills and agent definitions for native agent installation.
See [Plugin Structure](./PLUGIN_STRUCTURE.md) for the package contract and
[Versioning](./VERSIONING.md#plugin-versioning) for releases and pins.

No plugin is published yet: production `main` has no `plugins/` directory and no
marketplace catalogs. The commands below apply once a plugin is released.

For an available release, set `$repo` to the path to a local checkout of the
registry's production `main` and `$id` to the published plugin ID. The
generated `skills-yaml` marketplaces use `.claude-plugin/marketplace.json`
for Claude Code and Copilot CLI and `.agents/plugins/marketplace.json` for
Codex. Both catalogs point to exact version directories. The manual
marketplace registration below is **unpinned**. Pinned marketplace
installation remains unverified.

Gemini CLI installs directly from the local exact version directory without
`--ref`. Set `$namespace` to the published plugin namespace and `$version`
to the semantic version without the `v` prefix.

```sh
# Claude Code
claude plugin marketplace add "$repo"
claude plugin install "$id@skills-yaml"

# Copilot CLI
copilot plugin marketplace add "$repo"
copilot plugin install "$id@skills-yaml"

# Codex
codex plugin marketplace add "$repo"
codex plugin add "$id@skills-yaml"

# Gemini CLI
gemini extensions install "$repo/plugins/$namespace/$id/v$version" --consent
```

## Adding New Skills

For an end-to-end authoring, testing, and release workflow, see
[Build and Manage Agent Skills](./docs/guides/build-and-manage-skills.md).

See [SKILL_STRUCTURE.md](./SKILL_STRUCTURE.md) for complete requirements.
See [VERSIONING.md](./VERSIONING.md) for versioning rules.

Quick start for an independently authored package:
1. Add your skill directory: `skills/<category>/<skill-name>/`
2. Create `SKILL.md` with `metadata.skm-version` in frontmatter
3. Create version directory: `skills/<category>/<skill-name>/v1.0.0/`
4. Copy skill files into version directory
5. Create symlinks: `latest -> v1.0.0` and `default -> v1.0.0`
6. Update this README with the new skill description
7. Run `task check`
8. Commit and push to GitHub

Generated Workspace packages must be produced by the revision-verifying
Workspace packager. Do not hand-edit generated root copies or exact version
directories in this repository.

## Validation

```bash
task check
task test
task registry:check
```

Registry validation is deterministic and offline. It checks package identity,
aliases, root/version equivalence, exact dependencies, Workspace provenance and
source integrity, path containment, and the immutability of versions already
published on `origin/main`.

Example for new skill at v1.0.0:
```bash
mkdir -p skills/my-category/my-skill/v1.0.0
# Create SKILL.md with metadata.skm-version: "1.0.0"
cp -r my-files/* skills/my-category/my-skill/v1.0.0/
cd skills/my-category/my-skill
ln -s v1.0.0 latest
ln -s v1.0.0 default
```

## License

All skills are open source and available for use with skm.
