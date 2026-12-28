#!/usr/bin/env python3
"""Tag published plugin versions from a full checkout of the main history."""

import subprocess
import sys

from validate_registry import NAME_PATTERN, VERSION_DIR_PATTERN


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True,
        encoding="utf-8", errors="surrogateescape",
    ).stdout


def exact_versions(revision: str) -> dict[str, str]:
    paths = git("ls-tree", "-r", "-z", "--full-tree", "--name-only", revision, "--", "plugins")
    versions = {}
    for path in paths.split("\0"):
        parts = path.split("/")
        if len(parts) != 5:
            continue
        _, namespace, plugin_id, version, filename = parts
        if (
            filename == "plugin.json"
            and NAME_PATTERN.fullmatch(namespace)
            and NAME_PATTERN.fullmatch(plugin_id)
            and VERSION_DIR_PATTERN.fullmatch(version)
        ):
            versions[f"plugin/{namespace}/{plugin_id}/{version}"] = path
    return versions


def adding_commit(manifest: str) -> str:
    commits = git(
        "log", "--first-parent", "--diff-merges=first-parent", "--diff-filter=A",
        "--no-renames", "--reverse", "--format=%H", "HEAD", "--", manifest,
    ).splitlines()
    if not commits:
        raise ValueError(f"No main commit adding {manifest} was found")
    return commits[0]


def tag_release(tag: str, commit: str) -> None:
    ref = f"refs/tags/{tag}"
    exists = subprocess.run(["git", "show-ref", "--verify", "--quiet", ref])
    if exists.returncode == 1:
        git("tag", "-a", tag, commit, "-m", f"Release {tag}")
        git("push", "--no-follow-tags", "origin", f"{ref}:{ref}")
        print(f"Created {tag} at {commit}")
        return

    exists.check_returncode()
    if git("cat-file", "-t", ref).strip() != "tag":
        raise ValueError("expected an annotated release tag")
    actual = git("rev-parse", "--verify", f"{ref}^{{commit}}").strip()
    if actual != commit:
        raise ValueError(f"expected commit {commit}, found {actual}")


def describe(error: Exception) -> str:
    stderr = error.stderr if isinstance(error, subprocess.CalledProcessError) else None
    return (stderr or str(error)).strip()


def main() -> int:
    try:
        versions = exact_versions("HEAD")
    except subprocess.CalledProcessError as error:
        print(f"ERROR: {describe(error)}", file=sys.stderr)
        return 1
    # A protected tag cannot be moved, so one bad tag must not block the others.
    failed = False
    for tag, manifest in sorted(versions.items()):
        try:
            tag_release(tag, adding_commit(manifest))
        except (subprocess.CalledProcessError, ValueError) as error:
            print(f"ERROR: {tag}: {describe(error)}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
