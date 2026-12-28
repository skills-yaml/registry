#!/usr/bin/env python3
"""Regenerate namespace manifests and marketplaces from the package folders.

An author writes bundles and optional release history in `skills/<namespace>/manifest.yaml`.
This script fills in `schema_version`, `namespace`, `packages` and `plugins`
from the package folders. Marketplaces list the current plugin version in
every namespace.

The Workspace packager owns the `workspace` namespace manifest and its
provenance fields.

Usage:
  python3 scripts/generate_manifests.py          rewrite manifests in place
  python3 scripts/generate_manifests.py --check  report stale manifests, exit 1
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any

import yaml

NAME_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
VERSION_DIR = re.compile(r"v(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.+-]+)?)")
SEMVER_PATTERN = re.compile(
    r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|[a-zA-Z-][0-9A-Za-z-]*)"
    r"(?:\.(?:0|[1-9]\d*|[a-zA-Z-][0-9A-Za-z-]*))*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
VERSION_DIR_PATTERN = re.compile(r"v(" + SEMVER_PATTERN.pattern + r")")
GENERATED_ELSEWHERE = {"workspace"}
HISTORY_KEYS = ("bundle_versions", "bundle_plugins")
AUTHOR_KEYS = {*HISTORY_KEYS, "schema_version", "namespace", "packages", "bundles", "plugins"}
CLAUDE_MARKETPLACE = Path(".claude-plugin/marketplace.json")
CODEX_MARKETPLACE = Path(".agents/plugins/marketplace.json")
MARKETPLACE_PATHS = (CLAUDE_MARKETPLACE, CODEX_MARKETPLACE)
HEADER = (
    "# The packages section is generated from the package folders by\n"
    "# `task manifest`. Edit bundles and optional history, then run it again.\n"
)


class UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader that rejects ambiguous duplicate mapping keys."""


def _construct_mapping(loader: UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in mapping
        except TypeError as error:
            raise ValueError("YAML mapping keys must be scalar") from error
        if duplicate:
            raise ValueError(f"duplicate YAML key: {key}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_mapping,
)


class ManifestError(ValueError):
    pass


def current_packages(namespace_dir: Path) -> dict[str, str]:
    """Map each package to the version its `latest` alias points to."""
    packages = {}
    for package in sorted(namespace_dir.iterdir()):
        latest = package / "latest"
        if not package.is_dir() or package.is_symlink() or not latest.is_symlink():
            continue
        match = VERSION_DIR.fullmatch(latest.readlink().as_posix())
        if not match:
            raise ManifestError(f"{latest}: alias does not target an exact version directory")
        packages[package.name] = match.group(1)
    return packages


def current_plugins(root: Path) -> dict[str, dict[str, str]]:
    """Map each namespace's plugins to the versions targeted by `latest`."""
    plugins_root = root / "plugins"
    if not plugins_root.exists() and not plugins_root.is_symlink():
        return {}
    if plugins_root.is_symlink() or not plugins_root.is_dir():
        raise ManifestError(f"{plugins_root}: must be a real directory")
    plugins: dict[str, dict[str, str]] = {}
    for namespace in sorted(plugins_root.iterdir()):
        if namespace.is_symlink() or not namespace.is_dir():
            continue
        for package in sorted(namespace.iterdir()):
            if package.is_symlink() or not package.is_dir():
                continue
            latest = package / "latest"
            if not latest.is_symlink():
                raise ManifestError(f"{latest}: required alias must be a symlink")
            target = os.readlink(latest)
            match = VERSION_DIR_PATTERN.fullmatch(target)
            if not match:
                raise ManifestError(f"{latest}: alias does not target an exact version directory")
            target_path = package / target
            if target_path.is_symlink() or not target_path.is_dir():
                raise ManifestError(f"{latest}: alias target must be a real exact version directory")
            plugins.setdefault(namespace.name, {})[package.name] = match.group(1)
    return plugins


def render_marketplaces(plugins: dict[str, dict[str, str]]) -> dict[Path, str]:
    """Render both catalogs. Entries are named by plugin ID alone, so IDs must be unique."""
    coordinates: dict[str, list[str]] = {}
    for namespace, packages in sorted(plugins.items()):
        for plugin_id, version in packages.items():
            coordinates.setdefault(plugin_id, []).append(f"plugin:{namespace}/{plugin_id}@{version}")
    for plugin_id, owners in sorted(coordinates.items()):
        if len(owners) > 1:
            raise ManifestError(f"plugin ID {plugin_id} must be unique across namespaces: {', '.join(owners)}")
    claude_entries = []
    codex_entries = []
    for namespace, packages in sorted(plugins.items()):
        for plugin_id, version in sorted(packages.items()):
            source = f"./plugins/{namespace}/{plugin_id}/v{version}"
            claude_entries.append({"name": plugin_id, "source": source})
            codex_entries.append({"name": plugin_id, "source": {"source": "local", "path": source}})
    if not claude_entries:
        return {}
    return {
        CLAUDE_MARKETPLACE: json.dumps(
            {"name": "skills-yaml", "owner": {"name": "skills-yaml"}, "plugins": claude_entries},
            indent=2,
        ) + "\n",
        CODEX_MARKETPLACE: json.dumps({"name": "skills-yaml", "plugins": codex_entries}, indent=2) + "\n",
    }


def read_marketplace(root: Path, relative: Path) -> bytes | None:
    path = root / relative
    if any((root / parent).is_symlink() for parent in reversed(relative.parents[:-1])):
        raise ManifestError("marketplace parents must be real directories")
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(mode):
        raise ManifestError("marketplace must be a real file")
    return path.read_bytes()


def read_authored(manifest: Path) -> tuple[dict[str, list[str]], dict[str, Any]]:
    try:
        document = yaml.load(manifest.read_text(encoding="utf-8"), Loader=UniqueKeyLoader) or {}
    except (yaml.YAMLError, ValueError) as error:
        raise ManifestError(f"{manifest}: invalid YAML: {error}") from error
    if not isinstance(document, dict):
        raise ManifestError(f"{manifest}: must be a mapping")
    unknown = sorted(set(map(str, document)) - AUTHOR_KEYS)
    if unknown:
        raise ManifestError(f"{manifest}: unknown fields: {', '.join(unknown)}")
    bundles = document.get("bundles") or {}
    if not isinstance(bundles, dict):
        raise ManifestError(f"{manifest}: bundles must be a mapping")
    result = {}
    for bundle_id, bundle in bundles.items():
        if not isinstance(bundle_id, str) or not NAME_PATTERN.fullmatch(bundle_id):
            raise ManifestError(f"{manifest}: invalid bundle identifier {bundle_id!r}")
        members = bundle.get("packages") if isinstance(bundle, dict) else None
        if not isinstance(members, list) or not members or not all(isinstance(m, str) for m in members):
            raise ManifestError(f"{manifest}: bundle {bundle_id} needs a non-empty packages list")
        result[bundle_id] = members
    return result, {key: document[key] for key in HISTORY_KEYS if key in document}


def render(
    namespace: str, packages: dict[str, str], bundles: dict[str, list[str]], plugins: dict[str, str],
) -> str:
    lines = [HEADER.rstrip("\n"), "schema_version: 2", f"namespace: {namespace}"]
    lines.append("packages:" if packages else "packages: {}")
    lines += [f'  {skill_id}: "{version}"' for skill_id, version in sorted(packages.items())]
    if plugins:
        lines.append("plugins:")
        lines += [f'  {json.dumps(plugin_id)}: "{version}"' for plugin_id, version in sorted(plugins.items())]
    if bundles:
        lines.append("bundles:")
        for bundle_id in sorted(bundles):
            lines += [f"  {bundle_id}:", "    packages:"]
            lines += [f"      - {member}" for member in sorted(set(bundles[bundle_id]))]
    return "\n".join(lines) + "\n"


def generate(namespace_dir: Path, plugins: dict[str, str]) -> str | None:
    """Return the regenerated manifest, or None when the namespace has none."""
    manifest = namespace_dir / "manifest.yaml"
    if namespace_dir.name in GENERATED_ELSEWHERE or not manifest.is_file():
        return None
    packages = current_packages(namespace_dir)
    if not packages and not plugins:
        raise ManifestError(f"{manifest}: namespace has no packages or plugins, so it must not have a manifest")
    bundles, history = read_authored(manifest)
    for bundle_id, members in bundles.items():
        missing = sorted(set(members) - set(packages))
        if missing:
            raise ManifestError(
                f"{manifest}: bundle {bundle_id} names packages that are not published: {', '.join(missing)}"
            )
    text = render(namespace_dir.name, packages, bundles, plugins)
    return text + (yaml.safe_dump(history, sort_keys=False) if history else "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--check", action="store_true", help="report stale manifests and marketplaces without writing")
    args = parser.parse_args(argv)

    skills = args.root / "skills"
    stale = []
    try:
        plugins = current_plugins(args.root)
        marketplaces = render_marketplaces(plugins)
        for namespace_dir in sorted(skills.iterdir()):
            if not namespace_dir.is_dir() or namespace_dir.is_symlink():
                continue
            expected = generate(namespace_dir, plugins.get(namespace_dir.name, {}))
            if expected is None:
                continue
            manifest = namespace_dir / "manifest.yaml"
            if manifest.read_text(encoding="utf-8") == expected:
                continue
            stale.append(manifest.relative_to(args.root).as_posix())
            if not args.check:
                manifest.write_text(expected, encoding="utf-8")
        for relative in MARKETPLACE_PATHS:
            path = args.root / relative
            expected = marketplaces[relative].encode() if relative in marketplaces else None
            try:
                actual = read_marketplace(args.root, relative)
            except ManifestError as error:
                raise ManifestError(f"{relative}: {error}") from error
            if actual == expected:
                continue
            stale.append(relative.as_posix())
            if not args.check:
                if expected is None:
                    path.unlink()
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(expected)
    except (ManifestError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    if args.check:
        for path in stale:
            print(f"stale: {path}")
        return 1 if stale else 0
    for path in stale:
        print(f"updated: {path}")
    if not stale:
        print("all namespace manifests and marketplaces are up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
