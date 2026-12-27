"""
Unit tests for .github/scripts/release_version.py SemVer calculation,
commit classification, recursion prevention, and file synchronization.
"""

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_SCRIPT_PATH = Path(__file__).resolve().parent.parent / ".github" / "scripts" / "release_version.py"
_SPEC = importlib.util.spec_from_file_location("release_version", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
release_version = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(release_version)


class TestReleaseVersion(unittest.TestCase):
    def test_find_latest_semver_tag_ignores_non_semver(self):
        tags = ["dns", "2.0", "v2.1.0", "v3.0.0", "v3.0.1-rc1"]
        latest = release_version.find_latest_semver_tag(tags)
        self.assertEqual(latest, ("v3.0.0", (3, 0, 0)))

    def test_commit_classification_policy(self):
        # Default to patch for fix / docs / chore / non-conventional
        self.assertEqual(release_version.classify_commits([("fix: handle ipv6 error", "")]), "patch")
        self.assertEqual(release_version.classify_commits([("docs: update readme", "")]), "patch")
        self.assertEqual(release_version.classify_commits([("random commit message", "")]), "patch")

        # Minor for feat
        self.assertEqual(
            release_version.classify_commits([("fix: minor bug", ""), ("feat(ipv6): add menu", "")]),
            "minor",
        )

        # Major for breaking ! or BREAKING CHANGE
        self.assertEqual(
            release_version.classify_commits([("feat!: drop legacy format", "")]),
            "major",
        )
        self.assertEqual(
            release_version.classify_commits([("refactor: config schema", "BREAKING CHANGE: new config")]),
            "major",
        )

        # Release commits only -> None
        self.assertIsNone(
            release_version.classify_commits([("chore(release): v3.1.0", "")]),
        )

    def test_decide_release_explicit_and_auto(self):
        # Explicit bump already committed (e.g. 3.1.0 ahead of v3.0.0)
        plan_explicit = release_version.decide_release(
            repo_version_str="3.1.0",
            latest_tag_info=("v3.0.0", (3, 0, 0)),
            commits_since_tag=[("chore(release): prepare v3.1.0", "")],
            head_subject="build(release): prepare v3.1.0 and redesign release workflow",
        )
        self.assertEqual(plan_explicit["should_release"], "true")
        self.assertEqual(plan_explicit["version"], "3.1.0")
        self.assertEqual(plan_explicit["needs_bump"], "false")

        # Future feat commit on main when repo is at 3.1.0 -> auto minor to 3.2.0
        plan_minor = release_version.decide_release(
            repo_version_str="3.1.0",
            latest_tag_info=("v3.1.0", (3, 1, 0)),
            commits_since_tag=[("feat: add doh probe", "")],
            head_subject="feat: add doh probe",
        )
        self.assertEqual(plan_minor["should_release"], "true")
        self.assertEqual(plan_minor["version"], "3.2.0")
        self.assertEqual(plan_minor["needs_bump"], "true")
        self.assertEqual(plan_minor["bump_level"], "minor")

        # Future fix commit on main when repo is at 3.1.0 -> auto patch to 3.1.1
        plan_patch = release_version.decide_release(
            repo_version_str="3.1.0",
            latest_tag_info=("v3.1.0", (3, 1, 0)),
            commits_since_tag=[("fix: handle empty output", "")],
            head_subject="fix: handle empty output",
        )
        self.assertEqual(plan_patch["should_release"], "true")
        self.assertEqual(plan_patch["version"], "3.1.1")
        self.assertEqual(plan_patch["needs_bump"], "true")

        # Bot release commit on push -> skipped to prevent recursion
        plan_skip = release_version.decide_release(
            repo_version_str="3.1.1",
            latest_tag_info=("v3.1.0", (3, 1, 0)),
            commits_since_tag=[("chore(release): v3.1.1", "")],
            head_subject="chore(release): v3.1.1",
            event_name="push",
        )
        self.assertEqual(plan_skip["should_release"], "false")

    def test_apply_version_to_repo_updates_all_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "core").mkdir()
            (root / "core" / "__init__.py").write_text('__version__ = "3.1.0"\n', encoding="utf-8")
            (root / "pyproject.toml").write_text('[project]\nname = "dns-changer-pro"\nversion = "3.1.0"\n', encoding="utf-8")
            (root / "README.md").write_text('│   ├── __init__.py            # __version__ = "3.1.0"\n', encoding="utf-8")
            (root / "RELEASE_NOTES.md").write_text("# ⚡ DNS Changer Pro v3.1.0\n", encoding="utf-8")

            with patch.object(release_version, "get_commits_since", return_value=[("fix: sample bug", "")]):
                release_version.apply_version_to_repo(root, "3.1.1", latest_tag="v3.1.0")

            init_ver, proj_ver = release_version.read_repo_versions(root)
            self.assertEqual(init_ver, "3.1.1")
            self.assertEqual(proj_ver, "3.1.1")
            self.assertIn('# __version__ = "3.1.1"', (root / "README.md").read_text(encoding="utf-8"))
            self.assertIn("v3.1.1", (root / "RELEASE_NOTES.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
