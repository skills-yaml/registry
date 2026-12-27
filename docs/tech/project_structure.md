# Project Structure

Metadata:

- Standard: workspace-docs@1.0.0
- Status: static
- Owner: project
- Last reviewed: 2026-06-17

## Scope

This document records the repository layout and ownership boundaries for `registry`.

## Source Of Truth

- `README.md`
- Root source directories and configuration files
- `PLUGIN_STRUCTURE.md` for the plugin package contract and
  `docs/guides/build-and-manage-skills.md` for the skill authoring workflow
- `Taskfile.yml`, `scripts/`, and `.github/workflows/ci.yml` for deterministic
  registry validation and CI enforcement
- `scripts/tag_plugin_releases.py` and `.github/workflows/tag-plugin-releases.yml`
  for plugin release tagging
- `docs/projects/registry/inventory.md`

## Required Rules

- Follow the existing directory layout and nearest local pattern.
- Keep generated workspace-docs context inside generated markers.
- Keep legacy specs in place unless a separate migration is explicitly requested.
- Keep published skill packages under `skills/<namespace>/<skill-id>/`, plugin
  packages under `plugins/<namespace>/<plugin-id>/`, and registry validation
  under `scripts/`.
- Generate `.claude-plugin/marketplace.json` and `.agents/plugins/marketplace.json`
  from plugin packages with `task manifest`.
- Keep `docs/upstream/skm-cli.txt` as the skm help the docs were last reviewed
  against; replace it only when closing a `docs-review` issue.
- Keep documentation specific to one namespace under
  `docs/namespaces/<namespace>.md`; `README.md` lists each namespace briefly and
  stays independent of any one publisher.

## Workflow

1. Read `README.md` and `AGENTS.md` before changing structure.
2. Identify the smallest project area affected by a change.
3. Update this document when durable ownership or layout boundaries change.

## Validation

- New files are placed under the documented project area.
- Required docs and state folders listed in the project inventory exist.

## References

- `AGENTS.md`
- `README.md`
- `docs/projects/registry/inventory.md`
