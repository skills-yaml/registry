#!/usr/bin/env python3
"""Validate registry package structure, provenance, dependencies, and immutability."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import struct
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError as error:  # pragma: no cover - exercised only on an invalid host
    raise SystemExit("PyYAML is required to validate the registry") from error

from generate_manifests import (
    HISTORY_KEYS,
    UniqueKeyLoader,
    MARKETPLACE_PATHS,
    SEMVER_PATTERN,
    VERSION_DIR_PATTERN,
    ManifestError,
    read_marketplace,
    render_marketplaces,
)

NAME_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
DEPENDENCY_PATTERN = re.compile(
    r"([a-z0-9]+(?:-[a-z0-9]+)*)/([a-z0-9]+(?:-[a-z0-9]+)*)@(" + SEMVER_PATTERN.pattern + r")"
)
REVISION_PATTERN = re.compile(r"[0-9a-f]{40}")
INTEGRITY_PATTERN = re.compile(r"sha256:[0-9a-f]{64}")
SOURCE_REPOSITORY = "https://github.com/skills-yaml/workspace.git"
WITHDRAWN_FILE = "WITHDRAWN.yaml"
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
WORKSPACE_METADATA = {
    "skm-version",
    "skm-source-repository",
    "skm-source-revision",
    "skm-source-path",
    "skm-source-integrity",
    "workspace-toolkit-version",
    "workspace-docs-compatibility",
    "minimum-skm-version",
    "skm-adapter-compatibility",
}
MAX_PACKAGE_FILES = 256
MAX_PACKAGE_BYTES = 10 * 1024 * 1024
PLUGIN_MANIFESTS = {
    "plugin.json",
    ".claude-plugin/plugin.json",
    ".codex-plugin/plugin.json",
    "gemini-extension.json",
}
PLUGIN_MANIFEST_KEYS = {
    "name", "version", "description", "author", "homepage",
    "repository", "license", "keywords", "skills", "agents",
}
PLUGIN_AGENT_KEYS = {"name", "description", "model", "tools", "skills"}


@dataclass(frozen=True)
class ReleasedSkill:
    namespace: str
    skill_id: str
    version: str
    path: Path
    metadata: dict[str, str]
    dependencies: tuple[str, ...]

    @property
    def coordinate(self) -> str:
        return f"{self.namespace}/{self.skill_id}@{self.version}"


def parse_yaml(text: str, context: str) -> dict[str, Any]:
    try:
        value = yaml.load(text, Loader=UniqueKeyLoader)
    except (yaml.YAMLError, ValueError) as error:
        raise ValueError(f"invalid YAML in {context}: {error}") from error
    if not isinstance(value, dict):
        raise ValueError(f"YAML in {context} must be a mapping")
    return value


def parse_frontmatter(path: Path) -> tuple[dict[str, Any], str, str]:
    try:
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise ValueError(f"cannot read {path}: {error}") from error
    match = re.match(r"^---\n(?P<header>.*?)\n---(?P<body>\n.*|$)", content, re.DOTALL)
    if not match:
        raise ValueError(f"{path} must start with YAML frontmatter")
    return parse_yaml(match.group("header"), str(path)), match.group("header"), match.group("body")


def numeric_version(value: Any) -> bool:
    """SKM parses each canonical decimal component as a u64."""
    return (isinstance(value, str)
            and re.fullmatch(r"(?:0|[1-9][0-9]{0,19})(?:[.](?:0|[1-9][0-9]{0,19})){2}", value) is not None
            and all(int(part) < 2**64 for part in value.split(".")))


def semver_key(version: str) -> tuple[Any, ...]:
    match = SEMVER_PATTERN.fullmatch(version)
    if not match:
        raise ValueError(f"invalid semantic version: {version}")
    prerelease = match.group(4)
    if prerelease is None:
        release_key: tuple[Any, ...] = (1,)
    else:
        identifiers = tuple(
            (0, int(item)) if item.isdigit() else (1, item)
            for item in prerelease.split(".")
        )
        release_key = (0, *identifiers)
    return int(match.group(1)), int(match.group(2)), int(match.group(3)), release_key


def source_tree_hash(version_path: Path, skill_header: str, skill_body: str) -> str:
    marker = "\nmetadata:\n"
    if marker not in skill_header:
        raise ValueError("generated Workspace SKILL.md metadata must be the final frontmatter field")
    canonical_header = skill_header.rsplit(marker, 1)[0]
    canonical_skill = ("---\n" + canonical_header + "\n---" + skill_body).encode()
    hasher = hashlib.sha256()
    files: list[Path] = []
    total_bytes = 0
    for directory, directories, names in os.walk(version_path, followlinks=False):
        directory_path = Path(directory)
        for name in directories:
            if (directory_path / name).is_symlink():
                raise ValueError(f"package contains symlink: {(directory_path / name).relative_to(version_path)}")
        for name in names:
            path = directory_path / name
            if path.is_symlink():
                raise ValueError(f"package contains symlink: {path.relative_to(version_path)}")
            mode = path.lstat().st_mode
            if not stat.S_ISREG(mode):
                raise ValueError(f"package contains unsupported file: {path.relative_to(version_path)}")
            total_bytes += path.stat().st_size
            if len(files) >= MAX_PACKAGE_FILES or total_bytes > MAX_PACKAGE_BYTES:
                raise ValueError("package exceeds source-integrity resource limits")
            files.append(path)
    for path in sorted(files):
        relative = path.relative_to(version_path).as_posix().encode()
        content = canonical_skill if relative == b"SKILL.md" else path.read_bytes()
        hasher.update(struct.pack(">Q", len(relative)))
        hasher.update(relative)
        hasher.update(struct.pack(">Q", len(content)))
        hasher.update(content)
    return "sha256:" + hasher.hexdigest()


class RegistryValidator:
    def __init__(self, root: Path, base_ref: str | None = None) -> None:
        self.root = root.resolve()
        self.base_ref = base_ref
        self.errors: list[str] = []
        self.releases: dict[str, ReleasedSkill] = {}
        self.current: dict[tuple[str, str], ReleasedSkill] = {}
        self.packages: set[tuple[str, str]] = set()
        self.plugin_members: dict[str, set[str]] = {}
        self.agent_plugins: set[str] = set()
        self.withdrawn_attachments: set[tuple[str, str, str]] = set()
        self.manifests: dict[str, dict[str, Any]] = {}
        self.plugin_roots: set[str] = set()
        self.current_plugins: dict[str, dict[str, str]] = {}
        self.withdrawn: dict[str, dict[str, Any]] = {}

    def error(self, path: Path | str, message: str) -> None:
        if isinstance(path, Path):
            try:
                label = path.relative_to(self.root).as_posix()
            except ValueError:
                label = path.as_posix()
        else:
            label = path
        self.errors.append(f"{label}: {message}")

    def validate(self) -> list[str]:
        self.load_withdrawals()
        skills_root = self.root / "skills"
        if not skills_root.is_dir() or skills_root.is_symlink():
            self.error(skills_root, "must be a real directory")
            return self.errors
        for namespace_path in sorted(skills_root.iterdir()):
            if not namespace_path.is_dir() or namespace_path.is_symlink():
                self.error(namespace_path, "namespace must be a real directory")
                continue
            namespace = namespace_path.name
            if len(namespace) > 64 or not NAME_PATTERN.fullmatch(namespace):
                self.error(namespace_path, "namespace must use kebab-case and be at most 64 characters")
                continue
            for package_path in sorted(namespace_path.iterdir()):
                if package_path.name == "manifest.yaml":
                    continue
                if not package_path.is_dir() or package_path.is_symlink():
                    self.error(package_path, "skill package must be a real directory")
                    continue
                self.validate_package(namespace, package_path)
        self.validate_plugins()
        self.validate_marketplaces()
        self.validate_dependencies()
        for namespace_path in sorted(skills_root.iterdir()):
            if namespace_path.is_dir() and not namespace_path.is_symlink():
                self.validate_namespace_manifest(namespace_path.name, namespace_path / "manifest.yaml")
        if self.base_ref:
            self.validate_immutability(self.base_ref)
        return sorted(set(self.errors))

    @staticmethod
    def split_coordinate(coordinate: str) -> tuple[str, str, str, str]:
        tree = "plugins" if coordinate.startswith("plugin:") else "skills"
        namespace, rest = coordinate.removeprefix("plugin:").split("/", 1)
        package_id, version = rest.split("@", 1)
        return tree, namespace, package_id, version

    def load_withdrawals(self) -> None:
        """Read the ledger of published releases that have been withdrawn.

        Published versions are otherwise append-only. A release that must not stay
        published, such as one that disclosed private infrastructure, is removed
        from the tree and recorded here with a reason and a date, so the removal
        is deliberate and reviewable rather than a silent edit of history.
        """
        path = self.root / WITHDRAWN_FILE
        if path.is_symlink() or (path.exists() and not path.is_file()):
            self.error(path, "withdrawal ledger must be a real file")
            return
        if not path.is_file():
            return
        try:
            document = parse_yaml(path.read_text(encoding="utf-8"), WITHDRAWN_FILE)
        except (OSError, UnicodeError, ValueError) as error:
            self.error(path, str(error))
            return
        if document.get("schema_version") != 1:
            self.error(path, "schema_version must be 1")
        entries = document.get("withdrawn", [])
        if not isinstance(entries, list):
            self.error(path, "withdrawn must be a list")
            return
        for entry in entries:
            if not isinstance(entry, dict):
                self.error(path, "each withdrawal must be a mapping")
                continue
            coordinate = entry.get("coordinate")
            if not isinstance(coordinate, str) or not DEPENDENCY_PATTERN.fullmatch(
                coordinate.removeprefix("plugin:")
            ):
                self.error(path, f"invalid withdrawn coordinate {coordinate!r}")
                continue
            if coordinate in self.withdrawn:
                self.error(path, f"duplicate withdrawal {coordinate}")
                continue
            reason = entry.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                self.error(path, f"{coordinate} must record a non-empty reason")
            withdrawn_on = entry.get("withdrawn")
            if not isinstance(withdrawn_on, str) or not DATE_PATTERN.fullmatch(withdrawn_on):
                self.error(path, f"{coordinate} must record an ISO 8601 withdrawal date")
            self.withdrawn[coordinate] = entry
            tree, namespace, package_id, version = self.split_coordinate(coordinate)
            version_path = self.root / tree / namespace / package_id / f"v{version}"
            if version_path.exists():
                self.error(
                    version_path,
                    f"withdrawn release {coordinate} must be removed from the tree",
                )

    def validate_alias(self, package_path: Path, alias: str) -> str | None:
        alias_path = package_path / alias
        if not alias_path.is_symlink():
            self.error(alias_path, "required alias must be a symlink")
            return None
        target = os.readlink(alias_path)
        if "/" in target or "\\" in target or not VERSION_DIR_PATTERN.fullmatch(target):
            self.error(alias_path, "alias must target one contained exact version directory")
            return None
        target_path = package_path / target
        if target_path.is_symlink() or not target_path.is_dir():
            self.error(alias_path, "alias target must be a real exact version directory")
            return None
        try:
            target_path.resolve(strict=True).relative_to(package_path.resolve(strict=True))
        except (OSError, RuntimeError, ValueError):
            self.error(alias_path, "alias target escapes its package")
            return None
        return target.removeprefix("v")

    def validate_package(self, namespace: str, package_path: Path) -> None:
        skill_id = package_path.name
        self.packages.add((namespace, skill_id))
        if len(skill_id) > 64 or not NAME_PATTERN.fullmatch(skill_id):
            self.error(package_path, "skill directory must use kebab-case and be at most 64 characters")
            return

        aliases: dict[str, str] = {}
        for alias in ("latest", "default"):
            version = self.validate_alias(package_path, alias)
            if version is not None:
                aliases[alias] = version

        versions: dict[str, Path] = {}
        for child in sorted(package_path.iterdir()):
            match = VERSION_DIR_PATTERN.fullmatch(child.name)
            if not match:
                continue
            version = child.name.removeprefix("v")
            if child.is_symlink() or not child.is_dir():
                self.error(child, "exact version must be a real directory")
                continue
            versions[version] = child
        if not versions:
            self.error(package_path, "must contain at least one exact version directory")
            return
        if aliases.get("latest") and aliases["latest"] != max(versions, key=semver_key):
            self.error(package_path / "latest", "must target the highest published semantic version")

        root_snapshot = self.payload_snapshot(
            package_path,
            excluded={"latest", "default", *(f"v{version}" for version in versions)},
        )
        latest_version = aliases.get("latest")
        if latest_version in versions:
            version_snapshot = self.payload_snapshot(versions[latest_version], excluded=set())
            if root_snapshot != version_snapshot:
                self.error(package_path, "root/current payload must exactly match the latest version")

        root_release = self.parse_release(namespace, skill_id, package_path, latest_version)
        if root_release is not None:
            self.current[(namespace, skill_id)] = root_release
        for version, version_path in versions.items():
            release = self.parse_release(namespace, skill_id, version_path, version)
            if release is None:
                continue
            if release.coordinate in self.releases:
                self.error(version_path, f"duplicate release coordinate {release.coordinate}")
            self.releases[release.coordinate] = release

    def validate_plugins(self) -> None:
        plugins_root = self.root / "plugins"
        if not plugins_root.is_symlink() and not plugins_root.exists():
            return
        if plugins_root.is_symlink() or not plugins_root.is_dir():
            self.error(plugins_root, "must be a real directory")
            return
        for namespace_path in sorted(plugins_root.iterdir()):
            if namespace_path.is_symlink() or not namespace_path.is_dir():
                self.error(namespace_path, "namespace must be a real directory")
                continue
            namespace = namespace_path.name
            if len(namespace) > 64 or not NAME_PATTERN.fullmatch(namespace):
                self.error(namespace_path, "namespace must use kebab-case and be at most 64 characters")
                continue
            for package_path in sorted(namespace_path.iterdir()):
                plugin_id = package_path.name
                if package_path.is_symlink() or not package_path.is_dir():
                    self.error(package_path, "plugin package must be a real directory")
                elif len(plugin_id) > 64 or not NAME_PATTERN.fullmatch(plugin_id):
                    self.error(package_path, "plugin directory must use kebab-case and be at most 64 characters")
                else:
                    self.validate_plugin_package(namespace, package_path)

    def validate_plugin_package(self, namespace: str, package_path: Path) -> None:
        latest_version = self.validate_alias(package_path, "latest")
        versions: dict[str, Path] = {}
        for child in sorted(package_path.iterdir()):
            if child.name == "latest":
                continue
            if not VERSION_DIR_PATTERN.fullmatch(child.name):
                self.error(child, "plugin package may contain only exact versions and latest")
            elif child.is_symlink() or not child.is_dir():
                self.error(child, "exact version must be a real directory")
            else:
                versions[child.name.removeprefix("v")] = child
        if not versions:
            self.error(package_path, "must contain at least one exact version directory")
            return
        if latest_version is not None and latest_version != max(versions, key=semver_key):
            self.error(package_path / "latest", "must target the highest published semantic version")
        if latest_version is not None:
            self.current_plugins.setdefault(namespace, {})[package_path.name] = latest_version
        for version_path in versions.values():
            self.plugin_roots.add(version_path.relative_to(self.root).as_posix())
            self.validate_plugin_version(namespace, package_path.name, version_path)

    def validate_marketplaces(self) -> None:
        try:
            marketplaces = render_marketplaces(self.current_plugins)
        except ManifestError as error:
            self.error("plugins", str(error))
            return
        for path in MARKETPLACE_PATHS:
            expected = marketplaces.get(path)
            try:
                actual = read_marketplace(self.root, path)
            except (ManifestError, OSError) as error:
                self.error(path, f"cannot read marketplace: {error}; run task manifest")
                continue
            if expected is None:
                if actual is not None:
                    self.error(path, "marketplace is obsolete; run task manifest")
            elif actual is None:
                self.error(path, "marketplace is missing; run task manifest")
            elif actual != expected.encode():
                self.error(path, "marketplace is stale; run task manifest")

    def validate_plugin_version(self, namespace: str, plugin_id: str, version_path: Path) -> None:
        error_count = len(self.errors)
        try:
            snapshot = self.payload_snapshot(version_path, excluded=set())
        except OSError as error:
            self.error(version_path, f"cannot read plugin payload: {error}")
            return
        if len(self.errors) != error_count:
            return
        for required in ("plugin.json", "README.md"):
            if required not in snapshot:
                self.error(version_path / required, "required plugin file must be a real file")

        for child in sorted(version_path.iterdir()):
            if not child.is_dir():
                if child.name not in PLUGIN_MANIFESTS | {"README.md", "LICENSE"}:
                    self.error(child, "file is not allowed in plugin payload")
            elif child.name == "com.github.copilot":
                for entry in child.iterdir():
                    if entry.name != "agents" or not entry.is_dir():
                        self.error(entry, "only the agents directory is allowed in the Copilot overlay")
                    else:
                        for profile in entry.iterdir():
                            if not profile.is_file() or profile.suffix != ".md":
                                self.error(profile, "Copilot profiles must be direct Markdown files")
            elif child.name == "agents":
                continue
            elif child.name == "skills":
                for skill in sorted(child.iterdir()):
                    if not skill.is_dir():
                        self.error(skill, "embedded skill must be a directory")
            elif f"{child.name}/plugin.json" in PLUGIN_MANIFESTS:
                if f"{child.name}/plugin.json" not in snapshot:
                    self.error(child / "plugin.json", "vendor manifest must be a real file")
                for entry in sorted(child.iterdir()):
                    if entry.name != "plugin.json":
                        self.error(entry, "entry is not allowed in vendor manifest directory")
            else:
                self.error(child, "directory is not allowed in plugin payload")

        version = version_path.name.removeprefix("v")
        for relative in sorted(snapshot):
            if relative.startswith("skills/"):
                continue
            path = version_path / relative
            if path.stat().st_mode & 0o111:
                self.error(path, "executable files are only allowed inside embedded skills")
            if relative in PLUGIN_MANIFESTS:
                self.validate_plugin_manifest(path, plugin_id, version)
            elif relative.startswith(("agents/", "com.github.copilot/agents/")):
                self.agent_plugins.add(f"plugin:{namespace}/{plugin_id}@{version}")
                self.validate_plugin_agent(path)

        if "README.md" in snapshot:
            coordinate = f"plugin:{namespace}/{plugin_id}@{version}"
            self.plugin_members[coordinate] = self.validate_embedded_skills(namespace, version_path)

    def validate_plugin_manifest(self, path: Path, plugin_id: str, version: str) -> None:
        def unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            document: dict[str, Any] = {}
            for key, value in pairs:
                if key in document:
                    raise ValueError(f"duplicate JSON key {key!r}")
                document[key] = value
            return document

        def invalid_constant(value: str) -> None:
            raise ValueError(f"invalid JSON constant {value}")

        try:
            document = json.loads(
                path.read_text(encoding="utf-8"),
                object_pairs_hook=unique_keys,
                parse_constant=invalid_constant,
            )
        except (OSError, ValueError, RecursionError) as error:
            self.error(path, f"invalid JSON manifest: {error}")
            return
        if not isinstance(document, dict):
            self.error(path, "plugin manifest must be a JSON object")
            return
        for key in sorted(document.keys() - PLUGIN_MANIFEST_KEYS):
            self.error(path, f"plugin manifest key {key!r} is not allowed")
        if document.get("name") != plugin_id:
            self.error(path, f"manifest name must be {plugin_id}")
        if document.get("version") != version:
            self.error(path, f"manifest version must be {version}")
        for key in ("skills", "agents"):
            if key not in document:
                continue
            values = document[key]
            if not isinstance(values, list):
                values = [values]
            for value in values:
                if (
                    not isinstance(value, str)
                    or not value.strip()
                    or "\\" in value
                    or "\0" in value
                    or re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", value)
                    or any(part in {"", ".", ".."} for part in value.split("/"))
                ):
                    self.error(path, f"manifest {key} path must be relative and normalized: {value!r}")
                else:
                    root = path.parent.parent if path.parent.name in {".claude-plugin", ".codex-plugin"} else path.parent
                    if value.split("/")[0] != key or not (root / value).exists():
                        self.error(path, f"manifest {key} path must exist within {key}/: {value!r}")

    def validate_plugin_agent(self, path: Path) -> None:
        if path.suffix not in {".md", ".yaml", ".yml"}:
            self.error(path, "agent definition must be a Markdown or YAML file")
            return
        try:
            if path.suffix == ".md":
                document, _, _ = parse_frontmatter(path)
            else:
                document = parse_yaml(path.read_text(encoding="utf-8"), str(path))
        except (OSError, ValueError, RecursionError) as error:
            self.error(path, str(error))
            return
        for key in sorted(document.keys() - PLUGIN_AGENT_KEYS, key=repr):
            self.error(path, f"agent definition key {key!r} is not allowed")

    def validate_embedded_skills(self, namespace: str, version_path: Path) -> set[str]:
        readme = version_path / "README.md"
        try:
            text = readme.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            self.error(readme, f"cannot read plugin README: {error}")
            return set()
        listed: set[str] = set()
        namespaces: dict[tuple[str, str], str] = {}
        pattern = rf"(?<![\w./@+-]){DEPENDENCY_PATTERN.pattern}(?![\w/@+-]|\.[\w.+-])"
        for match in re.finditer(pattern, text):
            coordinate = match[0]
            if coordinate in listed:
                self.error(readme, f"duplicate embedded skill coordinate {coordinate}")
            listed.add(coordinate)
            skill_namespace, skill_id, version = match.group(1, 2, 3)
            namespaces[(skill_id, version)] = skill_namespace

        embedded: set[str] = set()
        for skill in sorted(version_path.glob("skills/*")):
            if not skill.is_dir():
                continue
            skill_file = skill / "SKILL.md"
            try:
                frontmatter, _, _ = parse_frontmatter(skill_file)
            except (ValueError, RecursionError) as error:
                self.error(skill_file, str(error))
                continue
            metadata = frontmatter.get("metadata", {})
            if not isinstance(metadata, dict):
                self.error(skill_file, "metadata must be a mapping")
                continue
            version = metadata.get("skm-version", "")
            if not isinstance(version, str):
                self.error(skill_file, "metadata skm-version must be a string")
                continue
            version = version or frontmatter.get("version")
            if not isinstance(version, str) or not SEMVER_PATTERN.fullmatch(version):
                self.error(skill_file, "embedded skill must declare an exact semantic version")
                continue

            skill_namespace = namespaces.get((skill.name, version), namespace)
            coordinate = f"{skill_namespace}/{skill.name}@{version}"
            embedded.add(coordinate)
            if coordinate in self.withdrawn:
                self.error(skill, f"plugin embeds withdrawn skill {coordinate}")
                continue
            release = self.releases.get(coordinate)
            if release is None:
                self.error(skill, f"embedded skill release is not published: {coordinate}")
                continue
            try:
                snapshot = self.payload_snapshot(skill, excluded=set())
                published = self.payload_snapshot(release.path, excluded=set())
                if snapshot != published or any(
                    stat.S_IMODE((skill / relative).stat().st_mode)
                    != stat.S_IMODE((release.path / relative).stat().st_mode)
                    for relative in snapshot
                ):
                    self.error(skill, f"embedded skill must exactly match {coordinate}, including file modes")
            except OSError as error:
                self.error(skill, f"cannot compare embedded skill with {coordinate}: {error}")

        for coordinate in sorted(embedded - listed):
            self.error(readme, f"missing embedded skill coordinate {coordinate}")
        for coordinate in sorted(listed - embedded):
            self.error(readme, f"extra embedded skill coordinate {coordinate}")
        return embedded

    def payload_snapshot(self, path: Path, excluded: set[str]) -> dict[str, tuple[int, str]]:
        snapshot: dict[str, tuple[int, str]] = {}
        file_count = 0
        byte_count = 0
        for directory, directories, files in os.walk(path, followlinks=False):
            directory_path = Path(directory)
            kept: list[str] = []
            for name in directories:
                child = directory_path / name
                if directory_path == path and name in excluded:
                    continue
                if child.is_symlink():
                    self.error(child, "payload directories must not be symlinks")
                    continue
                if not child.is_dir():
                    self.error(child, "unsupported payload entry type")
                    continue
                kept.append(name)
            directories[:] = kept
            for name in files:
                child = directory_path / name
                if directory_path == path and name in excluded:
                    continue
                relative = child.relative_to(path).as_posix()
                mode = child.lstat().st_mode
                if stat.S_ISLNK(mode):
                    self.error(child, "payload files must not be symlinks")
                    continue
                if not stat.S_ISREG(mode):
                    self.error(child, "unsupported payload entry type")
                    continue
                size = child.stat().st_size
                file_count += 1
                byte_count += size
                if file_count > MAX_PACKAGE_FILES or byte_count > MAX_PACKAGE_BYTES:
                    continue
                content = child.read_bytes()
                if len(content) != size:
                    self.error(child, "payload changed while it was being validated")
                    continue
                snapshot[relative] = (
                    0o755 if mode & stat.S_IXUSR else 0o644,
                    hashlib.sha256(content).hexdigest(),
                )
        if file_count == 0:
            self.error(path, "package payload must contain at least one file")
        if file_count > MAX_PACKAGE_FILES:
            self.error(path, f"package payload exceeds {MAX_PACKAGE_FILES} files")
        if byte_count > MAX_PACKAGE_BYTES:
            self.error(path, f"package payload exceeds {MAX_PACKAGE_BYTES} bytes")
        return snapshot

    def parse_release(
        self,
        namespace: str,
        skill_id: str,
        path: Path,
        expected_version: str | None,
    ) -> ReleasedSkill | None:
        skill_path = path / "SKILL.md"
        if not skill_path.is_file() or skill_path.is_symlink():
            self.error(skill_path, "must be a real file")
            return None
        try:
            frontmatter, header, body = parse_frontmatter(skill_path)
        except ValueError as error:
            self.error(skill_path, str(error))
            return None
        # See SKILL_STRUCTURE.md, "Agent Portability", for the agents that
        # require these frontmatter rules and limits. Review before relaxing them.
        if frontmatter.get("name") != skill_id:
            self.error(skill_path, f"frontmatter name must be {skill_id}")
        description = frontmatter.get("description")
        if not isinstance(description, str) or not description.strip():
            self.error(skill_path, "description must be a non-empty string")
        elif len(description) > 1024:
            self.error(skill_path, "description must not exceed 1024 characters")

        metadata_value = frontmatter.get("metadata", {})
        if not isinstance(metadata_value, dict):
            self.error(skill_path, "metadata must be a mapping")
            metadata: dict[str, str] = {}
        else:
            metadata = {}
            for key, value in metadata_value.items():
                if not isinstance(key, str) or not isinstance(value, str):
                    self.error(skill_path, "metadata keys and values must be strings")
                    continue
                metadata[key] = value
        top_version = frontmatter.get("version")
        if top_version is not None and not isinstance(top_version, str):
            self.error(skill_path, "top-level version must be a string")
        version = metadata.get("skm-version") or (top_version if isinstance(top_version, str) else "")
        if not SEMVER_PATTERN.fullmatch(version):
            self.error(skill_path, "release must declare an exact semantic version")
            return None
        if expected_version is not None and version != expected_version:
            self.error(skill_path, f"declared version must be {expected_version}")

        dependencies: tuple[str, ...] = ()
        raw_dependencies = metadata.get("skm-dependencies", "")
        if raw_dependencies:
            parts = tuple(item.strip() for item in raw_dependencies.split(","))
            if any(not item for item in parts) or raw_dependencies != ", ".join(parts):
                self.error(skill_path, "skm-dependencies must be a canonical comma-and-space list")
            if len(parts) != len(set(parts)):
                self.error(skill_path, "skm-dependencies must not contain duplicates")
            for dependency in parts:
                if not DEPENDENCY_PATTERN.fullmatch(dependency):
                    self.error(skill_path, f"invalid exact dependency coordinate {dependency!r}")
            dependencies = parts

        release = ReleasedSkill(namespace, skill_id, version, path, metadata, dependencies)
        if namespace == "workspace":
            self.validate_workspace_release(release, skill_path, header, body)
        return release

    def validate_workspace_release(
        self,
        release: ReleasedSkill,
        skill_path: Path,
        header: str,
        body: str,
    ) -> None:
        metadata = release.metadata
        missing = sorted(WORKSPACE_METADATA - metadata.keys())
        if missing:
            self.error(skill_path, "missing Workspace release metadata: " + ", ".join(missing))
            return
        if metadata["skm-version"] != release.version:
            self.error(skill_path, "skm-version must match the exact package version")
        if metadata["skm-source-repository"] != SOURCE_REPOSITORY:
            self.error(skill_path, f"skm-source-repository must be {SOURCE_REPOSITORY}")
        if not REVISION_PATTERN.fullmatch(metadata["skm-source-revision"]):
            self.error(skill_path, "skm-source-revision must be a full lowercase Git commit hash")
        expected_path = f"workspace/instructions/skills/{release.skill_id}"
        if metadata["skm-source-path"] != expected_path:
            self.error(skill_path, f"skm-source-path must be {expected_path}")
        if not INTEGRITY_PATTERN.fullmatch(metadata["skm-source-integrity"]):
            self.error(skill_path, "skm-source-integrity must be a sha256 digest")
        if not SEMVER_PATTERN.fullmatch(metadata["workspace-toolkit-version"]):
            self.error(skill_path, "workspace-toolkit-version must be an exact semantic version")
        if not re.fullmatch(r"(?:0|[1-9]\d*)\.x", metadata["workspace-docs-compatibility"]):
            self.error(skill_path, "workspace-docs-compatibility must be a major compatibility line")
        if not SEMVER_PATTERN.fullmatch(metadata["minimum-skm-version"]):
            self.error(skill_path, "minimum-skm-version must be an exact semantic version")
        if semver_key(metadata["minimum-skm-version"]) < semver_key("0.4.0"):
            self.error(skill_path, "Workspace packages require minimum-skm-version 0.4.0 or newer")
        if metadata["skm-adapter-compatibility"] != "2.x":
            self.error(skill_path, "skm-adapter-compatibility must be 2.x")
        if VERSION_DIR_PATTERN.fullmatch(release.path.name):
            try:
                computed = source_tree_hash(release.path, header, body)
            except (OSError, ValueError) as error:
                self.error(skill_path, f"cannot verify source integrity: {error}")
            else:
                if metadata["skm-source-integrity"] != computed:
                    self.error(skill_path, "skm-source-integrity does not match reconstructed canonical source")

    def validate_dependencies(self) -> None:
        graph: dict[str, tuple[str, ...]] = {}
        for coordinate, release in self.releases.items():
            graph[coordinate] = release.dependencies
            for dependency in release.dependencies:
                match = DEPENDENCY_PATTERN.fullmatch(dependency)
                if not match:
                    continue
                if dependency not in self.releases:
                    self.error(release.path / "SKILL.md", f"dependency is not published: {dependency}")
        active: list[str] = []
        complete: set[str] = set()

        def visit(coordinate: str) -> None:
            if coordinate in active:
                cycle = active[active.index(coordinate) :] + [coordinate]
                self.error("skills", "dependency cycle: " + " -> ".join(cycle))
                return
            if coordinate in complete:
                return
            active.append(coordinate)
            for dependency in graph.get(coordinate, ()):
                if dependency in graph:
                    visit(dependency)
            active.pop()
            complete.add(coordinate)

        for coordinate in sorted(graph):
            visit(coordinate)

    def validate_namespace_manifest(self, namespace: str, path: Path) -> None:
        current_packages = {
            skill_id: release
            for (package_namespace, skill_id), release in self.current.items()
            if package_namespace == namespace
        }
        current_plugins = self.current_plugins.get(namespace, {})
        if not current_packages and not current_plugins:
            if path.exists() or path.is_symlink():
                self.error(path, "must not exist without namespace packages or plugins")
            return
        if not path.exists() and not path.is_symlink() and (namespace != "workspace" or not current_packages):
            return
        if not path.is_file() or path.is_symlink():
            self.error(path, "namespace manifest must be a real file")
            return
        if path.stat().st_size > 256 * 1024:
            self.error(path, "must not exceed 262144 bytes")
            return
        try:
            manifest = parse_yaml(path.read_text(encoding="utf-8"), str(path))
        except (OSError, UnicodeError, ValueError) as error:
            self.error(path, str(error))
            return
        self.manifests[namespace] = manifest
        allowed = {*HISTORY_KEYS, "schema_version", "namespace", "packages", "bundles", "plugins"}
        provenance_fields = {
            "toolkit_version", "source_repository", "source_revision",
            "workspace_docs_compatibility", "minimum_skm_version",
            "skm_adapter_compatibility",
        }
        if namespace == "workspace":
            allowed.update(provenance_fields)
        unknown = sorted(set(manifest) - allowed, key=str)
        if unknown:
            self.error(path, "unknown manifest fields: " + ", ".join(map(str, unknown)))
        schema = manifest.get("schema_version")
        if not isinstance(schema, int) or schema not in ({1, 2} if namespace == "workspace" else {2}) or manifest.get("namespace") != namespace:
            self.error(path, "unsupported namespace manifest schema or namespace")
        packages_value = manifest.get("packages")
        if not isinstance(packages_value, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in packages_value.items()
        ):
            self.error(path, "packages must map skill ids to exact version strings")
            return
        expected = {skill_id: release.version for skill_id, release in current_packages.items()}
        if packages_value != expected or list(packages_value) != sorted(packages_value):
            self.error(path, "package inventory must exactly match sorted namespace root/current releases")
        if any(not NAME_PATTERN.fullmatch(skill_id) or not SEMVER_PATTERN.fullmatch(version)
               for skill_id, version in packages_value.items()):
            self.error(path, "packages contain an invalid exact coordinate")

        if "plugins" in manifest or current_plugins:
            plugins = manifest.get("plugins", {})
            if not isinstance(plugins, dict):
                self.error(path, "plugins must map plugin ids to exact version strings")
            else:
                remedy = "the Workspace packager must list it" if namespace == "workspace" else "run task manifest"
                for plugin_id in sorted(current_plugins.keys() - plugins.keys()):
                    self.error(path, f"missing plugin: {plugin_id}; {remedy}")
                for plugin_id, version in plugins.items():
                    if (not isinstance(plugin_id, str) or not NAME_PATTERN.fullmatch(plugin_id)
                            or not isinstance(version, str) or not SEMVER_PATTERN.fullmatch(version)):
                        self.error(path, f"plugins contain an invalid exact coordinate for {plugin_id!r}")
                        continue
                    if plugin_id not in current_plugins:
                        self.error(path, f"unknown plugin: {plugin_id}")
                    elif version != current_plugins[plugin_id]:
                        self.error(path, f"plugin {plugin_id} must match latest version {current_plugins[plugin_id]}")
                    if (namespace == "workspace" and "bundle_versions" not in manifest
                            and version != manifest.get("toolkit_version")):
                        self.error(path, f"plugin {plugin_id} must match toolkit_version")

        bundles = manifest.get("bundles")
        if schema == 1 and "bundles" in manifest:
            self.error(path, "schema 1 cannot declare bundles")
        if schema == 2 and namespace == "workspace" and not isinstance(bundles, dict):
            self.error(path, "schema 2 Workspace manifest requires bundles")
        if bundles is not None:
            if not isinstance(bundles, dict) or (namespace == "workspace" and schema == 2 and not bundles):
                self.error(path, "bundles must be a non-empty mapping for Workspace schema 2")
            else:
                if not all(isinstance(key, str) for key in bundles) or list(bundles) != sorted(bundles, key=str):
                    self.error(path, "bundle identifiers must be sorted")
                for bundle_id, bundle in bundles.items():
                    if not isinstance(bundle_id, str) or not NAME_PATTERN.fullmatch(bundle_id):
                        self.error(path, f"invalid bundle identifier: {bundle_id!r}")
                        continue
                    if not isinstance(bundle, dict) or set(bundle) != {"packages"}:
                        self.error(path, f"bundle {bundle_id} must contain only packages")
                        continue
                    members = bundle["packages"]
                    if not isinstance(members, list) or not members or any(
                        not isinstance(item, str) or not NAME_PATTERN.fullmatch(item) for item in members
                    ):
                        self.error(path, f"bundle {bundle_id} has invalid members")
                        continue
                    if members != sorted(set(members)) or any(item not in packages_value for item in members):
                        self.error(path, f"bundle {bundle_id} has duplicate, unsorted, or unknown members")
                if namespace == "workspace" and schema == 2:
                    all_bundle = bundles.get("all-workspace-skills")
                    if not isinstance(all_bundle, dict) or all_bundle.get("packages") != sorted(packages_value):
                        self.error(path, "all-workspace-skills must contain every namespace package exactly once")
        if any(key in manifest for key in HISTORY_KEYS):
            self.validate_bundle_history(namespace, path, manifest)
        if namespace != "workspace":
            return
        field_map = {
            "toolkit_version": "workspace-toolkit-version",
            "source_repository": "skm-source-repository",
            "source_revision": "skm-source-revision",
            "workspace_docs_compatibility": "workspace-docs-compatibility",
            "minimum_skm_version": "minimum-skm-version",
            "skm_adapter_compatibility": "skm-adapter-compatibility",
        }
        for manifest_field, metadata_field in field_map.items():
            value = manifest.get(manifest_field)
            if not isinstance(value, str):
                self.error(path, f"{manifest_field} must be a string")
                continue
            mismatched = sorted(
                skill_id
                for skill_id, release in current_packages.items()
                if release.metadata.get(metadata_field) != value
            )
            if mismatched:
                self.error(path, f"{manifest_field} disagrees with packages: " + ", ".join(mismatched))

    def validate_bundle_history(self, namespace: str, path: Path, manifest: dict[str, Any]) -> None:
        histories = manifest.get("bundle_versions")
        bundles = manifest.get("bundles")
        packages = manifest["packages"]
        if manifest.get("schema_version") != 2 or not isinstance(bundles, dict):
            self.error(path, "bundle history requires schema 2 and bundles")
            return
        if not isinstance(histories, dict) or not histories:
            self.error(path, "bundle_versions must be a non-empty mapping")
            return
        if not all(numeric_version(version) for version in packages.values()):
            self.error(path, "bundle history requires numeric package versions")
        attachments = manifest.get("bundle_plugins", {})
        if not isinstance(attachments, dict) or ("bundle_plugins" in manifest and not attachments):
            self.error(path, "bundle_plugins must be a non-empty mapping")
            return
        for name, entries in attachments.items():
            if name not in histories or not isinstance(entries, dict) or not entries:
                self.error(path, f"invalid or orphaned bundle_plugins history for {name!r}")
            elif isinstance(histories[name], dict) and entries.keys() - histories[name].keys():
                self.error(path, f"bundle_plugins for {name} requires matching bundle_versions releases")

        for name, releases in histories.items():
            bundle = bundles.get(name)
            if not isinstance(bundle, dict) or not isinstance(releases, dict) or not releases:
                self.error(path, f"empty or orphaned bundle_versions history for {name!r}")
                continue
            if not all(numeric_version(key) for key in releases):
                self.error(path, f"bundle {name} requires numeric release keys")
                continue
            latest = max(releases, key=semver_key)
            entries = attachments.get(name, {})
            for version, members in releases.items():
                label = f"{name}@{version}"
                if not isinstance(members, dict) or not members:
                    self.error(path, f"{label} must have a non-empty member mapping")
                    continue
                coordinates = set()
                for skill, pin in members.items():
                    if not isinstance(skill, str) or not NAME_PATTERN.fullmatch(skill) or not numeric_version(pin):
                        self.error(path, f"{label} has an invalid member or non-numeric pin")
                        continue
                    coordinate = f"{namespace}/{skill}@{pin}"
                    coordinates.add(coordinate)
                    if coordinate in self.withdrawn:
                        if version == latest:
                            self.error(path, f"{label} has withdrawn current member {coordinate}")
                    elif coordinate not in self.releases:
                        self.error(path, f"{label} member is unpublished: {coordinate}")
                if version == latest and (
                    sorted(members, key=str) != bundle.get("packages")
                    or any(packages.get(skill) != pin for skill, pin in members.items())
                ):
                    self.error(path, f"{label} must match current bundles and packages")
                if isinstance(entries, dict) and version in entries:
                    self.validate_attachment(
                        path, namespace, name, version, entries[version], coordinates, version == latest
                    )

    def validate_attachment(
        self, path: Path, namespace: str, name: str, version: str, entry: Any,
        members: set[str], current: bool,
    ) -> None:
        label = f"{name}@{version}"
        if (not isinstance(entry, dict) or entry.keys() - {"id", "enhancements"}
                or not isinstance(entry.get("id"), str) or not NAME_PATTERN.fullmatch(entry["id"])
                or ("enhancements" in entry and entry["enhancements"] != ["agents"])):
            self.error(path, f"{label} requires a plugin id and only optional enhancements [agents]")
            return
        plugin_id = entry["id"]
        coordinate = f"plugin:{namespace}/{plugin_id}@{version}"
        if coordinate in self.withdrawn:
            self.withdrawn_attachments.add((path.relative_to(self.root).as_posix(), name, version))
            return
        if coordinate not in self.plugin_members:
            self.error(path, f"{label} references missing plugin {coordinate}")
            return
        if self.plugin_members[coordinate] != members:
            self.error(path, f"{label} plugin must embed exactly the bundle members and versions")
        if ("enhancements" in entry) != (coordinate in self.agent_plugins):
            self.error(path, f"{label} enhancements must match plugin agent profiles")
        if current and namespace == "workspace" and (
            version != self.manifests[namespace].get("toolkit_version")
            or self.current_plugins.get(namespace, {}).get(plugin_id) != version
        ):
            self.error(path, f"plugin {plugin_id} must match toolkit_version and latest")

    def check_published_history(self, path: str, oid: str, current: dict[str, Any]) -> None:
        """Compare semantic entries even if the manifest or namespace was removed."""
        try:
            content = subprocess.check_output(
                ["git", "cat-file", "blob", oid], cwd=self.root, text=True, encoding="utf-8"
            )
            base = parse_yaml(content, path)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            self.error(path, f"cannot read published manifest: {error}")
            return
        if any(not isinstance(base.get(key, {}), dict) for key in HISTORY_KEYS):
            self.error(path, "invalid published bundle history")
            return
        for name, versions in base.get("bundle_versions", {}).items():
            if not isinstance(versions, dict) or not versions or not all(map(numeric_version, versions)):
                self.error(path, f"invalid published history for {name}")
                continue
            ceiling = max(versions, key=semver_key)
            for section in HISTORY_KEYS:
                published = base.get(section, {}).get(name, {})
                if not isinstance(published, dict):
                    self.error(path, f"invalid published {section} for {name}")
                    continue
                histories = current.get(section, {})
                releases = histories.get(name, {}) if isinstance(histories, dict) else {}
                if not isinstance(releases, dict):
                    releases = {}
                for key, value in published.items():
                    if section == "bundle_plugins":
                        self.withdrawn_attachments.discard((path, name, key))
                    if releases.get(key) != value:
                        self.error(path, f"published {section} entry {name}@{key} is immutable")
                for key in releases.keys() - published.keys():
                    if numeric_version(key) and semver_key(key) <= semver_key(ceiling):
                        self.error(path, f"{section} for {name} requires a new release above {ceiling}")

    def validate_withdrawal_history(self, base_ref: str) -> None:
        """Keep withdrawals permanent, so a withdrawn version is never published again."""
        try:
            listed = subprocess.run(
                ["git", "ls-tree", "-z", "--full-tree", base_ref, "--", WITHDRAWN_FILE],
                cwd=self.root,
                check=True,
                capture_output=True,
            ).stdout
            if not listed:
                return
            content = subprocess.run(
                ["git", "show", f"{base_ref}:{WITHDRAWN_FILE}"],
                cwd=self.root,
                check=True,
                capture_output=True,
            ).stdout
            entries = parse_yaml(content.decode("utf-8"), WITHDRAWN_FILE).get("withdrawn", [])
            if not isinstance(entries, list) or not all(
                isinstance(entry, dict) and isinstance(entry.get("coordinate"), str) for entry in entries
            ):
                raise ValueError("withdrawn must be a list of entries with coordinates")
        except (OSError, subprocess.CalledProcessError, ValueError) as error:
            self.error(WITHDRAWN_FILE, f"cannot read withdrawal ledger at {base_ref}: {error}")
            return
        missing = sorted({entry["coordinate"] for entry in entries} - self.withdrawn.keys())
        if missing:
            self.error(
                WITHDRAWN_FILE,
                f"withdrawals are permanent relative to {base_ref}; missing: " + ", ".join(missing),
            )

    def validate_immutability(self, base_ref: str) -> None:
        try:
            subprocess.run(
                ["git", "rev-parse", "--verify", f"{base_ref}^{{commit}}"],
                cwd=self.root,
                check=True,
                capture_output=True,
            )
            output = subprocess.run(
                ["git", "ls-tree", "-r", "-z", "--full-tree", base_ref, "--", "skills", "plugins"],
                cwd=self.root,
                check=True,
                capture_output=True,
            ).stdout
            object_format = subprocess.run(
                ["git", "rev-parse", "--show-object-format"],
                cwd=self.root,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError) as error:
            self.error("git", f"cannot inspect immutability base {base_ref}: {error}")
            return
        self.validate_withdrawal_history(base_ref)
        base_entries: dict[str, tuple[str, str]] = {}
        exact_roots: set[str] = set()
        for record in output.split(b"\0"):
            if not record:
                continue
            metadata, raw_path = record.split(b"\t", 1)
            mode, object_type, object_id = metadata.decode().split()
            if object_type != "blob":
                continue
            path = raw_path.decode()
            parts = path.split("/")
            if len(parts) == 3 and parts[0] == "skills" and parts[2] == "manifest.yaml":
                self.check_published_history(path, object_id, self.manifests.get(parts[1], {}))
            if (
                len(parts) < 5
                or parts[0] not in {"skills", "plugins"}
                or not VERSION_DIR_PATTERN.fullmatch(parts[3])
            ):
                continue
            exact_root = "/".join(parts[:4])
            exact_roots.add(exact_root)
            base_entries[path] = (mode, object_id)

        for path, name, version in self.withdrawn_attachments:
            self.error(path, f"{name}@{version} cannot introduce an already withdrawn plugin")

        new_versions: dict[str, list[str]] = {}
        for root in sorted(self.plugin_roots - exact_roots):
            plugin, version = root.rsplit("/", 1)
            new_versions.setdefault(plugin, []).append(version)
        for plugin, versions in new_versions.items():
            if len(versions) > 1:
                self.error(
                    plugin,
                    f"at most one new exact version is allowed relative to {base_ref}; "
                    "added: " + ", ".join(versions),
                )

        withdrawn_roots = {
            "{}/{}/{}/v{}".format(*self.split_coordinate(coordinate))
            for coordinate in self.withdrawn
        }
        base_entries = {
            path: entry
            for path, entry in base_entries.items()
            if "/".join(path.split("/")[:4]) not in withdrawn_roots
        }
        if object_format not in hashlib.algorithms_available:
            self.error("git", f"unsupported Git object format: {object_format}")
            return
        current_entries: dict[str, tuple[str, str]] = {}
        for exact_root in sorted(exact_roots):
            absolute_root = self.root / exact_root
            if not absolute_root.is_dir() or absolute_root.is_symlink():
                continue
            for path in sorted(absolute_root.rglob("*")):
                if path.is_dir() and not path.is_symlink():
                    continue
                mode_value = path.lstat().st_mode
                if stat.S_ISLNK(mode_value):
                    mode = "120000"
                    content = os.readlink(path).encode()
                elif stat.S_ISREG(mode_value):
                    mode = "100755" if mode_value & stat.S_IXUSR else "100644"
                    content = path.read_bytes()
                else:
                    continue
                header = f"blob {len(content)}\0".encode()
                object_id = hashlib.new(object_format, header + content).hexdigest()
                current_entries[path.relative_to(self.root).as_posix()] = (mode, object_id)
        if base_entries != current_entries:
            changed = sorted(set(base_entries) ^ set(current_entries))
            changed.extend(
                path
                for path in sorted(set(base_entries) & set(current_entries))
                if base_entries[path] != current_entries[path]
            )
            self.error(
                "registry",
                "published exact versions are immutable relative to "
                f"{base_ref}; changed entries: " + ", ".join(changed[:10]),
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--base-ref", help="Git revision whose exact versions must remain unchanged")
    arguments = parser.parse_args()
    validator = RegistryValidator(arguments.root, arguments.base_ref)
    errors = validator.validate()
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"Registry validation failed with {len(errors)} error(s)", file=sys.stderr)
        return 1
    print(
        f"Registry validation passed: {len(validator.packages)} packages, "
        f"{len(validator.releases)} exact releases"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
