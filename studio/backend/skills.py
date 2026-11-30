"""Read project skills and keep Studio-authored Markdown in local workspace state."""

from pathlib import Path
from typing import Literal

from runtime.definitions import project_file, validate_name
from runtime.environment import environment
from runtime.initializer import apply_initialization

from .management import ManagementError, atomic_replace, bounded, reject_credentials, revision
from .models import SKILL_CAPACITY, SkillEdit, SkillEntry, SkillSummary

PROJECT = ".agents/skills"
STUDIO = ".agent-state/studio-skills"


def local_path(root: Path, name: str) -> Path:
    return project_file(root, f"{STUDIO}/{validate_name(name)}.md")


def local_count(root: Path) -> int:
    folder = project_file(root, STUDIO)
    return sum(1 for _ in folder.iterdir()) if folder.exists() else 0


def validate_text(text: str) -> None:
    if not text.strip() or "\0" in text:
        raise ManagementError("Enter nonempty Markdown text")


def skill_paths(root: Path) -> dict[str, tuple[Path, SkillSummary]]:
    result: dict[str, tuple[Path, SkillSummary]] = {}
    directories: tuple[tuple[str, Literal["project", "studio"]], ...] = (
        (PROJECT, "project"),
        (STUDIO, "studio"),
    )
    for directory, source in directories:
        folder = project_file(root, directory)
        if not folder.is_dir():
            continue
        entries = sorted(folder.iterdir())
        if len(entries) > SKILL_CAPACITY:
            raise ManagementError("Skill library exceeds local capacity", 409)
        for entry in entries:
            name = entry.name if source == "project" else entry.stem
            candidate = entry / "SKILL.md" if source == "project" else entry
            if (source == "studio" and entry.suffix != ".md") or not candidate.is_file():
                continue
            try:
                validate_name(name)
                path = project_file(root, candidate.relative_to(root).as_posix())
            except ValueError:
                continue
            if name not in result:
                result[name] = (path, SkillSummary(name=name, source=source))
    return result


def read(root: Path, name: str) -> SkillEntry:
    entry = skill_paths(root).get(name)
    if entry is None:
        raise ManagementError("Skill not found", 404)
    path, summary = entry
    raw = bounded(path, 131072)
    text = raw.decode("utf-8-sig")
    reject_credentials(text, environment(root))
    return SkillEntry(**summary.model_dump(), text=text, revision=revision(raw))


def save(root: Path, edit: SkillEdit) -> SkillEntry:
    name = validate_name(edit.name)
    validate_text(edit.text)
    reject_credentials(f"{name}\n{edit.text}", environment(root))
    existing = skill_paths(root).get(name)
    if existing and existing[1].source == "project":
        raise ManagementError("Choose a different name for the Studio skill", 409)
    path = local_path(root, name)
    content = edit.text.encode("utf-8")
    if existing:
        raw = bounded(path, 131072)
        if edit.revision != revision(raw):
            raise ManagementError("Skill changed; reopen it before saving", 409)
        atomic_replace(path, content, raw)
    else:
        if edit.revision is not None:
            raise ManagementError("Skill changed; reopen it before saving", 409)
        if local_count(root) >= SKILL_CAPACITY:
            raise ManagementError("The Studio skill library is full", 409)
        apply_initialization({path: content})
    return read(root, name)
