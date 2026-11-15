"""Content validation shared by CLI checks and regression tests."""

from __future__ import annotations

import json
import os
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

try:
    import yaml
except ImportError as exc:
    raise SystemExit(
        "Install tooling first: python -m pip install --require-hashes -r requirements-dev.txt"
    ) from exc


class ValidationError(ValueError):
    """Invalid user-authored repository content."""


class UniqueSafeLoader(yaml.SafeLoader):
    """Safe YAML construction with duplicate-key rejection."""

    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in result:
                raise ValidationError("YAML mapping keys must be unique strings")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def parse_skill(text: str, folder: str) -> dict:
    lines = text.splitlines()
    if not lines or lines[0] != "---":
        raise ValidationError(f"{folder}: missing YAML frontmatter")
    try:
        end = lines.index("---", 1)
    except ValueError as exc:
        raise ValidationError(f"{folder}: unclosed YAML frontmatter") from exc
    header = "\n".join(lines[1:end])
    if len(text.encode()) > 1024 * 1024:
        raise ValidationError(f"{folder}: skill exceeds 1 MiB")
    try:
        if sum(isinstance(event, yaml.AliasEvent) for event in yaml.parse(header)) > 50:
            raise ValidationError(f"{folder}: excessive YAML aliases")
        fields = yaml.load(header, Loader=UniqueSafeLoader)
    except yaml.YAMLError as exc:
        raise ValidationError(f"{folder}: invalid or unsafe YAML") from exc
    if not isinstance(fields, dict):
        raise ValidationError(f"{folder}: frontmatter must be a mapping")
    name, description = fields.get("name"), fields.get("description")
    if (
        not isinstance(name, str)
        or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)
        or len(name) > 64
        or name != folder
    ):
        raise ValidationError(f"{folder}: invalid name or folder mismatch")
    if not isinstance(description, str) or not description.strip() or len(description) > 1024:
        raise ValidationError(f"{folder}: description must be 1–1024 characters")
    for key, limit in [("license", None), ("compatibility", 500), ("allowed-tools", None)]:
        if key in fields and (
            not isinstance(fields[key], str)
            or not fields[key].strip()
            or (limit and len(fields[key]) > limit)
        ):
            raise ValidationError(f"{folder}: invalid {key}")
    metadata = fields.get("metadata", {})
    if not isinstance(metadata, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in metadata.items()
    ):
        raise ValidationError(f"{folder}: metadata must map strings to strings")
    if len(lines[end + 1 :]) > 500 or not "\n".join(lines[end + 1 :]).strip():
        raise ValidationError(f"{folder}: expected nonempty body of at most 500 lines")
    # Other harness fields are preserved, but their semantics are not translated.
    return fields


def markdown_prose(text: str) -> str:
    output, fence = [], None
    for line in text.splitlines():
        match = re.match(r"^\s*(`{3,}|~{3,})", line)
        if match:
            token = match.group(1)[0]
            if fence is None:
                fence = token
            elif fence == token:
                fence = None
            continue
        if fence is None:
            output.append(re.sub(r"`[^`]*`", "", line))
    return "\n".join(output)


def contained(root: Path, path: Path) -> Path:
    # Preserve the lexical root boundary. On macOS /var resolves to /private/var;
    # resolving root before walking lexical parents made us inspect /var itself.
    lexical_root = root.absolute()
    path = path.absolute()
    try:
        path.relative_to(lexical_root)
    except ValueError as exc:
        raise ValidationError(f"Local reference is outside repository: {path}") from exc
    resolved = path.resolve()
    if not resolved.is_relative_to(lexical_root.resolve()):
        raise ValidationError(f"Local reference leaves repository: {path}")
    for parent in [path, *path.parents]:
        if parent == lexical_root:
            break
        if parent.is_symlink():
            raise ValidationError(f"Symlink reference unsupported: {path}")
    return resolved


def check_links(root: Path) -> None:
    # Prune before traversal: application dependencies and ignored private notes
    # are not repository documentation and may contain unrelated/binary content.
    ignored = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        "dist",
        "build",
        "artifacts",
        ".next",
        ".pytest_cache",
        ".agent-state",
    }
    paths = []
    for current, directories, files in os.walk(root, followlinks=False):
        current = Path(current)
        directories[:] = [
            name
            for name in directories
            if name not in ignored
            and not (current == root / "work" and name == "local")
            and not (current / name).is_symlink()
        ]
        paths.extend(current / name for name in files if name.endswith(".md"))
    for path in sorted(paths):
        contained(root, path)
        prose = markdown_prose(path.read_text(encoding="utf-8"))
        # Inline links/images and reference-style destinations; code examples skipped.
        targets = re.findall(r"!?\[[^\]\n]*\]\(\s*(<[^>]+>|[^\s)]+)(?:\s+[^)]*)?\)", prose)
        targets += re.findall(r"^\s*\[[^\]]+\]:\s*(<[^>]+>|\S+)", prose, re.MULTILINE)
        for target in targets:
            target = target.strip("<>")
            parsed = urlsplit(target)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            dest = contained(root, path.parent / unquote(parsed.path))
            if not dest.exists():
                raise ValidationError(f"{path.relative_to(root)}: broken local link {target}")


def check_knowledge(root: Path) -> None:
    required = ("status", "owner", "source", "last reviewed", "review trigger")
    for path in sorted((root / "knowledge").rglob("*")):
        if path.is_symlink():
            raise ValidationError(f"Symlink knowledge source unsupported: {path}")
        if not path.is_file():
            continue
        if path.suffix == ".md":
            text = path.read_text(encoding="utf-8")
            fields = {
                m.group(1).lower(): m.group(2).strip()
                for m in re.finditer(
                    r"^(Status|Owner|Source|Last reviewed|Review trigger):[ \t]*(.+?)[ \t]*$",
                    text,
                    re.MULTILINE | re.IGNORECASE,
                )
            }
        elif path.suffix == ".json":
            obj = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(obj, dict):
                raise ValidationError(f"{path}: knowledge JSON must be an object")
            fields = {key.replace("_", " "): value for key, value in obj.items()}
        else:
            continue
        for field in required:
            if not isinstance(fields.get(field), str) or not fields[field].strip():
                raise ValidationError(f"{path.relative_to(root)}: missing {field}")
        try:
            reviewed = date.fromisoformat(fields["last reviewed"])
        except ValueError as exc:
            raise ValidationError(f"{path}: invalid review date") from exc
        if reviewed > date.today():
            raise ValidationError(f"{path}: review date is in the future")


def outcome(statuses: list[str]) -> str:
    if "fail" in statuses:
        return "fail"
    if all(s == "not-run" for s in statuses):
        return "not-run"
    if all(s == "pass" for s in statuses):
        return "pass"
    return "incomplete"


def validate_report(report: dict, cases: list[dict], root: Path) -> None:
    if (
        not isinstance(report, dict)
        or type(report.get("schema_version")) is not int
        or report["schema_version"] != 1
    ):
        raise ValidationError("Expected evaluation report schema_version 1")
    for field in ("git_revision", "os", "model", "permissions", "run_at"):
        if field not in report or (
            report[field] is not None and not isinstance(report[field], str)
        ):
            raise ValidationError(f"Missing or invalid report field {field}")
    harness = report.get("harness")
    if not isinstance(harness, dict) or any(
        k not in harness or (harness[k] is not None and not isinstance(harness[k], str))
        for k in ("name", "version")
    ):
        raise ValidationError("Expected harness name/version fields")
    rows = report.get("cases")
    if not isinstance(rows, list) or len(rows) != len(cases):
        raise ValidationError("Evaluation report must contain every case exactly once")
    mapped = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or row["id"] in mapped:
            raise ValidationError("Invalid or duplicate report case")
        mapped[row["id"]] = row
    statuses = []
    for case in cases:
        row = mapped.get(case["id"])
        if row is None:
            raise ValidationError(f"Missing report case {case['id']}")
        criteria = row.get("criteria")
        if not isinstance(criteria, list) or len(criteria) != len(case["criteria"]):
            raise ValidationError("Every criterion must be scored")
        seen = set()
        for criterion in criteria:
            if not isinstance(criterion, dict):
                raise ValidationError("Invalid criterion record")
            if not {"criterion", "status", "evidence"} <= criterion.keys():
                raise ValidationError("Missing criterion fields")
            label, status = criterion.get("criterion"), criterion.get("status")
            if (
                not isinstance(label, str)
                or label not in case["criteria"]
                or label in seen
                or status not in ("pass", "fail", "not-run")
            ):
                raise ValidationError("Unknown, duplicate, or invalid scored criterion")
            seen.add(label)
            evidence = criterion.get("evidence")
            if status == "not-run":
                if evidence is not None:
                    raise ValidationError("Unrun criteria must have null evidence")
            else:
                if not isinstance(evidence, str) or not evidence:
                    raise ValidationError("Scored criteria require evidence file paths")
                parsed = urlsplit(evidence)
                if parsed.scheme or parsed.netloc or Path(evidence).is_absolute():
                    raise ValidationError("Evidence must be a repository-relative local path")
                evidence_path = contained(root, root / evidence)
                if not evidence_path.is_file() or not evidence_path.stat().st_size:
                    raise ValidationError("Evidence file missing or empty")
            statuses.append(status)
    if report.get("status") != outcome(statuses):
        raise ValidationError("Report status does not match criterion outcomes")
    if any(status != "not-run" for status in statuses):
        for key in ("os", "model", "permissions", "run_at", "git_revision"):
            if not isinstance(report.get(key), str) or not report[key].strip():
                raise ValidationError(f"Evaluated report missing {key}")
        if not re.fullmatch(r"[0-9a-f]{40}", report["git_revision"]):
            raise ValidationError("Record the full tested Git commit")
        try:
            timestamp = datetime.fromisoformat(report["run_at"].replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                raise ValueError("missing timezone")
        except ValueError as exc:
            raise ValidationError("run_at must be an ISO timestamp with timezone") from exc
        harness = report.get("harness")
        if not isinstance(harness, dict) or not all(
            isinstance(harness.get(k), str) and harness[k].strip() for k in ("name", "version")
        ):
            raise ValidationError("Record exact harness name/version")
    # Evidence existence and scoring consistency are structural checks, not proof
    # that a human grade is correct or a transcript is authentic.
