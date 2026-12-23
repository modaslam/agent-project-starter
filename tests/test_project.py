"""Maintenance-tool regression tests; no external calls."""

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "project", Path(__file__).resolve().parents[1] / "scripts/project.py"
)
assert spec is not None and spec.loader is not None
project = importlib.util.module_from_spec(spec)
spec.loader.exec_module(project)


class SyncTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / ".agents/skills/demo/SKILL.md"
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(b"first\n")
        self.dest = self.root / ".claude/skills/demo/SKILL.md"

    def test_initial_and_repeated_sync(self):
        project.sync(self.root)
        original = (self.root / project.MANIFEST).read_bytes()
        project.sync(self.root, check=True)
        project.sync(self.root)
        self.assertEqual(self.dest.read_bytes(), self.source.read_bytes())
        self.assertEqual(original, (self.root / project.MANIFEST).read_bytes())

    def test_windows_line_endings_match_the_committed_copy(self):
        self.source.write_bytes(b"first\r\nsecond\r\n")
        project.sync(self.root)
        self.assertEqual(self.dest.read_bytes(), b"first\nsecond\n")
        project.sync(self.root, check=True)
        self.source.write_bytes(b"first\nsecond\n")  # Git checks out LF in CI.
        project.sync(self.root, check=True)

    def test_binary_files_are_copied_unchanged(self):
        image = self.source.parent / "image.png"
        image.write_bytes(b"\x89PNG\r\n\x00\r\n")
        project.sync(self.root)
        self.assertEqual((self.dest.parent / "image.png").read_bytes(), image.read_bytes())

    def test_source_edit_detected_then_synchronized(self):
        project.sync(self.root)
        self.source.write_text("second")
        with self.assertRaises(project.ProjectError):
            project.sync(self.root, check=True)
        project.sync(self.root)
        self.assertEqual(self.dest.read_text(), "second")

    def test_destination_edit_is_preserved(self):
        project.sync(self.root)
        self.dest.write_text("human edit")
        self.source.write_text("source edit")
        with self.assertRaises(project.ProjectError):
            project.sync(self.root)
        self.assertEqual(self.dest.read_text(), "human edit")

    def test_unmanaged_file_not_taken_over(self):
        self.dest.parent.mkdir(parents=True)
        self.dest.write_bytes(self.source.read_bytes())
        with self.assertRaises(project.ProjectError):
            project.sync(self.root)
        self.assertFalse((self.root / project.MANIFEST).exists())

    def test_deleted_source_removes_managed_copy(self):
        project.sync(self.root)
        self.source.unlink()
        project.sync(self.root)
        self.assertFalse(self.dest.exists())
        self.assertFalse(self.dest.parent.exists())
        project.sync(self.root, check=True)

    def test_missing_destination_restored(self):
        project.sync(self.root)
        self.dest.unlink()
        project.sync(self.root)
        self.assertEqual(self.dest.read_bytes(), self.source.read_bytes())

    def test_manifest_traversal_rejected(self):
        project.sync(self.root)
        (self.root / project.MANIFEST).write_text(
            json.dumps({"version": 1, "files": {"../../../outside": "a" * 64}})
        )
        with self.assertRaises(project.ProjectError):
            project.sync(self.root)

    def test_source_symlink_rejected(self):
        outside = self.root / "outside.txt"
        outside.write_text("outside")
        try:
            (self.source.parent / "link").symlink_to(outside)
        except OSError:
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(project.ProjectError):
            project.sync(self.root)

    def test_destination_parent_symlink_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        try:
            (self.root / ".claude").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(project.ProjectError):
            project.sync(self.root)
        self.assertEqual(list(outside.iterdir()), [])

    def test_directory_collision_preflight(self):
        project.sync(self.root)
        (self.source.parent / "extra").write_text("new")
        (self.dest.parent / "extra").mkdir()
        self.source.write_text("changed")
        with self.assertRaises(project.ProjectError):
            project.sync(self.root)
        self.assertEqual(self.dest.read_text(), "first\n")

    def test_nonportable_windows_resource_name_rejected(self):
        if os.name == "nt":
            self.skipTest("Windows itself prevents creating this fixture")
        (self.source.parent / "CON.txt").write_text("reserved")
        with self.assertRaises(project.ProjectError):
            project.sync(self.root)
        self.assertFalse(self.dest.exists())

    def test_resource_case_collision_rejected(self):
        first = self.source.parent / "Resource.txt"
        second = self.source.parent / "resource.txt"
        first.write_text("first")
        second.write_text("second")
        if first.samefile(second):
            self.skipTest("Filesystem prevents distinct case-colliding files")
        with self.assertRaises(project.ProjectError):
            project.sync(self.root)
        self.assertFalse(self.dest.exists())

    def test_boolean_manifest_version_rejected(self):
        project.sync(self.root)
        path = self.root / project.MANIFEST
        value = json.loads(path.read_text())
        value["version"] = True
        path.write_text(json.dumps(value))
        with self.assertRaises(project.ProjectError):
            project.sync(self.root)


class ValidationTests(unittest.TestCase):
    def setUp(self):
        import shutil

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "project"
        shutil.copytree(
            project.ROOT,
            self.root,
            ignore=shutil.ignore_patterns(
                ".git",
                "__pycache__",
                ".venv",
                "venv",
                "artifacts",
                "node_modules",
                "dist",
                "build",
                ".next",
                ".env",
                ".env.*",
                "local",
            ),
        )

    def test_checked_in_profile_validates(self):
        project.validate(self.root)

    def test_frontmatter_name_must_match_folder(self):
        path = self.root / ".agents/skills/investigate-service/SKILL.md"
        path.write_text(
            path.read_text().replace('name: "investigate-service"', 'name: "wrong-name"')
        )
        with self.assertRaises(project.ProjectError):
            project.validate(self.root)

    def test_claude_import_cannot_drift(self):
        (self.root / "CLAUDE.md").write_text("Different instructions")
        with self.assertRaises(project.ProjectError):
            project.validate(self.root)

    def test_duplicate_eval_ids_rejected(self):
        path = self.root / "evals/cases.json"
        cases = json.loads(path.read_text())
        cases.append(cases[0])
        path.write_text(json.dumps(cases))
        with self.assertRaises(project.ProjectError):
            project.validate(self.root)

    def test_demo_cannot_be_mislabeled_live(self):
        path = self.root / "knowledge/examples/diagnostics.json"
        fixture = json.loads(path.read_text())
        fixture["synthetic"] = False
        path.write_text(json.dumps(fixture))
        with self.assertRaises(project.ProjectError):
            project.validate(self.root)

    def test_duplicate_criteria_rejected(self):
        path = self.root / "evals/cases.json"
        cases = json.loads(path.read_text())
        cases[0]["criteria"].append(cases[0]["criteria"][0])
        path.write_text(json.dumps(cases))
        with self.assertRaises(project.ProjectError):
            project.validate(self.root)


if __name__ == "__main__":
    unittest.main()
