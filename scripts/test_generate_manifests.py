#!/usr/bin/env python3
"""Tests for the namespace manifest generator."""

from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

import generate_manifests  # noqa: E402
from validate_registry import RegistryValidator  # noqa: E402


class GenerateManifestsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "skills").mkdir()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def package(self, namespace: str, skill_id: str, version: str = "1.0.0") -> None:
        content = (
            f"---\nname: {skill_id}\n"
            f"description: Exercise the {skill_id} fixture.\n"
            f'metadata:\n  skm-version: "{version}"\n---\n\n# {skill_id}\n'
        )
        package = self.root / "skills" / namespace / skill_id
        (package / f"v{version}").mkdir(parents=True)
        (package / f"v{version}" / "SKILL.md").write_text(content, encoding="utf-8")
        (package / "SKILL.md").write_text(content, encoding="utf-8")
        (package / "latest").symlink_to(f"v{version}")
        (package / "default").symlink_to(f"v{version}")

    def manifest(self, namespace: str) -> Path:
        return self.root / "skills" / namespace / "manifest.yaml"

    def plugin(self, namespace: str, plugin_id: str, version: str = "1.0.0") -> Path:
        package = self.root / "plugins" / namespace / plugin_id
        (package / f"v{version}").mkdir(parents=True)
        latest = package / "latest"
        latest.unlink(missing_ok=True)
        latest.symlink_to(f"v{version}")
        return package

    def run_generator(self, *args: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = generate_manifests.main(["--root", str(self.root), *args])
        return code, out.getvalue() + err.getvalue()

    def test_preserves_authored_history_and_rejects_duplicate_keys(self) -> None:
        self.package("tools", "alpha")
        path = self.manifest("tools")
        history = {
            "bundle_versions": {"pair": {"1.0.0": {"alpha": "1.0.0"}}},
            "bundle_plugins": {"pair": {"1.0.0": {"id": "tools", "enhancements": ["agents"]}}},
        }
        original = "bundles: {pair: {packages: [alpha]}}\n" + yaml.safe_dump(history)
        path.write_text(original)
        self.assertEqual(self.run_generator()[0], 0)
        generated = yaml.safe_load(path.read_text())
        for key in history:
            self.assertEqual(generated[key], history[key])
        self.assertEqual(self.run_generator("--check")[0], 0)
        duplicate = original + "      alpha: 1.0.0\n"
        path.write_text(duplicate)
        code, message = self.run_generator()
        self.assertNotEqual(code, 0)
        self.assertIn("duplicate YAML key", message)
        self.assertEqual(path.read_text(), duplicate)

    def test_fills_packages_from_latest_aliases(self) -> None:
        self.package("tools", "beta", "0.2.0")
        self.package("tools", "alpha", "1.3.0")
        self.manifest("tools").write_text(
            "bundles:\n  pair:\n    packages: [beta, alpha]\n", encoding="utf-8"
        )
        code, _ = self.run_generator()
        self.assertEqual(code, 0)
        text = self.manifest("tools").read_text(encoding="utf-8")
        self.assertIn('packages:\n  alpha: "1.3.0"\n  beta: "0.2.0"\n', text)
        self.assertIn("      - alpha\n      - beta\n", text)

    def test_generated_manifest_passes_the_validator(self) -> None:
        self.package("tools", "alpha")
        self.package("tools", "beta")
        self.manifest("tools").write_text(
            "bundles:\n  pair:\n    packages: [alpha, beta]\n", encoding="utf-8"
        )
        self.run_generator()
        errors = RegistryValidator(self.root).validate()
        self.assertEqual(errors, [])

    def test_is_idempotent_and_check_reports_stale_files(self) -> None:
        self.package("tools", "alpha")
        self.manifest("tools").write_text("bundles:\n  one:\n    packages: [alpha]\n", encoding="utf-8")
        code, output = self.run_generator("--check")
        self.assertEqual(code, 1)
        self.assertIn("stale: skills/tools/manifest.yaml", output)
        self.run_generator()
        before = self.manifest("tools").read_text(encoding="utf-8")
        code, _ = self.run_generator("--check")
        self.assertEqual(code, 0)
        self.run_generator()
        self.assertEqual(self.manifest("tools").read_text(encoding="utf-8"), before)

    def test_updates_the_inventory_after_a_new_release(self) -> None:
        self.package("tools", "alpha", "1.0.0")
        self.manifest("tools").write_text("bundles:\n  one:\n    packages: [alpha]\n", encoding="utf-8")
        self.run_generator()
        package = self.root / "skills" / "tools" / "alpha"
        (package / "v1.1.0").mkdir()
        (package / "v1.1.0" / "SKILL.md").write_text(
            (package / "v1.0.0" / "SKILL.md").read_text(encoding="utf-8").replace("1.0.0", "1.1.0"),
            encoding="utf-8",
        )
        (package / "latest").unlink()
        (package / "latest").symlink_to("v1.1.0")
        self.run_generator()
        self.assertIn('alpha: "1.1.0"', self.manifest("tools").read_text(encoding="utf-8"))

    def test_rejects_a_bundle_member_that_is_not_published(self) -> None:
        self.package("tools", "alpha")
        original = "bundles:\n  one:\n    packages: [alpha, ghost]\n"
        self.manifest("tools").write_text(original, encoding="utf-8")
        code, output = self.run_generator()
        self.assertEqual(code, 2)
        self.assertIn("not published: ghost", output)
        self.assertEqual(self.manifest("tools").read_text(encoding="utf-8"), original)

    def test_rejects_unknown_fields(self) -> None:
        self.package("tools", "alpha")
        self.manifest("tools").write_text("toolkit_version: '1.0.0'\n", encoding="utf-8")
        code, output = self.run_generator()
        self.assertEqual(code, 2)
        self.assertIn("unknown fields: toolkit_version", output)

    def test_leaves_workspace_and_namespaces_without_a_manifest_alone(self) -> None:
        self.package("workspace", "alpha")
        self.package("tools", "beta")
        self.plugin("workspace", "toolkit")
        original = "schema_version: 1\nnamespace: workspace\npackages:\n  alpha: 1.0.0\n"
        self.manifest("workspace").write_text(original, encoding="utf-8")
        code, _ = self.run_generator()
        self.assertEqual(code, 0)
        self.assertEqual(self.manifest("workspace").read_text(encoding="utf-8"), original)
        self.assertFalse(self.manifest("tools").exists())
        for path in generate_manifests.MARKETPLACE_PATHS:
            self.assertIn("./plugins/workspace/toolkit/v1.0.0", (self.root / path).read_text(encoding="utf-8"))

    def test_generates_marketplaces_for_all_namespaces(self) -> None:
        self.plugin("workspace", "toolkit", "2.0.0")
        self.plugin("tools", "zeta")
        self.plugin("tools", "alpha", "1.2.3-rc.1")

        self.assertEqual(self.run_generator()[0], 0)
        sources = [
            ("alpha", "./plugins/tools/alpha/v1.2.3-rc.1"),
            ("zeta", "./plugins/tools/zeta/v1.0.0"),
            ("toolkit", "./plugins/workspace/toolkit/v2.0.0"),
        ]
        claude_path = self.root / ".claude-plugin/marketplace.json"
        codex_path = self.root / ".agents/plugins/marketplace.json"
        self.assertEqual(set(self.root.rglob("*.json")), {claude_path, codex_path})
        claude = json.loads(claude_path.read_bytes())
        codex = json.loads(codex_path.read_bytes())
        self.assertEqual(claude["name"], codex["name"])
        self.assertTrue(claude["owner"]["name"])
        self.assertEqual(claude["plugins"], [{"name": name, "source": path} for name, path in sources])
        self.assertEqual(codex["plugins"], [
            {"name": name, "source": {"source": "local", "path": path}} for name, path in sources
        ])

    def test_rejects_a_plugin_id_shared_by_two_namespaces(self) -> None:
        self.package("tools", "beta")
        self.manifest("tools").touch()
        self.plugin("tools", "alpha")
        self.plugin("workspace", "alpha", "2.0.0")
        for args in ((), ("--check",)):
            with self.subTest(args=args):
                code, output = self.run_generator(*args)
                self.assertEqual(code, 2)
                self.assertIn("plugin:tools/alpha@1.0.0", output)
                self.assertIn("plugin:workspace/alpha@2.0.0", output)
        self.assertEqual(self.manifest("tools").read_text(encoding="utf-8"), "")
        for path in generate_manifests.MARKETPLACE_PATHS:
            self.assertFalse((self.root / path).exists())

    def test_marketplace_check_is_idempotent(self) -> None:
        self.plugin("tools", "alpha")
        code, output = self.run_generator("--check")
        self.assertEqual(code, 1)
        paths = generate_manifests.MARKETPLACE_PATHS
        for path in paths:
            self.assertIn(f"stale: {path}", output)
            self.assertFalse((self.root / path.parent).exists())

        self.assertEqual(self.run_generator()[0], 0)
        before = [(self.root / path).read_bytes() for path in paths]
        self.assertEqual(self.run_generator("--check")[0], 0)
        self.assertEqual(self.run_generator()[0], 0)
        self.assertEqual([(self.root / path).read_bytes() for path in paths], before)

        stale = self.root / paths[0]
        stale.write_bytes(before[0].replace(b"\n", b"\r\n"))
        code, output = self.run_generator("--check")
        self.assertEqual(code, 1)
        self.assertIn(f"stale: {paths[0]}", output)

    def test_marketplaces_fall_back_after_withdrawal(self) -> None:
        self.plugin("tools", "alpha")
        package = self.plugin("tools", "alpha", "1.1.0")
        self.assertEqual(self.run_generator()[0], 0)
        paths = [self.root / relative for relative in generate_manifests.MARKETPLACE_PATHS]
        for path in paths:
            self.assertIn(b"./plugins/tools/alpha/v1.1.0", path.read_bytes())

        (package / "v1.1.0").rmdir()
        (package / "latest").unlink()
        (package / "latest").symlink_to("v1.0.0")
        self.assertEqual(self.run_generator()[0], 0)
        for path in paths:
            self.assertIn(b"./plugins/tools/alpha/v1.0.0", path.read_bytes())
            self.assertNotIn(b"v1.1.0", path.read_bytes())

    def test_no_plugins_requires_no_marketplaces(self) -> None:
        self.assertEqual(self.run_generator()[0], 0)
        self.assertEqual(self.run_generator("--check")[0], 0)
        paths = generate_manifests.MARKETPLACE_PATHS
        for path in paths:
            self.assertFalse((self.root / path).exists())

        package = self.plugin("tools", "alpha")
        self.assertEqual(self.run_generator()[0], 0)
        shutil.rmtree(package)
        code, output = self.run_generator("--check")
        self.assertEqual(code, 1)
        for path in paths:
            self.assertIn(f"stale: {path}", output)
            self.assertTrue((self.root / path).is_file())
        self.assertEqual(self.run_generator()[0], 0)
        self.assertEqual(self.run_generator("--check")[0], 0)
        for path in paths:
            self.assertFalse((self.root / path).exists())

    def test_generates_plugins_map_for_plugin_only_namespace(self) -> None:
        self.plugin("tools", "zeta", "1.2.0")
        self.plugin("tools", "123")
        manifest = self.manifest("tools")
        manifest.parent.mkdir()
        manifest.touch()

        self.assertEqual(self.run_generator()[0], 0)
        self.assertIn('packages: {}\nplugins:\n  "123": "1.0.0"\n  "zeta": "1.2.0"\n',
                      manifest.read_text(encoding="utf-8"))
        self.assertEqual(self.run_generator("--check")[0], 0)

    def test_rejects_malformed_or_missing_plugin_latest_targets(self) -> None:
        package = self.plugin("tools", "alpha")
        (package / "v01.0.0").mkdir()
        (package / "v2.0.0").symlink_to("v1.0.0")
        latest = package / "latest"
        for target in (None, "v3.0.0", "./v1.0.0", "v01.0.0", "v2.0.0"):
            with self.subTest(target=target):
                latest.unlink(missing_ok=True)
                if target is not None:
                    latest.symlink_to(target)
                code, output = self.run_generator()
                self.assertEqual(code, 2)
                self.assertIn(str(latest), output)


if __name__ == "__main__":
    unittest.main()
