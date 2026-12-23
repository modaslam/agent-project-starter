"""Release packaging and publishing guards; no Git, GitHub or npm calls."""

import contextlib
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "release", Path(__file__).resolve().parents[1] / "scripts/release.py"
)
assert spec is not None and spec.loader is not None
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

COMMIT = "a" * 40
REPO = "example/studio"


class VersionTests(unittest.TestCase):
    def test_only_numeric_release_versions_are_accepted(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "studio/frontend/package.json"
            path.parent.mkdir(parents=True)
            path.write_text('{"version": "1.2.3"}', encoding="utf-8")
            self.assertEqual(release.version(Path(folder)), "1.2.3")
            for value in ("1.2", "1.2.3-beta", "v1.2.3", 1):
                with self.subTest(value=value):
                    path.write_text(json.dumps({"version": value}), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        release.version(Path(folder))


class PackageTests(unittest.TestCase):
    def test_uncommitted_changes_are_rejected_before_building(self):
        with (
            patch.object(release, "output", return_value=" M README.md"),
            patch.object(release, "archive") as archive,
            patch.object(release.subprocess, "run") as execute,
        ):
            with self.assertRaisesRegex(ValueError, "Commit your changes"):
                release.package(None)
        archive.assert_not_called()
        execute.assert_not_called()


class PublishTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.candidate = Path(temp.name) / f"{release.stamp(COMMIT, '1.2.3')}.zip"
        self.candidate.write_bytes(b"synthetic archive")
        checksum = hashlib.sha256(b"synthetic archive").hexdigest()
        self.candidate.with_suffix(".json").write_text(
            json.dumps({"commit": COMMIT, "version": "1.2.3", "sha256": checksum}),
            encoding="utf-8",
        )
        self.candidate.with_suffix(".zip.sha256").write_text(
            f"{checksum}  {self.candidate.name}\n", encoding="ascii"
        )
        self.conclusion = "success"
        self.tags = ""
        self.workflows: list[str] = []

    def answer(self, *args: str) -> str:
        if args[:3] == ("gh", "repo", "view"):
            return "main"
        if args[:3] == ("gh", "run", "list"):
            self.workflows.append(args[args.index("--workflow") + 1])
            return json.dumps([{"headSha": COMMIT, "conclusion": self.conclusion}])
        if args[:2] == ("gh", "api"):
            return self.tags
        raise AssertionError(args)

    def publish(self, yes=True, repo=REPO):
        with (
            patch.object(release, "output", side_effect=self.answer),
            patch.object(release.subprocess, "run") as execute,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            try:
                release.publish(self.candidate, repo, yes)
            finally:
                self.commands = [call.args[0] for call in execute.call_args_list]

    def test_verified_candidate_is_published_for_its_commit(self):
        self.publish()
        self.assertEqual(self.workflows, list(release.WORKFLOWS))
        self.assertEqual(len(self.commands), 1)
        command = self.commands[0]
        self.assertEqual(command[:4], ["gh", "release", "create", "v1.2.3"])
        self.assertEqual(command[command.index("--target") + 1], COMMIT)
        self.assertEqual(command[command.index("--repo") + 1], REPO)

    def test_nothing_is_published_without_confirmation(self):
        self.publish(yes=False)
        self.assertEqual(self.commands, [])

    def test_changed_archive_is_rejected_before_contacting_github(self):
        self.candidate.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            self.publish()
        self.assertEqual((self.workflows, self.commands), ([], []))

    def test_failed_ci_and_existing_tag_block_publishing(self):
        self.conclusion = "failure"
        with self.assertRaisesRegex(ValueError, "successful push run"):
            self.publish()
        self.assertEqual(self.commands, [])
        self.conclusion, self.tags = "success", "refs/tags/v1.2.3"
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.publish()
        self.assertEqual(self.commands, [])

    def test_repository_must_be_owner_and_name(self):
        for repo in ("studio", "https://github.com/example/studio", "--help/x y"):
            with self.subTest(repo=repo), self.assertRaisesRegex(ValueError, "owner/repository"):
                self.publish(repo=repo)


if __name__ == "__main__":
    unittest.main()
