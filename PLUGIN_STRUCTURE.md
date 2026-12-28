# Plugin Structure Specification

## Package layout

Store each plugin version in a real directory at
`plugins/<namespace>/<plugin-id>/v<semver>/`. The namespace and plugin ID must
each be 1–64 characters and match `[a-z0-9]+(?:-[a-z0-9]+)*`. A plugin ID must
be unique across all namespaces, because the generated marketplaces name each
entry by its plugin ID alone. When the plugin's namespace has a
`skills/<namespace>/manifest.yaml`, its `plugins` map must list the plugin at
its `latest` version.

A plugin directory contains one or more exact version directories and a
required `latest` symlink directly to the highest semantic version in that
directory. There is no `default` alias or root payload. See
[Versioning](./VERSIONING.md#plugin-versioning) for release and pinning rules.

Each version is limited to 256 files and 10 MiB, including embedded skills.
Only regular files and real directories are allowed inside a version.

## Content policy

The version root requires `plugin.json` and `README.md`. The optional entries
are `LICENSE`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`,
`gemini-extension.json`, `skills/`, `agents/`, and `com.github.copilot/agents/`. Each vendor manifest
directory contains only its `plugin.json`.

Every manifest must be a JSON object with unique keys. Its `name` must match
the plugin ID and its `version` must match the directory's semantic version
without the `v` prefix. The only allowed keys are `name`, `version`,
`description`, `author`, `homepage`, `repository`, `license`, `keywords`,
`skills`, and `agents`.

The `skills` and `agents` manifest fields each accept a path string or a list
of path strings. Use normalized relative paths with forward slashes. Blank
values, absolute paths, URI schemes, backslashes, NUL characters, empty path
segments, and `.` or `..` segments are rejected.

Files under `agents/` must be Markdown (`.md`) with YAML frontmatter or YAML
mappings (`.yaml` or `.yml`). Their frontmatter or mapping may contain only
`name`, `description`, `model`, `tools`, and `skills`. Executable files are
allowed only inside embedded skills.

Each manifest path must exist under its corresponding area, relative to
the plugin root. Use `skills` in the Codex manifest. Omit `$schema`.

The Copilot overlay permits only direct, non-executable Markdown files in
`com.github.copilot/agents/` with the same frontmatter keys as `agents/`.
For a bundle attachment, include `enhancements: [agents]` exactly when either
directory contains profiles. Otherwise omit the field. A withdrawn attachment
retains its published metadata.

## Embedded skills

Each `skills/<id>/` directory must match an existing, non-withdrawn exact skill
release in the same repository tree at `skills/<namespace>/<id>/v<version>/`.
Copy the entire release, preserving file bytes and modes. The validator reads
the version from the embedded `SKILL.md` field `metadata.skm-version`, falling
back to the legacy top-level `version` when `metadata.skm-version` is absent or
empty. The referenced release follows the [skill structure rules](./SKILL_STRUCTURE.md).

List every embedded skill's `<namespace>/<id>@<version>` coordinate exactly
once in the plugin `README.md`. The validator rejects missing, extra, and
duplicate coordinates. For a skill from another namespace, use that skill's
namespace in its coordinate. The validator uses the coordinate's namespace to
find the exact release by skill ID and version.
