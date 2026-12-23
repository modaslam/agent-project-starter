#!/usr/bin/env python3
"""Offline checks and conservative cross-harness skill synchronization."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

# Support import-by-file regression tests as well as direct CLI execution.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validation import ValidationError as ProjectError
from validation import check_knowledge, check_links, parse_skill, validate_report

ROOT = Path(__file__).resolve().parents[1]
SOURCE, DEST, MANIFEST = ".agents/skills", ".claude/skills", ".claude/skill-sync.json"
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")


def safe(root: Path, relative: str) -> Path:
    rel = PurePosixPath(relative)
    if (
        rel.is_absolute()
        or not rel.parts
        or any(p in (".", "..") or ":" in p or "\\" in p for p in rel.parts)
    ):
        raise ProjectError(f"Unsafe path: {relative}")
    path = root
    for part in rel.parts:
        path /= part
        if path.is_symlink():
            raise ProjectError(f"Symlink not supported: {relative}")
    return path


def inventory(root: Path, base: str) -> dict[str, bytes]:
    folder = safe(root, base)
    if not folder.exists():
        return {}
    if not folder.is_dir():
        raise ProjectError(f"Not a directory: {base}")
    result = {}
    portable_names = set()
    for p in sorted(folder.rglob("*")):
        rel = p.relative_to(folder).as_posix()
        safe(root, f"{base}/{rel}")
        folded = rel.casefold()
        if folded in portable_names:
            raise ProjectError(f"Case-insensitive path collision: {rel}")
        portable_names.add(folded)
        for part in PurePosixPath(rel).parts:
            if (
                part.endswith((" ", "."))
                or re.search(r'[<>:"|?*]', part)
                or re.fullmatch(
                    r"(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", part, re.IGNORECASE
                )
            ):
                raise ProjectError(f"Nonportable Windows filename: {rel}")
        if p.is_file():
            data = p.read_bytes()
            # Git stores text with LF, so compare and copy what CI will check out.
            result[rel] = data if b"\0" in data else data.replace(b"\r\n", b"\n")
        elif not p.is_dir():
            raise ProjectError(f"Not a regular file: {p}")
    return result


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".sync-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def sync(root: Path, check: bool = False) -> None:
    if not safe(root, SOURCE).is_dir():
        raise ProjectError(f"Missing {SOURCE}")
    source, actual = inventory(root, SOURCE), inventory(root, DEST)
    path = safe(root, MANIFEST)
    previous = {}
    if path.exists():
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if (
            not isinstance(manifest, dict)
            or type(manifest.get("version")) is not int
            or manifest.get("version") != 1
            or not isinstance(manifest.get("files"), dict)
        ):
            raise ProjectError("Invalid sync manifest")
        previous = manifest["files"]
        for key, value in previous.items():
            safe(root, f"{DEST}/{key}")
            if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
                raise ProjectError("Invalid manifest hash")
    expected = {k: digest(v) for k, v in source.items()}
    if check:
        if previous != expected or actual != source:
            raise ProjectError("Adapter drift: inspect changes, then run project.py sync")
        return
    # Complete preflight before mutation; never discard human changes.
    for key, data in actual.items():
        if key not in previous or digest(data) != previous[key]:
            raise ProjectError(f"Unmanaged or edited destination; reconcile first: {DEST}/{key}")
    for key in source:
        target = safe(root, f"{DEST}/{key}")
        if target.exists() and not target.is_file():
            raise ProjectError(f"Destination collision: {target}")
        for parent in target.parents:
            if parent == root:
                break
            if parent.exists() and not parent.is_dir():
                raise ProjectError(f"Parent is not a directory: {parent}")
    for key, data in source.items():
        if actual.get(key) != data:
            write(safe(root, f"{DEST}/{key}"), data)
    for key in sorted(set(previous) - set(source)):
        safe(root, f"{DEST}/{key}").unlink(missing_ok=True)
    dest = safe(root, DEST)
    if dest.exists():
        for p in sorted(
            (p for p in dest.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True
        ):
            if not any(p.iterdir()):
                p.rmdir()
    write(
        path,
        (json.dumps({"version": 1, "files": expected}, indent=2, sort_keys=True) + "\n").encode(),
    )


def validate(root: Path) -> None:
    for filename in (
        "AGENTS.md",
        "CLAUDE.md",
        "knowledge/index.md",
        "knowledge/project.md",
        "runtime/README.md",
        "README.md",
        "PROJECT_CONTEXT.md",
        "LICENSE",
        "CONTRIBUTING.md",
        "SECURITY.md",
    ):
        p = safe(root, filename)
        if not p.is_file() or not p.read_text(encoding="utf-8").strip():
            raise ProjectError(f"Missing or empty: {filename}")
    if safe(root, "CLAUDE.md").read_text(encoding="utf-8").strip() != "@AGENTS.md":
        raise ProjectError("Expected CLAUDE.md import @AGENTS.md")
    files = inventory(root, SOURCE)
    folders = {PurePosixPath(k).parts[0] for k in files}
    if not folders:
        raise ProjectError("No skills found")
    for folder in folders:
        if not NAME.fullmatch(folder) or len(folder) > 64:
            raise ProjectError(f"Invalid skill folder: {folder}")
        key = f"{folder}/SKILL.md"
        if key not in files:
            raise ProjectError(f"Missing {key}")
        parse_skill(files[key].decode("utf-8"), folder)
    cases = json.loads(safe(root, "evals/cases.json").read_text(encoding="utf-8"))
    ids = set()
    if not isinstance(cases, list) or not cases:
        raise ProjectError("Cases must be a nonempty list")
    for case in cases:
        if not isinstance(case, dict):
            raise ProjectError("Invalid evaluation case")
        ident, prompt, criteria = case.get("id"), case.get("prompt"), case.get("criteria")
        if not isinstance(ident, str) or not NAME.fullmatch(ident) or ident in ids:
            raise ProjectError("Case IDs must be unique valid names")
        if (
            not isinstance(prompt, str)
            or not prompt.strip()
            or not isinstance(criteria, list)
            or not criteria
            or not all(isinstance(c, str) and c.strip() for c in criteria)
            or not isinstance(case.get("critical"), bool)
        ):
            raise ProjectError(f"Incomplete case: {ident}")
        if len(criteria) != len(set(criteria)):
            raise ProjectError(f"Duplicate criteria in case: {ident}")
        ids.add(ident)
    fixture = json.loads(
        safe(root, "knowledge/examples/diagnostics.json").read_text(encoding="utf-8")
    )
    if (
        not isinstance(fixture, dict)
        or fixture.get("synthetic") is not True
        or fixture.get("environment") != "offline-demo"
    ):
        raise ProjectError("Demo diagnostics must be synthetic")
    check_knowledge(root)
    check_links(root)
    for report_path in [
        root / "evals/report-template.json",
        *sorted((root / "evals/reports").glob("*.json")),
    ]:
        validate_report(json.loads(report_path.read_text(encoding="utf-8")), cases, root)
    sync(root, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sync").add_argument("--check", action="store_true")
    sub.add_parser("check")
    sub.add_parser("report").add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "sync":
            sync(ROOT, check=args.check)
            print(
                "Skill adapter copies verified."
                if args.check
                else "Skill adapter copies synchronized."
            )
        elif args.command == "report":
            cases = json.loads((ROOT / "evals/cases.json").read_text(encoding="utf-8"))
            validate_report(json.loads(args.path.read_text(encoding="utf-8")), cases, ROOT)
            print(
                "Evaluation report structure and evidence references verified; scores are human supplied."
            )
        else:
            validate(ROOT)
            subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests"), "-v"],
                cwd=ROOT,
                check=True,
            )
            print("Starter structure, adapter copies, fixtures, and tooling tests passed.")
            print("Native harness/model behavior: not evaluated by this command.")
        return 0
    except (ProjectError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Check failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
