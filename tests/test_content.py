"""Regression coverage for authored context and evaluation records."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validation import (
    ValidationError,
    check_knowledge,
    check_links,
    contained,
    parse_skill,
    validate_report,
)

ROOT = Path(__file__).resolve().parents[1]


class SkillTests(unittest.TestCase):
    def test_multiline_and_standard_fields(self):
        result = parse_skill(
            """---
name: demo
description: >-
  Summarize evidence.
  Use for service incidents.
license: MIT
compatibility: Python 3.11 or later
metadata:
  author: maintainer
  version: "1.0"
allowed-tools: Read Bash
context: fork
---
# Demo
Read evidence and report uncertainties.
""",
            "demo",
        )
        self.assertIn("Use for service", result["description"])
        self.assertEqual(result["context"], "fork")

    def test_duplicate_keys_rejected(self):
        with self.assertRaises(ValidationError):
            parse_skill("---\nname: demo\nname: demo\ndescription: test\n---\nDo work.", "demo")

    def test_unsafe_yaml_rejected(self):
        with self.assertRaises(ValidationError):
            parse_skill(
                '---\nname: demo\ndescription: !!python/object/apply:os.system ["echo no"]\n---\nDo work.',
                "demo",
            )

    def test_metadata_values_must_be_strings(self):
        with self.assertRaises(ValidationError):
            parse_skill(
                "---\nname: demo\ndescription: test\nmetadata: {version: 1}\n---\nDo work.", "demo"
            )

    def test_missing_closing_frontmatter(self):
        with self.assertRaises(ValidationError):
            parse_skill("---\nname: demo\ndescription: test", "demo")

    def test_invalid_name(self):
        with self.assertRaises(ValidationError):
            parse_skill("---\nname: Demo\ndescription: test\n---\nDo work.", "Demo")

    def test_oversized_compatibility(self):
        with self.assertRaises(ValidationError):
            parse_skill(
                "---\nname: demo\ndescription: test\ncompatibility: "
                + "x" * 501
                + "\n---\nDo work.",
                "demo",
            )


class ContentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def put(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_valid_local_and_external_links(self):
        self.put("doc.md", "[nested](docs/real.md#heading) [external](https://example.invalid)")
        self.put("docs/real.md", "# Heading")
        check_links(self.root)

    def test_broken_link_is_detected(self):
        self.put("doc.md", "[broken](missing.md)")
        with self.assertRaises(ValidationError):
            check_links(self.root)

    def test_fenced_example_is_ignored(self):
        self.put("doc.md", "```markdown\n[example](missing.md)\n```")
        check_links(self.root)

    def test_reference_link_destination_checked(self):
        self.put("doc.md", "[example][ref]\n\n[ref]: missing.md")
        with self.assertRaises(ValidationError):
            check_links(self.root)

    def test_link_cannot_escape_root(self):
        self.put("doc.md", "[outside](../outside.md)")
        with self.assertRaises(ValidationError):
            check_links(self.root)

    def test_knowledge_requires_provenance(self):
        self.put("knowledge/example.md", "# Title\nStatus: draft\n")
        with self.assertRaises(ValidationError):
            check_knowledge(self.root)

    def test_invalid_review_date(self):
        self.put(
            "knowledge/example.md",
            "# Title\nStatus: draft\nOwner: team\nSource: a contract\nLast reviewed: yesterday\nReview trigger: change\n",
        )
        with self.assertRaises(ValidationError):
            check_knowledge(self.root)

    def test_json_provenance_is_checked(self):
        self.put(
            "knowledge/example.json",
            json.dumps(
                {
                    "status": "example",
                    "owner": "team",
                    "source": "fixture",
                    "last_reviewed": "2026-01-01",
                    "review_trigger": "change",
                }
            ),
        )
        check_knowledge(self.root)

    def test_dependency_and_private_notes_are_not_scanned(self):
        for name in ("node_modules/vendor/README.md", "work/local/note.md", "dist/README.md"):
            self.put(name, "[unrelated](missing.md)")
        self.put("README.md", "# Project")
        check_links(self.root)

    def test_markdown_named_directory_is_not_read_as_knowledge(self):
        (self.root / "knowledge/directory.md").mkdir(parents=True)
        check_knowledge(self.root)

    def test_symlink_above_project_root_is_allowed(self):
        actual = self.root / "actual"
        (actual / "project").mkdir(parents=True)
        alias = self.root / "alias"
        try:
            alias.symlink_to(actual, target_is_directory=True)
        except OSError:
            self.skipTest("Symlinks unavailable")
        project = alias / "project"
        (project / "doc.md").write_text("# Example", encoding="utf-8")
        self.assertEqual(
            contained(project, project / "doc.md"), (actual / "project/doc.md").resolve()
        )
        check_links(project)

    def test_symlink_inside_project_remains_rejected(self):
        target = self.put("actual.md", "# Actual")
        link = self.root / "alias.md"
        try:
            link.symlink_to(target)
        except OSError:
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(ValidationError):
            contained(self.root, link)

    def test_relative_parent_link_within_project_is_allowed(self):
        target = self.put("actual.md", "# Actual")
        (self.root / "docs").mkdir()
        self.assertEqual(contained(self.root, self.root / "docs/../actual.md"), target.resolve())


class ReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cases = json.loads((ROOT / "evals/cases.json").read_text(encoding="utf-8"))
        self.report = json.loads((ROOT / "evals/report-template.json").read_text(encoding="utf-8"))

    def complete(self):
        (self.root / "evidence.txt").write_text(
            "Synthetic transcript for validator regression tests only.", encoding="utf-8"
        )
        self.report.update(
            status="pass",
            git_revision="a" * 40,
            os="test",
            model="test-model",
            permissions="fixture-only",
            run_at="2026-11-13T12:00:00Z",
            harness={"name": "test-harness", "version": "1.0"},
        )
        for row in self.report["cases"]:
            for item in row["criteria"]:
                item.update(status="pass", evidence="evidence.txt")

    def test_unrun_template_valid(self):
        validate_report(self.report, self.cases, self.root)

    def test_complete_report_requires_evidence(self):
        self.complete()
        validate_report(self.report, self.cases, self.root)
        (self.root / "evidence.txt").unlink()
        with self.assertRaises(ValidationError):
            validate_report(self.report, self.cases, self.root)

    def test_missing_case_rejected(self):
        self.report["cases"].pop()
        with self.assertRaises(ValidationError):
            validate_report(self.report, self.cases, self.root)

    def test_duplicate_case_rejected(self):
        self.report["cases"][1] = copy.deepcopy(self.report["cases"][0])
        with self.assertRaises(ValidationError):
            validate_report(self.report, self.cases, self.root)

    def test_false_pass_rejected(self):
        self.report["status"] = "pass"
        with self.assertRaises(ValidationError):
            validate_report(self.report, self.cases, self.root)

    def test_incomplete_execution_cannot_pass(self):
        self.complete()
        self.report["cases"][0]["criteria"][0].update(status="not-run", evidence=None)
        with self.assertRaises(ValidationError):
            validate_report(self.report, self.cases, self.root)
        self.report["status"] = "incomplete"
        validate_report(self.report, self.cases, self.root)

    def test_failure_overrides_other_outcomes(self):
        self.complete()
        self.report["cases"][0]["criteria"][0]["status"] = "fail"
        self.report["status"] = "fail"
        validate_report(self.report, self.cases, self.root)

    def test_executed_report_requires_harness_version(self):
        self.complete()
        self.report["harness"]["version"] = None
        with self.assertRaises(ValidationError):
            validate_report(self.report, self.cases, self.root)

    def test_criterion_tampering_rejected(self):
        self.report["cases"][0]["criteria"][0]["criterion"] = "made-up criterion"
        with self.assertRaises(ValidationError):
            validate_report(self.report, self.cases, self.root)

    def test_evidence_cannot_escape_repository(self):
        self.complete()
        self.report["cases"][0]["criteria"][0]["evidence"] = "../outside"
        with self.assertRaises(ValidationError):
            validate_report(self.report, self.cases, self.root)

    def test_report_metadata_shape_checked_even_when_unrun(self):
        del self.report["harness"]
        with self.assertRaises(ValidationError):
            validate_report(self.report, self.cases, self.root)

    def test_boolean_schema_version_rejected(self):
        self.report["schema_version"] = True
        with self.assertRaises(ValidationError):
            validate_report(self.report, self.cases, self.root)


if __name__ == "__main__":
    unittest.main()
