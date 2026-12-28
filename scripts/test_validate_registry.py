#!/usr/bin/env python3
"""Regression tests for the registry validator."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from generate_manifests import MARKETPLACE_PATHS, current_plugins, render_marketplaces  # noqa: E402
from validate_registry import MAX_PACKAGE_BYTES, MAX_PACKAGE_FILES, RegistryValidator  # noqa: E402


REVISION = "1" * 40
PLUGIN_MANIFEST_PATHS = (
    "plugin.json",
    ".claude-plugin/plugin.json",
    ".codex-plugin/plugin.json",
    "gemini-extension.json",
)


def canonical_hash(files: dict[str, bytes]) -> str:
    hasher = hashlib.sha256()
    for relative, content in sorted(files.items()):
        encoded = relative.encode()
        hasher.update(struct.pack(">Q", len(encoded)))
        hasher.update(encoded)
        hasher.update(struct.pack(">Q", len(content)))
        hasher.update(content)
    return "sha256:" + hasher.hexdigest()


class RegistryValidatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "skills" / "workspace").mkdir(parents=True)
        self.packages: dict[str, str] = {}

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def create_package(
        self,
        skill_id: str,
        version: str = "0.1.0",
        dependencies: tuple[str, ...] = (),
    ) -> Path:
        canonical_skill = (
            "---\n"
            f"name: {skill_id}\n"
            f"description: Exercise the {skill_id} validation fixture.\n"
            "---\n\n"
            f"# {skill_id}\n"
        ).encode()
        canonical_files = {
            "SKILL.md": canonical_skill,
            "agents/openai.yaml": b'interface:\n  display_name: "Fixture"\n',
        }
        integrity = canonical_hash(canonical_files)
        dependency_line = ""
        if dependencies:
            dependency_line = (
                '  skm-dependencies: "' + ", ".join(dependencies) + '"\n'
            )
        released_skill = (
            "---\n"
            f"name: {skill_id}\n"
            f"description: Exercise the {skill_id} validation fixture.\n"
            "metadata:\n"
            f'  skm-version: "{version}"\n'
            '  skm-source-repository: "https://github.com/skills-yaml/workspace.git"\n'
            f'  skm-source-revision: "{REVISION}"\n'
            f'  skm-source-path: "workspace/instructions/skills/{skill_id}"\n'
            f'  skm-source-integrity: "{integrity}"\n'
            '  workspace-toolkit-version: "0.3.0"\n'
            '  workspace-docs-compatibility: "5.x"\n'
            '  minimum-skm-version: "0.4.0"\n'
            '  skm-adapter-compatibility: "2.x"\n'
            + dependency_line
            + "---\n\n"
            + f"# {skill_id}\n"
        )
        package = self.root / "skills" / "workspace" / skill_id
        version_path = package / f"v{version}"
        (version_path / "agents").mkdir(parents=True)
        (version_path / "SKILL.md").write_text(released_skill, encoding="utf-8")
        (version_path / "agents" / "openai.yaml").write_bytes(
            canonical_files["agents/openai.yaml"]
        )
        (package / "SKILL.md").write_text(released_skill, encoding="utf-8")
        (package / "agents").mkdir()
        (package / "agents" / "openai.yaml").write_bytes(
            canonical_files["agents/openai.yaml"]
        )
        (package / "latest").symlink_to(f"v{version}")
        (package / "default").symlink_to(f"v{version}")
        self.packages[skill_id] = version
        return package

    def write_manifest(self) -> None:
        manifest = {
            "schema_version": 1,
            "namespace": "workspace",
            "toolkit_version": "0.3.0",
            "source_repository": "https://github.com/skills-yaml/workspace.git",
            "source_revision": REVISION,
            "workspace_docs_compatibility": "5.x",
            "minimum_skm_version": "0.4.0",
            "skm_adapter_compatibility": "2.x",
            "packages": dict(sorted(self.packages.items())),
        }
        (self.root / "skills" / "workspace" / "manifest.yaml").write_text(
            yaml.safe_dump(manifest, sort_keys=False),
            encoding="utf-8",
        )

    def write_bundle_manifest(self, members: list[str] | None = None) -> Path:
        self.write_manifest()
        path = self.root / "skills/workspace/manifest.yaml"
        manifest = yaml.safe_load(path.read_text(encoding="utf-8"))
        manifest["schema_version"] = 2
        manifest["bundles"] = {
            "all-workspace-skills": {
                "packages": members if members is not None else sorted(self.packages)
            }
        }
        path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
        return path

    def create_generic_package(
        self,
        namespace: str,
        skill_id: str,
        version: str = "1.0.0",
    ) -> Path:
        content = (
            "---\n"
            f"name: {skill_id}\n"
            f'version: "{version}"\n'
            f"description: Exercise the {skill_id} generic fixture.\n"
            "---\n\n"
            f"# {skill_id}\n"
        )
        package = self.root / "skills" / namespace / skill_id
        version_path = package / f"v{version}"
        version_path.mkdir(parents=True)
        (version_path / "SKILL.md").write_text(content, encoding="utf-8")
        (package / "SKILL.md").write_text(content, encoding="utf-8")
        (package / "latest").symlink_to(f"v{version}")
        (package / "default").symlink_to(f"v{version}")
        return package

    def errors(self, base_ref: str | None = None) -> list[str]:
        return RegistryValidator(self.root, base_ref).validate()

    def create_plugin(
        self,
        skill: Path,
        namespace: str = "examples",
        plugin_id: str = "fixture-plugin",
        version: str = "1.0.0",
    ) -> Path:
        plugin = self.root / "plugins" / namespace / plugin_id / f"v{version}"
        skill_id = skill.parent.name
        shutil.copytree(skill, plugin / "skills" / skill_id)
        manifest = {"name": plugin_id, "version": version, "skills": "skills"}
        for relative in PLUGIN_MANIFEST_PATHS:
            path = plugin / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(manifest), encoding="utf-8")
        coordinate = f"{skill.parents[1].name}/{skill_id}@{skill.name.removeprefix('v')}"
        (plugin / "README.md").write_text(f"Includes `{coordinate}`.\n", encoding="utf-8")
        latest = plugin.parent / "latest"
        latest.unlink(missing_ok=True)
        latest.symlink_to(plugin.name)
        return plugin

    def write_marketplaces(self) -> None:
        marketplaces = render_marketplaces(current_plugins(self.root))
        for relative in MARKETPLACE_PATHS:
            path = self.root / relative
            if relative in marketplaces:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(marketplaces[relative].encode())
            else:
                path.unlink(missing_ok=True)

    def replace_in_payload(self, package: Path, old: str, new: str) -> None:
        for skill_path in (package / "SKILL.md", package / "v0.1.0" / "SKILL.md"):
            skill_path.write_text(
                skill_path.read_text(encoding="utf-8").replace(old, new),
                encoding="utf-8",
            )

    def test_accepts_valid_workspace_packages_and_dependency(self) -> None:
        self.create_package("write-spec")
        self.create_package("wk-spec", dependencies=("workspace/write-spec@0.1.0",))
        self.write_manifest()
        self.assertEqual(self.errors(), [])

    def test_accepts_schema_two_workspace_bundle(self) -> None:
        self.create_package("write-spec")
        self.create_package("wk-spec")
        self.write_bundle_manifest()
        self.assertEqual(self.errors(), [])

    def test_rejects_incomplete_or_malformed_workspace_bundle(self) -> None:
        self.create_package("write-spec")
        self.create_package("wk-spec")
        cases = {
            "missing": ["write-spec"],
            "duplicate": ["write-spec", "write-spec", "wk-spec"],
            "unknown": ["write-spec", "wk-spec", "other"],
            "unsorted": ["write-spec", "wk-spec"],
        }
        for name, members in cases.items():
            with self.subTest(name=name):
                self.write_bundle_manifest(members)
                self.assertTrue(any("all-workspace-skills" in error or "bundle" in error for error in self.errors()))

    def test_rejects_workspace_bundle_without_provenance(self) -> None:
        self.create_package("write-spec")
        path = self.write_bundle_manifest()
        manifest = yaml.safe_load(path.read_text(encoding="utf-8"))
        del manifest["source_revision"]
        path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
        self.assertTrue(any("source_revision" in error for error in self.errors()))

    def test_rejects_malformed_schema_without_crashing(self) -> None:
        self.create_package("write-spec")
        path = self.write_bundle_manifest()
        manifest = yaml.safe_load(path.read_text(encoding="utf-8"))
        manifest["schema_version"] = [2]
        path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
        self.assertTrue(any("unsupported namespace manifest schema" in error for error in self.errors()))

    def test_accepts_generic_namespace_bundle(self) -> None:
        self.create_generic_package("skills-yaml", "skill-creator")
        self.create_generic_package("skills-yaml", "skill-reviewer")
        manifest = {
            "schema_version": 2,
            "namespace": "skills-yaml",
            "packages": {"skill-creator": "1.0.0", "skill-reviewer": "1.0.0"},
            "bundles": {"authoring-toolkit": {"packages": ["skill-creator", "skill-reviewer"]}},
        }
        path = self.root / "skills/skills-yaml/manifest.yaml"
        path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
        self.assertEqual(self.errors(), [])
        manifest["packages"]["skill-creator"] = "1.0.1"
        path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
        self.assertTrue(any("package inventory" in error for error in self.errors()))

    def test_accepts_exact_dependency_from_another_namespace(self) -> None:
        self.create_generic_package("shared", "helper")
        self.create_package(
            "wk-spec",
            dependencies=("shared/helper@1.0.0",),
        )
        self.write_manifest()
        self.assertEqual(self.errors(), [])

    def test_accepts_64_character_names(self) -> None:
        self.create_generic_package("a" * 64, "b" * 64)
        self.assertEqual(self.errors(), [])

    def test_rejects_65_character_skill_name(self) -> None:
        skill_id = "b" * 65
        self.create_generic_package("shared", skill_id)
        self.assertIn(
            f"skills/shared/{skill_id}: "
            "skill directory must use kebab-case and be at most 64 characters",
            self.errors(),
        )

    def test_rejects_65_character_namespace(self) -> None:
        namespace = "a" * 65
        self.create_generic_package(namespace, "helper")
        self.assertIn(
            f"skills/{namespace}: "
            "namespace must use kebab-case and be at most 64 characters",
            self.errors(),
        )

    def test_rejects_root_current_drift(self) -> None:
        package = self.create_package("wk-spec")
        self.write_manifest()
        (package / "SKILL.md").write_text(
            (package / "SKILL.md").read_text(encoding="utf-8") + "\nDrift.\n",
            encoding="utf-8",
        )
        self.assertTrue(any("root/current payload" in item for item in self.errors()))

    def test_rejects_alias_escape(self) -> None:
        package = self.create_package("wk-spec")
        self.write_manifest()
        (package / "latest").unlink()
        (package / "latest").symlink_to("../../outside")
        self.assertTrue(any("alias must target" in item for item in self.errors()))

    def test_rejects_symlinked_exact_version(self) -> None:
        package = self.create_package("wk-spec")
        self.write_manifest()
        shutil.rmtree(package / "v0.1.0")
        (package / "v0.1.1").mkdir()
        (package / "v0.1.0").symlink_to("v0.1.1")
        self.assertTrue(any("exact version must be a real directory" in item for item in self.errors()))

    def test_rejects_symlink_inside_version_payload(self) -> None:
        package = self.create_package("wk-spec")
        self.write_manifest()
        (package / "v0.1.0" / "escape").symlink_to("../../outside")
        self.assertTrue(any("payload files must not be symlinks" in item for item in self.errors()))

    def test_rejects_missing_dependency(self) -> None:
        self.create_package(
            "wk-spec",
            dependencies=("workspace/write-spec@0.1.0",),
        )
        self.write_manifest()
        self.assertTrue(any("dependency is not published" in item for item in self.errors()))

    def test_rejects_dependency_cycle(self) -> None:
        self.create_package("one", dependencies=("workspace/two@0.1.0",))
        self.create_package("two", dependencies=("workspace/one@0.1.0",))
        self.write_manifest()
        self.assertTrue(any("dependency cycle" in item for item in self.errors()))

    def test_rejects_source_integrity_mismatch(self) -> None:
        package = self.create_package("wk-spec")
        self.write_manifest()
        self.replace_in_payload(package, "sha256:", "sha256:" + "0" * 64 + " # ")
        self.assertTrue(any("skm-source-integrity" in item for item in self.errors()))

    def test_rejects_manifest_inventory_mismatch(self) -> None:
        self.create_package("wk-spec")
        self.write_manifest()
        manifest_path = self.root / "skills" / "workspace" / "manifest.yaml"
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        manifest["packages"] = {}
        manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
        self.assertTrue(any("package inventory" in item for item in self.errors()))

    def test_rejects_duplicate_frontmatter_keys(self) -> None:
        package = self.create_package("wk-spec")
        self.write_manifest()
        for skill_path in (package / "SKILL.md", package / "v0.1.0" / "SKILL.md"):
            content = skill_path.read_text(encoding="utf-8")
            skill_path.write_text(content.replace("name: wk-spec\n", "name: wk-spec\nname: duplicate\n"), encoding="utf-8")
        self.assertTrue(any("duplicate YAML key" in item for item in self.errors()))

    def test_rejects_non_scalar_yaml_mapping_key_cleanly(self) -> None:
        package = self.create_package("wk-spec")
        self.write_manifest()
        for skill_path in (package / "SKILL.md", package / "v0.1.0" / "SKILL.md"):
            content = skill_path.read_text(encoding="utf-8")
            skill_path.write_text(
                content.replace("---\nname:", "---\n? [invalid]\n: value\nname:", 1),
                encoding="utf-8",
            )
        errors = self.errors()
        self.assertTrue(any("mapping keys must be scalar" in item for item in errors))

    def test_accepts_valid_plugin(self) -> None:
        skill = self.create_generic_package("examples", "runner")
        for payload in (skill, skill / "v1.0.0"):
            script = payload / "scripts" / "run.sh"
            script.parent.mkdir()
            script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            script.chmod(0o755)
        plugin = self.create_plugin(skill / "v1.0.0")
        agents = plugin / "agents"
        agents.mkdir()
        (agents / "helper.md").write_text("---\nname: helper\n---\nHelp.\n", encoding="utf-8")
        (agents / "other.yaml").write_text("name: other\ntools: [Read]\n", encoding="utf-8")
        (agents / "group").mkdir()
        (agents / "group" / "third.yml").write_text("name: third\nskills: [runner]\n", encoding="utf-8")
        (plugin / "LICENSE").write_text("Fixture license\n", encoding="utf-8")
        manifest = plugin / "plugin.json"
        document = json.loads(manifest.read_text(encoding="utf-8"))
        document.update(
            agents=["agents/helper.md", "agents/other.yaml"],
            homepage="https://example.org",
            repository="https://example.org/source",
        )
        manifest.write_text(json.dumps(document), encoding="utf-8")
        self.write_marketplaces()
        self.assertEqual(self.errors(), [])

    def test_accepts_plugin_name_boundaries(self) -> None:
        namespace = "n" * 64
        skill = self.create_generic_package(namespace, "runner")
        self.create_plugin(skill / "v1.0.0", namespace=namespace, plugin_id="p" * 64)
        self.write_marketplaces()
        self.assertEqual(self.errors(), [])

    def test_rejects_stale_or_missing_marketplaces(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        self.create_plugin(skill)
        self.write_marketplaces()
        self.assertEqual(self.errors(), [])
        for relative in MARKETPLACE_PATHS:
            with self.subTest(path=relative):
                path = self.root / relative
                original = path.read_bytes()
                path.write_bytes(original.replace(b"\n", b"\r\n"))
                self.assertEqual(self.errors(), [f"{relative}: marketplace is stale; run task manifest"])

                path.unlink()
                self.assertEqual(self.errors(), [f"{relative}: marketplace is missing; run task manifest"])
                self.assertFalse(path.exists())

                for entry_type in ("symlink", "directory"):
                    with self.subTest(entry_type=entry_type):
                        if entry_type == "symlink":
                            path.symlink_to(self.root / "missing")
                        else:
                            path.mkdir()
                        self.assertEqual(self.errors(), [
                            f"{relative}: cannot read marketplace: marketplace must be a real file; run task manifest",
                        ])
                        if entry_type == "symlink":
                            path.unlink()
                        else:
                            path.rmdir()
                path.write_bytes(original)

        shutil.rmtree(self.root / "plugins")
        self.assertCountEqual(self.errors(), [
            f"{relative}: marketplace is obsolete; run task manifest" for relative in MARKETPLACE_PATHS
        ])

    def test_accepts_plugin_namespace_manifest(self) -> None:
        skill = self.create_generic_package("examples", "runner")
        self.create_plugin(skill / "v1.0.0")
        self.write_marketplaces()
        (skill.parent / "manifest.yaml").write_text(
            'schema_version: 2\nnamespace: examples\npackages:\n  runner: "1.0.0"\n'
            'plugins:\n  fixture-plugin: "1.0.0"\n',
            encoding="utf-8",
        )
        self.assertEqual(self.errors(), [])

    def test_rejects_invalid_plugins_map(self) -> None:
        skill = self.create_generic_package("examples", "runner")
        self.create_plugin(skill / "v1.0.0")
        self.write_marketplaces()
        manifest = skill.parent / "manifest.yaml"
        for plugins, message in (
            (None, "plugins must map plugin ids to exact version strings"),
            ({"fixture-plugin": "1.0.0", "ghost": "1.0.0"}, "unknown plugin: ghost"),
            ({"fixture-plugin": "1.0.0", "Bad_Name": "1.0.0"}, "plugins contain an invalid exact coordinate for 'Bad_Name'"),
            ({"fixture-plugin": "latest"}, "plugins contain an invalid exact coordinate for 'fixture-plugin'"),
            ({"fixture-plugin": "2.0.0"}, "plugin fixture-plugin must match latest version 1.0.0"),
        ):
            with self.subTest(plugins=plugins):
                manifest.write_text(yaml.safe_dump({
                    "schema_version": 2, "namespace": "examples", "packages": {"runner": "1.0.0"},
                    "plugins": plugins,
                }), encoding="utf-8")
                self.assertEqual(self.errors(), [f"skills/examples/manifest.yaml: {message}"])

    def test_rejects_plugin_id_shared_by_two_namespaces(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        self.create_plugin(skill)
        self.write_marketplaces()
        self.create_plugin(skill, namespace="tools", version="2.0.0")
        self.assertEqual(self.errors(), [
            "plugins: plugin ID fixture-plugin must be unique across namespaces: "
            "plugin:examples/fixture-plugin@1.0.0, plugin:tools/fixture-plugin@2.0.0",
        ])

    def test_rejects_manifest_that_omits_a_current_plugin(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        self.create_plugin(skill)
        self.create_plugin(skill, plugin_id="other-plugin")
        self.write_marketplaces()
        self.assertEqual(self.errors(), [])
        manifest = self.root / "skills/examples/manifest.yaml"
        base = 'schema_version: 2\nnamespace: examples\npackages:\n  runner: "1.0.0"\n'
        fixture, other = (
            f"skills/examples/manifest.yaml: missing plugin: {plugin_id}; run task manifest"
            for plugin_id in ("fixture-plugin", "other-plugin")
        )
        for plugins, errors in (
            ("", [fixture, other]),
            ("plugins: {}\n", [fixture, other]),
            ('plugins:\n  fixture-plugin: "1.0.0"\n', [other]),
        ):
            with self.subTest(plugins=plugins):
                manifest.write_text(base + plugins, encoding="utf-8")
                self.assertEqual(self.errors(), errors)

    def test_rejects_workspace_manifest_that_omits_a_current_plugin(self) -> None:
        skill = self.create_package("wk-spec") / "v0.1.0"
        self.write_bundle_manifest()
        self.create_plugin(skill, namespace="workspace", version="0.3.0")
        self.write_marketplaces()
        self.assertEqual(self.errors(), [
            "skills/workspace/manifest.yaml: missing plugin: fixture-plugin; the Workspace packager must list it",
        ])

    def test_rejects_workspace_plugin_toolkit_mismatch(self) -> None:
        skill = self.create_package("wk-spec") / "v0.1.0"
        manifest = self.write_bundle_manifest()
        original = manifest.read_text(encoding="utf-8")
        for version, errors in (
            ("0.2.0", ["skills/workspace/manifest.yaml: plugin fixture-plugin must match toolkit_version"]),
            ("0.3.0", []),
        ):
            with self.subTest(version=version):
                self.create_plugin(skill, namespace="workspace", version=version)
                self.write_marketplaces()
                manifest.write_text(original + f'plugins:\n  fixture-plugin: "{version}"\n', encoding="utf-8")
                self.assertEqual(self.errors(), errors)

    def test_accepts_plugin_only_namespace(self) -> None:
        version = self.root / "plugins/examples/fixture-plugin/v1.0.0"
        version.mkdir(parents=True)
        (version / "plugin.json").write_text('{"name":"fixture-plugin","version":"1.0.0"}', encoding="utf-8")
        (version / "README.md").write_text("Fixture plugin.\n", encoding="utf-8")
        (version.parent / "latest").symlink_to(version.name)
        self.write_marketplaces()
        self.assertEqual(self.errors(), [])

        manifest = self.root / "skills/examples/manifest.yaml"
        manifest.parent.mkdir()
        manifest.write_text(
            'schema_version: 2\nnamespace: examples\npackages: {}\nplugins:\n  fixture-plugin: "1.0.0"\n',
            encoding="utf-8",
        )
        self.assertEqual(self.errors(), [])

    def test_rejects_invalid_plugin_names(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        for invalid in ("Bad_Name", "a" * 65):
            for namespace, plugin_id, message in (
                (invalid, "fixture-plugin", "namespace must use kebab-case"),
                ("examples", invalid, "plugin directory must use kebab-case"),
            ):
                with self.subTest(namespace=namespace, plugin_id=plugin_id):
                    plugin = self.create_plugin(skill, namespace=namespace, plugin_id=plugin_id)
                    path = plugin.parent.parent if namespace == invalid else plugin.parent
                    self.assertIn(f"{path.relative_to(self.root)}: {message}", "\n".join(self.errors()))

    def test_rejects_invalid_plugin_layout(self) -> None:
        for relative, label in (
            ("plugins", ""),
            ("plugins/examples", "namespace "),
            ("plugins/examples/fixture-plugin", "plugin package "),
        ):
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            for entry_type in ("file", "symlink", "dangling symlink"):
                with self.subTest(path=relative, entry_type=entry_type):
                    if entry_type == "file":
                        path.touch()
                    else:
                        target = "skills" if entry_type == "symlink" else "missing"
                        path.symlink_to(self.root / target)
                    self.assertIn(f"{relative}: {label}must be a real directory", self.errors())
                    path.unlink()

        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        plugin = self.create_plugin(skill)
        package = plugin.parent
        for name, symlink, message in (
            ("default", True, "plugin package may contain only exact versions and latest"),
            ("payload.txt", False, "plugin package may contain only exact versions and latest"),
            ("v1.0", False, "plugin package may contain only exact versions and latest"),
            ("v2.0.0", True, "exact version must be a real directory"),
            ("v3.0.0", False, "exact version must be a real directory"),
        ):
            with self.subTest(entry=name):
                entry = package / name
                if symlink:
                    entry.symlink_to(plugin.name)
                elif name == "v1.0":
                    entry.mkdir()
                else:
                    entry.touch()
                self.assertIn(f"{entry.relative_to(self.root)}: {message}", self.errors())
                if name == "v1.0":
                    entry.rmdir()
                else:
                    entry.unlink()
        shutil.rmtree(plugin)
        self.assertIn("must contain at least one exact version directory", "\n".join(self.errors()))

    def test_rejects_invalid_plugin_latest(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        older = self.create_plugin(skill)
        newer = self.create_plugin(skill, version="10.0.0")
        latest = older.parent / "latest"
        latest.unlink()
        indirect = older.parent / "v3.0.0"
        indirect.symlink_to(newer.name)
        for target, message in (
            (None, "required alias must be a symlink"),
            ("directory", "required alias must be a symlink"),
            ("v4.0.0", "alias target must be a real exact version directory"),
            (str(newer), "alias must target one contained exact version directory"),
            ("../fixture-plugin/v10.0.0", "alias must target one contained exact version directory"),
            (indirect.name, "alias target must be a real exact version directory"),
            (older.name, "must target the highest published semantic version"),
        ):
            with self.subTest(target=target):
                if target == "directory":
                    latest.mkdir()
                elif target is not None:
                    latest.symlink_to(target)
                self.assertIn(f"{latest.relative_to(self.root)}: {message}", self.errors())
                if target == "directory":
                    latest.rmdir()
                else:
                    latest.unlink(missing_ok=True)
        indirect.unlink()
        latest.symlink_to(newer.name)
        self.write_marketplaces()
        self.assertEqual(self.errors(), [])
        (older / "plugin.json").write_text("{}", encoding="utf-8")
        self.assertIn(
            f"{(older / 'plugin.json').relative_to(self.root)}: manifest name must be fixture-plugin",
            self.errors(),
        )

    def test_rejects_invalid_plugin_manifests(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        plugin = self.create_plugin(skill)
        for relative in PLUGIN_MANIFEST_PATHS:
            manifest = plugin / relative
            valid = manifest.read_text(encoding="utf-8")
            for content, message in (
                (b"{", "invalid JSON manifest"),
                (b"\xff", "invalid JSON manifest"),
                (b"[]", "plugin manifest must be a JSON object"),
                (b'{"version":"1.0.0"}', "manifest name must be fixture-plugin"),
                (b'{"name":"elsewhere","version":"1.0.0"}', "manifest name must be fixture-plugin"),
                (b'{"name":"fixture-plugin"}', "manifest version must be 1.0.0"),
                (b'{"name":"fixture-plugin","version":"v1.0.0"}', "manifest version must be 1.0.0"),
                (
                    b'{"name":"fixture-plugin","version":"1.0.0","skills":"../bad","skills":"skills"}',
                    "invalid JSON manifest: duplicate JSON key 'skills'",
                ),
                (
                    b'{"name":"fixture-plugin","version":"1.0.0","description":NaN}',
                    "invalid JSON manifest: invalid JSON constant NaN",
                ),
            ):
                with self.subTest(manifest=relative, content=content):
                    manifest.write_bytes(content)
                    self.assertIn(f"{manifest.relative_to(self.root)}: {message}", "\n".join(self.errors()))
            manifest.write_text(valid, encoding="utf-8")
        (plugin / "plugin.json").unlink()
        self.assertIn("plugin.json: required plugin file must be a real file", "\n".join(self.errors()))

    def test_rejects_plugin_payload_symlinks(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        plugin = self.create_plugin(skill)
        for relative, target, entry_type in (
            ("linked-file", "README.md", "files"),
            ("linked-dir", "skills", "directories"),
            ("skills/runner/escape", "../../../outside", "files"),
            ("skills/runner/linked-dir", str(skill), "directories"),
        ):
            with self.subTest(path=relative):
                link = plugin / relative
                link.symlink_to(target)
                self.assertIn(
                    f"{link.relative_to(self.root)}: payload {entry_type} must not be symlinks",
                    self.errors(),
                )
                link.unlink()
        fifo = plugin / "pipe"
        os.mkfifo(fifo)
        self.assertIn(f"{fifo.relative_to(self.root)}: unsupported payload entry type", self.errors())

    def test_rejects_plugin_resource_limits(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        for limit, unit in ((MAX_PACKAGE_FILES, "files"), (MAX_PACKAGE_BYTES, "bytes")):
            with self.subTest(unit=unit):
                plugin = self.create_plugin(skill, plugin_id=f"too-many-{unit}")
                if unit == "files":
                    agents = plugin / "agents"
                    agents.mkdir()
                    for index in range(limit):
                        (agents / f"agent-{index}.yaml").touch()
                else:
                    with (plugin / "LICENSE").open("wb") as stream:
                        stream.truncate(limit + 1)
                (plugin / "plugin.json").write_text("{", encoding="utf-8")
                self.write_marketplaces()
                self.assertEqual(self.errors(), [
                    f"{plugin.relative_to(self.root)}: package payload exceeds {limit} {unit}",
                ])
                shutil.rmtree(plugin.parent)

    def test_rejects_plugin_manifest_keys(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        manifest = self.create_plugin(skill) / ".claude-plugin" / "plugin.json"
        valid = json.loads(manifest.read_text(encoding="utf-8"))
        for key in (
            "hooks", "mcpServers", "lspServers", "commands", "apps", "settings",
            "excludeTools", "contextFileName", "unknown",
        ):
            with self.subTest(key=key):
                manifest.write_text(json.dumps({**valid, key: {}}), encoding="utf-8")
                self.assertIn(f"plugin manifest key {key!r} is not allowed", "\n".join(self.errors()))

    def test_rejects_plugin_manifest_paths(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        manifest = self.create_plugin(skill) / "plugin.json"
        valid = json.loads(manifest.read_text(encoding="utf-8"))
        for key in ("skills", "agents"):
            for value in (
                "a/../b", "/tmp/b", "https://example.org/b", "file:b", "a\\b",
                "a//b", "./b", "a/./b", "b/", "", None, 7, {}, ["allowed", "../b"],
            ):
                with self.subTest(key=key, value=value):
                    manifest.write_text(json.dumps({**valid, key: value}), encoding="utf-8")
                    self.assertIn(f"manifest {key} path must be relative and normalized", "\n".join(self.errors()))

    def test_rejects_plugin_content(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        plugin = self.create_plugin(skill)
        for relative, message in (
            ("commands/", "directory is not allowed"),
            ("hooks/", "directory is not allowed"),
            ("bin/", "directory is not allowed"),
            ("unknown/", "directory is not allowed"),
            ("settings.json", "file is not allowed"),
            ("mcp.json", "file is not allowed"),
            (".mcp.json", "file is not allowed"),
            (".app.json", "file is not allowed"),
            ("unknown.txt", "file is not allowed"),
            (".claude-plugin/other.json", "entry is not allowed in vendor manifest directory"),
            (".codex-plugin/empty/", "entry is not allowed in vendor manifest directory"),
            ("skills/loose.md", "embedded skill must be a directory"),
        ):
            with self.subTest(path=relative):
                path = plugin / relative
                if relative.endswith("/"):
                    path.mkdir()
                else:
                    path.touch()
                self.assertIn(f"{path.relative_to(self.root)}: {message}", "\n".join(self.errors()))
                if path.is_dir():
                    path.rmdir()
                else:
                    path.unlink()

    def test_rejects_invalid_plugin_agents(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        agents = self.create_plugin(skill) / "agents"
        agents.mkdir()
        for name, content, message in (
            ("bad.json", b"{}", "agent definition must be a Markdown or YAML file"),
            ("bad.md", b"# No frontmatter", "must start with YAML frontmatter"),
            ("bad.yaml", b"name: [", "invalid YAML"),
            ("bad.yaml", b"[]", "must be a mapping"),
            ("bad.yaml", b"\xff", "can't decode byte"),
            ("bad.yml", b"name: one\nname: two\n", "duplicate YAML key: name"),
            ("bad.md", b"---\nhooks: []\n---\n", "agent definition key 'hooks' is not allowed"),
            ("bad.yaml", b"mcpServers: {}\n", "agent definition key 'mcpServers' is not allowed"),
            ("bad.yml", b"permissionMode: default\n", "agent definition key 'permissionMode' is not allowed"),
            ("bad.yml", b"unknown: true\n", "agent definition key 'unknown' is not allowed"),
        ):
            with self.subTest(name=name, content=content):
                path = agents / name
                path.write_bytes(content)
                self.assertIn(message, "\n".join(self.errors()))
                path.unlink()

    def test_rejects_plugin_executables(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        plugin = self.create_plugin(skill)
        agent = plugin / "agents" / "helper.yaml"
        agent.parent.mkdir()
        agent.write_text("name: helper\n", encoding="utf-8")
        for path, mode in ((plugin / "plugin.json", 0o744), (plugin / "README.md", 0o654), (agent, 0o645)):
            with self.subTest(path=path, mode=mode):
                path.chmod(mode)
                self.assertIn(
                    f"{path.relative_to(self.root)}: executable files are only allowed inside embedded skills",
                    self.errors(),
                )
                path.chmod(0o644)

    def test_accepts_embedded_skill_versions(self) -> None:
        workspace = self.create_package("wk-spec")
        self.write_manifest()
        legacy = self.create_generic_package("examples", "runner")
        shutil.copytree(legacy / "v1.0.0", legacy / "v2.0.0")
        for path in (legacy / "v2.0.0" / "SKILL.md", legacy / "SKILL.md"):
            path.write_text(path.read_text(encoding="utf-8").replace("1.0.0", "2.0.0"), encoding="utf-8")
        (legacy / "latest").unlink()
        (legacy / "latest").symlink_to("v2.0.0")
        plugin = self.create_plugin(workspace / "v0.1.0", namespace="workspace", version="0.3.0")
        with (self.root / "skills/workspace/manifest.yaml").open("a", encoding="utf-8") as manifest:
            manifest.write('plugins:\n  fixture-plugin: "0.3.0"\n')
        shutil.copytree(legacy / "v1.0.0", plugin / "skills" / "runner")
        (plugin / "README.md").write_text(
            "Includes examples/runner@1.0.0 and workspace/wk-spec@0.1.0.\n",
            encoding="utf-8",
        )
        self.write_marketplaces()
        self.assertEqual(self.errors(), [])

    def test_rejects_invalid_embedded_skill_reference(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        embedded = self.create_plugin(skill) / "skills" / "runner" / "SKILL.md"
        embedded.unlink()
        self.assertIn("skills/runner/SKILL.md: cannot read", "\n".join(self.errors()))
        for field, message in (
            ("metadata: invalid", "metadata must be a mapping"),
            ("metadata:\n  skm-version: [1, 0, 0]", "metadata skm-version must be a string"),
            ("", "embedded skill must declare an exact semantic version"),
            ("version: latest", "embedded skill must declare an exact semantic version"),
            ("version: 9.0.0", "embedded skill release is not published: examples/runner@9.0.0"),
        ):
            with self.subTest(field=field):
                embedded.write_text(f"---\nname: runner\n{field}\n---\n", encoding="utf-8")
                self.assertIn(message, "\n".join(self.errors()))

    def test_rejects_embedded_skill_drift(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        (skill / "reference.txt").write_text("Fixture reference\n", encoding="utf-8")
        shutil.copy2(skill / "reference.txt", skill.parent)
        for change in ("bytes", "added file", "removed file", "executable bit", "permission bit"):
            with self.subTest(change=change):
                plugin = self.create_plugin(skill)
                embedded = plugin / "skills" / "runner"
                reference = embedded / "reference.txt"
                if change == "bytes":
                    reference.write_text("Changed reference\n", encoding="utf-8")
                elif change == "added file":
                    (embedded / "extra.txt").touch()
                elif change == "removed file":
                    reference.unlink()
                elif change == "executable bit":
                    reference.chmod(0o744)
                else:
                    reference.chmod(0o600)
                self.assertIn("embedded skill must exactly match examples/runner@1.0.0", "\n".join(self.errors()))
                shutil.rmtree(plugin)

    def test_rejects_plugin_readme_mismatch(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        readme = self.create_plugin(skill) / "README.md"
        readme.unlink()
        self.assertIn("README.md: required plugin file must be a real file", "\n".join(self.errors()))
        coordinate = "examples/runner@1.0.0"
        for content, message in (
            ("", f"missing embedded skill coordinate {coordinate}"),
            ("other/examples/runner@1.0.0", f"missing embedded skill coordinate {coordinate}"),
            ("examples/runner@1.0.0.1", f"missing embedded skill coordinate {coordinate}"),
            (f"{coordinate} examples/extra@1.0.0", "extra embedded skill coordinate examples/extra@1.0.0"),
            ("other/runner@1.0.0", "embedded skill release is not published: other/runner@1.0.0"),
            ("examples/wrong@1.0.0", "extra embedded skill coordinate examples/wrong@1.0.0"),
            ("examples/runner@2.0.0", "extra embedded skill coordinate examples/runner@2.0.0"),
            (f"{coordinate}\n`{coordinate}`", f"duplicate embedded skill coordinate {coordinate}"),
        ):
            with self.subTest(content=content):
                readme.write_text(content, encoding="utf-8")
                self.assertIn(message, "\n".join(self.errors()))

    def attached_bundle(self):
        skill = self.create_generic_package("examples", "runner")
        plugin = self.create_plugin(skill / "v1.0.0")
        self.write_marketplaces()
        path = skill.parent / "manifest.yaml"
        manifest = {
            "schema_version": 2, "namespace": "examples",
            "packages": {"runner": "1.0.0"},
            "plugins": {"fixture-plugin": "1.0.0"},
            "bundles": {"tools": {"packages": ["runner"]}},
            "bundle_versions": {"tools": {"1.0.0": {"runner": "1.0.0"}}},
            "bundle_plugins": {"tools": {"1.0.0": {"id": "fixture-plugin"}}},
        }
        path.write_text(yaml.safe_dump(manifest))
        self.assertEqual(self.errors(), [])
        return path, manifest, plugin

    def test_numeric_history_and_projection(self):
        path, manifest, _ = self.attached_bundle()
        del manifest["bundle_plugins"]
        members = {"runner": "1.0.0"}
        for history in (
            {}, {"other": {"1.0.0": members}}, {"tools": {}}, {"tools": {"1.0.0": {}}},
            {"tools": {"v1.0.0": members}}, {"tools": {"1.0.0-alpha": members}},
            {"tools": {"1.0.0": {"runner": "1.0.0+build"}}},
            {"tools": {"1.0.0": {"runner": "1.0.1"}}},
            {"tools": {"18446744073709551616.0.0": members}},
        ):
            with self.subTest(history=history):
                manifest["bundle_versions"] = history
                path.write_text(yaml.safe_dump(manifest))
                self.assertTrue(self.errors())
        self.create_generic_package("examples", "extra")
        manifest["packages"]["extra"] = "1.0.0"
        releases = {"1.9.0": {"extra": "1.0.0"}, "1.10.0": members}
        manifest["bundle_versions"] = {"tools": releases}
        path.write_text(yaml.safe_dump(manifest))
        self.assertEqual(self.errors(), [])
        releases["1.11.0"] = {"extra": "1.0.0"}
        path.write_text(yaml.safe_dump(manifest))
        self.assertIn("must match current", str(self.errors()))

    def test_attachment_contract(self):
        path, manifest, plugin = self.attached_bundle()
        for attachment in (
            {}, {"id": "missing"}, {"id": "fixture-plugin", "version": "1.0.0"},
            {"id": "fixture-plugin", "enhancements": []},
            {"id": "fixture-plugin", "enhancements": ["agents"]},
            {"id": "fixture-plugin", "enhancements": ["hooks"]},
        ):
            with self.subTest(attachment=attachment):
                manifest["bundle_plugins"]["tools"]["1.0.0"] = attachment
                path.write_text(yaml.safe_dump(manifest))
                self.assertTrue(self.errors())
        manifest["bundle_plugins"]["tools"] = {"2.0.0": {"id": "fixture-plugin"}}
        path.write_text(yaml.safe_dump(manifest))
        self.assertIn("matching bundle_versions", str(self.errors()))
        del manifest["bundle_versions"]
        path.write_text(yaml.safe_dump(manifest))
        self.assertIn("bundle_versions", str(self.errors()))

    def test_profile_projection_and_overlay_policy(self):
        path, manifest, plugin = self.attached_bundle()
        overlay = plugin / "com.github.copilot"
        profiles = overlay / "agents"
        profiles.mkdir(parents=True)
        helper = profiles / "helper.md"
        content = "---\nname: helper\n---\nHelp.\n"
        helper.write_text(content)
        self.assertIn("enhancements must match", str(self.errors()))
        manifest["bundle_plugins"]["tools"]["1.0.0"]["enhancements"] = ["agents"]
        path.write_text(yaml.safe_dump(manifest))
        self.assertEqual(self.errors(), [])
        for relative in ("agents/bad.yml", "agents/nested/bad.md", "hooks.json"):
            bad = overlay / relative
            bad.parent.mkdir(exist_ok=True)
            bad.write_text(content)
            self.assertTrue(self.errors())
            bad.unlink()
            if bad.parent.name == "nested":
                bad.parent.rmdir()
        helper.chmod(0o755)
        self.assertIn("executable", str(self.errors()))
        helper.chmod(0o644)
        helper.write_text(content.replace("name:", "hooks:"))
        self.assertIn("not allowed", str(self.errors()))
        helper.write_text(content)
        profiles.rename(plugin / "agents")
        self.assertEqual(self.errors(), [])

    def test_manifest_paths_and_schema_stay_strict(self):
        _, _, plugin = self.attached_bundle()
        for filename, key, value in (
            ("plugin.json", "$schema", "schema.json"),
            (".codex-plugin/plugin.json", "skills", "./skills/"),
            ("plugin.json", "skills", "README.md"),
            ("plugin.json", "agents", "agents/missing.md"),
        ):
            path = plugin / filename
            original = path.read_text()
            path.write_text(json.dumps({**json.loads(original), key: value}))
            self.assertTrue(self.errors())
            path.write_text(original)

    def test_attached_member_set(self):
        path, manifest, plugin = self.attached_bundle()
        self.create_generic_package("examples", "extra")
        manifest["packages"]["extra"] = "1.0.0"
        manifest["bundles"]["tools"]["packages"].insert(0, "extra")
        manifest["bundle_versions"]["tools"]["1.0.0"]["extra"] = "1.0.0"
        path.write_text(yaml.safe_dump(manifest))
        self.assertIn("embed exactly", str(self.errors()))
        shutil.copytree(path.parent / "extra/v1.0.0", plugin / "skills/extra")
        (plugin / "README.md").write_text("examples/extra@1.0.0 examples/runner@1.0.0")
        self.assertEqual(self.errors(), [])
        manifest["bundles"]["tools"]["packages"].remove("runner")
        del manifest["bundle_versions"]["tools"]["1.0.0"]["runner"]
        path.write_text(yaml.safe_dump(manifest))
        self.assertIn("embed exactly", str(self.errors()))

    def test_history_cannot_be_removed_changed_or_backfilled(self):
        path, manifest, _ = self.attached_bundle()
        self.commit_baseline()
        for key in ("bundle_versions", "bundle_plugins"):
            for replacement in ({}, {"tools": {"1.0.0": {"id": "changed"}}}):
                path.write_text(yaml.safe_dump({**manifest, key: replacement}))
                self.assertIn(f"published {key} entry", str(self.errors("HEAD")))
        path.unlink()
        self.assertIn("published bundle_versions", str(self.errors("HEAD")))
        releases = manifest["bundle_versions"]["tools"]
        releases["0.9.0"] = {"runner": "1.0.0"}
        path.write_text(yaml.safe_dump(manifest))
        self.assertIn("requires a new release", str(self.errors("HEAD")))
        releases["1.1.0"] = releases.pop("0.9.0")
        path.write_text(yaml.safe_dump(manifest))
        self.assertEqual(self.errors("HEAD"), [])

    def test_no_late_attachment(self):
        path, manifest, _ = self.attached_bundle()
        path.write_text(yaml.safe_dump({k: v for k, v in manifest.items() if k != "bundle_plugins"}))
        self.commit_baseline()
        path.write_text(yaml.safe_dump(manifest))
        self.assertIn("requires a new release", str(self.errors("HEAD")))

    def test_cannot_invent_withdrawn_attachment(self):
        path, manifest, _ = self.attached_bundle()
        path.unlink()
        self.commit_baseline()
        self.write_withdrawal("plugin:examples/retired@1.0.0")
        manifest["bundle_plugins"]["tools"]["1.0.0"] = {"id": "retired"}
        path.write_text(yaml.safe_dump(manifest))
        self.assertIn("already withdrawn plugin", str(self.errors("HEAD")))

    def test_withdrawn_history_survives_member_replacement(self):
        path, manifest, plugin = self.attached_bundle()
        self.commit_baseline()
        shutil.rmtree(plugin.parent)
        self.write_marketplaces()
        del manifest["plugins"]
        path.write_text(yaml.safe_dump(manifest))
        self.write_withdrawal("plugin:examples/fixture-plugin@1.0.0")
        self.assertEqual(self.errors("HEAD"), [])
        self.supersede_generic_package(path.parent / "runner", "1.0.0", "1.1.0")
        self.write_withdrawal("plugin:examples/fixture-plugin@1.0.0", "examples/runner@1.0.0")
        manifest["packages"]["runner"] = "1.1.0"
        path.write_text(yaml.safe_dump(manifest))
        self.assertIn("withdrawn current member", str(self.errors("HEAD")))
        manifest["bundle_versions"]["tools"]["1.1.0"] = {"runner": "1.1.0"}
        path.write_text(yaml.safe_dump(manifest))
        self.assertEqual(self.errors("HEAD"), [])

    def test_workspace_link_only_and_withdrawn_latest(self):
        skill = self.create_package("wk-spec") / "v0.1.0"
        path = self.write_bundle_manifest()
        manifest = yaml.safe_load(path.read_text())
        name = "all-workspace-skills"
        self.create_plugin(skill, namespace="workspace", version="0.2.0")
        self.write_marketplaces()
        manifest["plugins"] = {"fixture-plugin": "0.2.0"}
        manifest["bundle_versions"] = {name: {v: {"wk-spec": "0.1.0"} for v in ("0.2.0", "0.3.0")}}
        manifest["bundle_plugins"] = {name: {"0.2.0": {"id": "fixture-plugin"}}}
        path.write_text(yaml.safe_dump(manifest))
        self.assertEqual(self.errors(), [])
        newest = self.create_plugin(skill, namespace="workspace", version="0.3.0")
        manifest["plugins"]["fixture-plugin"] = "0.3.0"
        manifest["bundle_plugins"][name]["0.3.0"] = {"id": "fixture-plugin"}
        path.write_text(yaml.safe_dump(manifest))
        self.write_marketplaces()
        self.assertEqual(self.errors(), [])
        self.commit_baseline()
        shutil.rmtree(newest)
        (newest.parent / "latest").unlink()
        (newest.parent / "latest").symlink_to("v0.2.0")
        self.write_marketplaces()
        self.write_withdrawal("plugin:workspace/fixture-plugin@0.3.0")
        manifest["plugins"]["fixture-plugin"] = "0.2.0"
        path.write_text(yaml.safe_dump(manifest))
        self.assertEqual(self.errors("HEAD"), [])

    def commit_baseline(self) -> None:
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Registry Test",
                "-c",
                "user.email=registry@example.invalid",
                "commit",
                "-qm",
                "baseline",
            ],
            cwd=self.root,
            check=True,
        )

    def supersede_generic_package(self, package: Path, old: str, new: str) -> None:
        """Publish `new`, retire `old`, and point the package at the replacement."""
        content = (package / f"v{old}" / "SKILL.md").read_text(encoding="utf-8")
        content = content.replace(f'version: "{old}"', f'version: "{new}"')
        (package / f"v{new}").mkdir()
        (package / f"v{new}" / "SKILL.md").write_text(content, encoding="utf-8")
        (package / "SKILL.md").write_text(content, encoding="utf-8")
        shutil.rmtree(package / f"v{old}")
        for alias in ("latest", "default"):
            (package / alias).unlink()
            (package / alias).symlink_to(f"v{new}")

    def write_withdrawal(self, *coordinates: str, **overrides: object) -> None:
        entries = [
            {
                "coordinate": coordinate,
                "withdrawn": "2026-09-19",
                "reason": "Disclosed private infrastructure.",
                **overrides,
            }
            for coordinate in coordinates
        ]
        (self.root / "WITHDRAWN.yaml").write_text(
            yaml.safe_dump({"schema_version": 1, "withdrawn": entries}, sort_keys=False),
            encoding="utf-8",
        )

    def test_rejects_mutation_of_published_exact_version(self) -> None:
        package = self.create_package("wk-spec")
        self.write_manifest()
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Registry Test",
                "-c",
                "user.email=registry@example.invalid",
                "commit",
                "-qm",
                "baseline",
            ],
            cwd=self.root,
            check=True,
        )
        version_skill = package / "v0.1.0" / "SKILL.md"
        version_skill.write_text(
            version_skill.read_text(encoding="utf-8") + "\nMutation.\n",
            encoding="utf-8",
        )
        self.assertTrue(any("published exact versions are immutable" in item for item in self.errors("HEAD")))

    def test_accepts_declared_withdrawal_of_published_exact_version(self) -> None:
        package = self.create_generic_package("system", "host-tools")
        self.commit_baseline()
        self.supersede_generic_package(package, "1.0.0", "1.1.0")
        self.write_withdrawal("system/host-tools@1.0.0")
        self.assertEqual(self.errors("HEAD"), [])

    def test_rejects_undeclared_withdrawal_of_published_exact_version(self) -> None:
        package = self.create_generic_package("system", "host-tools")
        self.commit_baseline()
        self.supersede_generic_package(package, "1.0.0", "1.1.0")
        self.assertTrue(
            any("published exact versions are immutable" in item for item in self.errors("HEAD"))
        )

    def test_accepts_withdrawal_after_it_has_left_the_base_ref(self) -> None:
        """The steady state: the withdrawal stays in the ledger once merged."""
        package = self.create_generic_package("system", "host-tools")
        self.supersede_generic_package(package, "1.0.0", "1.1.0")
        self.write_withdrawal("system/host-tools@1.0.0")
        self.commit_baseline()
        self.assertEqual(self.errors("HEAD"), [])

    def test_rejects_removal_of_published_withdrawal(self) -> None:
        self.create_generic_package("system", "host-tools", "1.1.0")
        skill, plugin = "system/host-tools@1.0.0", "plugin:system/host-plugin@1.0.0"
        self.write_withdrawal(skill, plugin)
        self.commit_baseline()
        self.assertEqual(self.errors("HEAD"), [])
        for removed, kept in ((skill, plugin), (plugin, skill)):
            with self.subTest(removed=removed):
                self.write_withdrawal(kept)
                self.assertEqual(self.errors("HEAD"), [
                    f"WITHDRAWN.yaml: withdrawals are permanent relative to HEAD; missing: {removed}",
                ])
        (self.root / "WITHDRAWN.yaml").unlink()
        self.assertEqual(self.errors("HEAD"), [
            f"WITHDRAWN.yaml: withdrawals are permanent relative to HEAD; missing: {plugin}, {skill}",
        ])

    def test_accepts_new_withdrawal_next_to_published_ones(self) -> None:
        package = self.create_generic_package("system", "host-tools", "1.1.0")
        self.write_withdrawal("system/host-tools@1.0.0")
        self.commit_baseline()
        self.supersede_generic_package(package, "1.1.0", "1.2.0")
        self.write_withdrawal("system/host-tools@1.1.0", "system/host-tools@1.0.0")
        self.assertEqual(self.errors("HEAD"), [])

    def test_reports_unreadable_base_withdrawal_ledger(self) -> None:
        self.create_generic_package("system", "host-tools")
        ledger = self.root / "WITHDRAWN.yaml"
        for index, content in enumerate((
            b"withdrawn: [", b"\xff", b"- entry\n", b"withdrawn: none\n",
            b"withdrawn: [entry]\n", b"withdrawn: [{coordinate: 1}]\n",
        )):
            with self.subTest(content=content):
                ledger.write_bytes(content)
                if index == 0:
                    self.commit_baseline()
                else:
                    subprocess.run(["git", "add", "."], cwd=self.root, check=True)
                    subprocess.run(
                        ["git", "-c", "user.name=Registry Test", "-c", "user.email=registry@example.invalid",
                         "commit", "-qm", "ledger"], cwd=self.root, check=True,
                    )
                ledger.unlink()
                errors = self.errors("HEAD")
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("WITHDRAWN.yaml: cannot read withdrawal ledger at HEAD: ", errors[0])

    def test_rejects_withdrawal_of_release_still_published(self) -> None:
        self.create_generic_package("system", "host-tools")
        self.commit_baseline()
        self.write_withdrawal("system/host-tools@1.0.0")
        self.assertTrue(
            any("must be removed from the tree" in item for item in self.errors("HEAD"))
        )

    def test_rejects_withdrawal_without_a_reason(self) -> None:
        package = self.create_generic_package("system", "host-tools")
        self.commit_baseline()
        self.supersede_generic_package(package, "1.0.0", "1.1.0")
        self.write_withdrawal("system/host-tools@1.0.0", reason="  ")
        self.assertTrue(any("non-empty reason" in item for item in self.errors("HEAD")))

    def test_rejects_mutation_of_published_plugin_version(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        plugin = self.create_plugin(skill)
        self.write_marketplaces()
        self.commit_baseline()
        with (plugin / "README.md").open("a", encoding="utf-8") as readme:
            readme.write("\nAdditional documentation.\n")
        self.assertEqual(self.errors("HEAD"), [
            "registry: published exact versions are immutable relative to HEAD; "
            "changed entries: plugins/examples/fixture-plugin/v1.0.0/README.md",
        ])

    def test_requires_plugin_withdrawal_to_remove_published_version(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        plugin = self.create_plugin(skill)
        self.write_marketplaces()
        self.commit_baseline()
        shutil.rmtree(plugin.parent)
        self.write_marketplaces()
        expected = (
            "published exact versions are immutable relative to HEAD; "
            "changed entries: plugins/examples/fixture-plugin/v1.0.0/"
        )
        self.assertIn(expected, "\n".join(self.errors("HEAD")))
        self.write_withdrawal("examples/fixture-plugin@1.0.0")
        self.assertIn(expected, "\n".join(self.errors("HEAD")))
        self.write_withdrawal("plugin:examples/fixture-plugin@1.0.0")
        self.assertEqual(self.errors("HEAD"), [])

    def test_rejects_withdrawal_of_plugin_version_still_published(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        self.create_plugin(skill)
        self.write_marketplaces()
        self.commit_baseline()
        self.write_withdrawal("plugin:examples/fixture-plugin@1.0.0")
        self.assertIn(
            "plugins/examples/fixture-plugin/v1.0.0: withdrawn release "
            "plugin:examples/fixture-plugin@1.0.0 must be removed from the tree",
            self.errors("HEAD"),
        )

    def test_rejects_malformed_plugin_withdrawal_coordinates(self) -> None:
        coordinates = (
            "plugin:../fixture-plugin@1.0.0",
            "plugin:examples/fixture-plugin@latest",
            "plugin:plugin:examples/fixture-plugin@1.0.0",
        )
        self.write_withdrawal(*coordinates)
        self.assertCountEqual(self.errors(), [
            f"WITHDRAWN.yaml: invalid withdrawn coordinate {coordinate!r}"
            for coordinate in coordinates
        ])

    def test_requires_withdrawal_of_plugin_embedding_withdrawn_skill(self) -> None:
        skill = self.create_generic_package("examples", "runner")
        plugin = self.create_plugin(skill / "v1.0.0")
        other_skill = self.create_generic_package("examples", "other-runner")
        self.create_plugin(other_skill / "v1.0.0", version="1.1.0")
        self.write_marketplaces()
        self.commit_baseline()
        self.supersede_generic_package(skill, "1.0.0", "1.1.0")
        self.write_withdrawal("examples/runner@1.0.0")
        self.assertEqual(self.errors("HEAD"), [
            "plugins/examples/fixture-plugin/v1.0.0/skills/runner: "
            "plugin embeds withdrawn skill examples/runner@1.0.0",
        ])
        shutil.rmtree(plugin)
        self.write_withdrawal("examples/runner@1.0.0", "plugin:examples/fixture-plugin@1.0.0")
        self.write_marketplaces()
        self.assertEqual(self.errors("HEAD"), [])

    def test_limits_new_versions_per_plugin_relative_to_base(self) -> None:
        skill = self.create_generic_package("examples", "runner") / "v1.0.0"
        self.create_plugin(skill)
        self.write_marketplaces()
        self.commit_baseline()
        self.create_plugin(skill, version="1.1.0")
        self.create_plugin(skill, plugin_id="new-plugin")
        self.write_marketplaces()
        self.assertEqual(self.errors("HEAD"), [])
        self.create_plugin(skill, version="1.2.0")
        self.create_plugin(skill, plugin_id="new-plugin", version="1.1.0")
        self.write_marketplaces()
        self.assertEqual(self.errors("HEAD"), [
            "plugins/examples/fixture-plugin: at most one new exact version is allowed relative to HEAD; "
            "added: v1.1.0, v1.2.0",
            "plugins/examples/new-plugin: at most one new exact version is allowed relative to HEAD; "
            "added: v1.0.0, v1.1.0",
        ])
        self.assertEqual(self.errors(), [])


if __name__ == "__main__":
    unittest.main()
