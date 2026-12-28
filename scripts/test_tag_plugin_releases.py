import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("tag_plugin_releases.py").resolve()
TAG = "plugin/workspace/toolkit/v2.0.0"
TAG_REF = f"refs/tags/{TAG}"


class TagPluginReleasesTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.repo = root / "repo"
        self.repo.mkdir()
        self.origin = root / "origin.git"
        self.git("init", "-q", "-b", "main")
        self.git("init", "-q", "--bare", str(self.origin))
        self.git("remote", "add", "origin", str(self.origin))
        self.git("config", "user.name", "Registry Test")
        self.git("config", "user.email", "registry@example.invalid")
        self.git("config", "commit.gpgSign", "false")
        self.git("config", "tag.gpgSign", "false")

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=self.repo, check=True, capture_output=True, text=True,
        ).stdout.strip()

    def add_version(self, version: str) -> None:
        manifest = self.repo / "plugins/workspace/toolkit" / f"v{version}" / "plugin.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_text(f'{{"name": "toolkit", "version": "{version}"}}\n', encoding="utf-8")

    def commit(self, message: str) -> str:
        self.git("add", ".")
        self.git("commit", "-qm", message, "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def tag_releases(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT)], cwd=self.repo,
            capture_output=True, text=True,
        )

    def remote_ref(self, ref: str) -> str:
        return self.git("--git-dir", str(self.origin), "rev-parse", "--verify", ref)

    def test_fast_forward_tags_exact_version_at_adding_commit(self) -> None:
        self.commit("Before release")
        self.add_version("2.0.0")
        (self.repo / "plugins/workspace/toolkit/latest").symlink_to("v2.0.0")
        unrelated = self.repo / "plugins/workspace/toolkit/v3.0.0/.claude-plugin/plugin.json"
        unrelated.parent.mkdir(parents=True)
        unrelated.write_text("{}\n", encoding="utf-8")
        release = self.commit("New release")
        (self.repo / "README.md").write_text("Registry\n", encoding="utf-8")
        head = self.commit("Add registry README")
        self.git("tag", "-a", "unrelated", release, "-m", "Unrelated tag")
        self.git("config", "push.followTags", "true")

        result = self.tag_releases()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("--git-dir", str(self.origin), "tag", "--list"), TAG)
        self.assertEqual(self.git("--git-dir", str(self.origin), "cat-file", "-t", TAG_REF), "tag")
        target = self.remote_ref(f"{TAG_REF}^{{commit}}")
        self.assertEqual(target, release)
        self.assertNotEqual(target, head)

    def test_rerun_preserves_remote_tag_object(self) -> None:
        self.add_version("2.0.0")
        self.commit("New release")
        first = self.tag_releases()
        self.assertEqual(first.returncode, 0, first.stderr)
        original_tag = self.remote_ref(TAG_REF)

        second = self.tag_releases()

        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(second.stdout, "")
        self.assertEqual(self.remote_ref(TAG_REF), original_tag)

    def test_rejects_lightweight_tag_even_at_correct_commit(self) -> None:
        self.add_version("2.0.0")
        release = self.commit("New release")
        self.git("tag", TAG, release)
        self.git("push", "origin", TAG_REF)
        result = self.tag_releases()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("annotated release tag", result.stderr)
        self.assertEqual(self.remote_ref(TAG_REF), release)

    def test_mismatched_tag_stays_at_original_commit(self) -> None:
        before = self.commit("Before release")
        self.add_version("2.0.0")
        head = self.commit("New release")
        self.git("tag", "-a", TAG, before, "-m", "Mismatched tag")
        self.git("push", "origin", TAG_REF)
        original_tag = self.remote_ref(TAG_REF)

        result = self.tag_releases()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"{TAG}: expected commit {head}, found {before}", result.stderr)
        self.assertEqual(self.remote_ref(TAG_REF), original_tag)

    def test_failed_tags_do_not_block_later_ones(self) -> None:
        before = self.commit("Before release")
        for version in ("1.0.0", "2.0.0", "3.0.0", "4.0.0"):
            self.add_version(version)
        head = self.commit("New releases")
        mismatched = "plugin/workspace/toolkit/v1.0.0"
        self.git("tag", "-a", mismatched, before, "-m", "Mismatched tag")
        self.git("push", "origin", f"refs/tags/{mismatched}")
        refused = "plugin/workspace/toolkit/v3.0.0"
        hook = self.origin / "hooks/update"
        hook.write_text(
            f'#!/bin/sh\nif [ "$1" = refs/tags/{refused} ]; then echo "blocked by rule" >&2; exit 1; fi\n',
            encoding="utf-8",
        )
        hook.chmod(0o755)

        result = self.tag_releases()

        self.assertEqual(result.returncode, 1)
        self.assertIn(f"ERROR: {mismatched}: expected commit {head}, found {before}", result.stderr)
        self.assertIn(f"ERROR: {refused}: ", result.stderr)
        self.assertIn("blocked by rule", result.stderr)
        self.assertEqual(self.remote_ref(f"refs/tags/{mismatched}^{{commit}}"), before)
        self.assertEqual(self.git("--git-dir", str(self.origin), "tag", "--list").splitlines(), [
            mismatched, TAG, "plugin/workspace/toolkit/v4.0.0",
        ])
        for tag in (TAG, "plugin/workspace/toolkit/v4.0.0"):
            self.assertEqual(self.remote_ref(f"refs/tags/{tag}^{{commit}}"), head)

    def test_backfill_tags_the_first_main_commit(self) -> None:
        self.commit("Before release")
        self.git("checkout", "-qb", "feature")
        self.add_version("2.0.0")
        self.commit("Prepare plugin version")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "feature", "-m", "Release plugin version")
        release = self.git("rev-parse", "HEAD")
        self.commit("After release")

        result = self.tag_releases()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.remote_ref(f"{TAG_REF}^{{commit}}"), release)


if __name__ == "__main__":
    unittest.main()
