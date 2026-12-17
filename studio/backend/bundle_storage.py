"""Recoverable application of reviewed workspace bundle writes."""

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from pydantic import BaseModel, Field

from runtime.definitions import project_file
from runtime.environment import environment
from runtime.initializer import apply_initialization
from runtime.storage import SQLiteStore

from . import skills
from .collaboration import CAPACITY, PREFIX, Collaborations, Session
from .history import NO_EXPIRY
from .management import ManagementError, atomic_replace, bounded, reject_credentials, revision
from .models import SKILL_CAPACITY, SKILL_TEXT_LIMIT, BundleReceipt, OrganizationCatalog
from .organizations import Organizations
from .service import agent_names

PATH = ".agent-state/studio-bundles.sqlite3"
KEY = "pending-import:v1"
NAME = r"[a-z0-9]+(?:-[a-z0-9]+)*"
FILE_PATTERN = (
    rf"^(runtime/agents/{NAME}/(definition\.json|config\.json|instructions\.md|README\.md)"
    rf"|knowledge/projects/{NAME}\.md|\.agent-state/studio-knowledge/{NAME}\.json"
    rf"|\.agent-state/studio-skills/{NAME}\.md)$"
)


class BundleFile(BaseModel):
    path: str = Field(pattern=FILE_PATTERN)
    content: str = Field(max_length=131072)
    before: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class PendingBundle(BaseModel):
    receipt: BundleReceipt
    files: list[BundleFile] = Field(max_length=96 + SKILL_CAPACITY)
    catalog: OrganizationCatalog | None = None
    catalog_revision: str | None = None
    sessions: list[Session] = Field(max_length=32)
    reused_agents: list[str] = Field(max_length=240)


class BundleStorage:
    def __init__(self, root: Path, organizations: Organizations, collaborations: Collaborations):
        self.root = root
        self.organizations = organizations
        self.collaborations = collaborations

    @contextmanager
    def store(self, create: bool = False) -> Iterator[SQLiteStore | None]:
        path = project_file(self.root, PATH)
        if not path.exists() and not create:
            yield None
            return
        if path.exists() and not path.is_file():
            raise ManagementError("Invalid workspace bundle storage", 409)
        db = SQLiteStore(path)
        try:
            yield db
        finally:
            db.close()

    def pending(self) -> BundleReceipt | None:
        with self.store() as db:
            row = db.get(KEY) if db else None
        return PendingBundle.model_validate(row[1]).receipt if row else None

    def start(self, plan: PendingBundle) -> BundleReceipt:
        with self.store(create=True) as db:
            assert db is not None
            if db.get(KEY):
                raise ManagementError("Finish the pending import before starting another", 409)
            db.put(KEY, plan.model_dump(mode="json"), 0, NO_EXPIRY)
        return self.resume(plan.receipt.revision)

    def resume(self, expected: str) -> BundleReceipt:
        with self.store() as db:
            row = db.get(KEY) if db else None
            if db is None or row is None:
                raise ManagementError("No workspace import is pending", 409)
            token, payload = row
            plan = PendingBundle.model_validate(payload)
            if plan.receipt.revision != expected:
                raise ManagementError("The pending import changed; refresh before continuing", 409)
            self.apply(plan)
            db.delete(KEY, token)
            return plan.receipt

    def discard(self, expected: str) -> BundleReceipt:
        """Forget the journal only; entries already written stay in the workspace."""
        with self.store() as db:
            row = db.get(KEY) if db else None
            if db is None or row is None:
                raise ManagementError("No workspace import is pending", 409)
            token, payload = row
            receipt = PendingBundle.model_validate(payload).receipt
            if receipt.revision != expected:
                raise ManagementError("The pending import changed; refresh before continuing", 409)
            db.delete(KEY, token)
            return receipt

    def apply(self, plan: PendingBundle) -> None:
        env = environment(self.root)
        if plan.reused_agents and not set(plan.reused_agents) <= agent_names(self.root).keys():
            raise ManagementError("A destination agent is missing; resolve it before resuming", 409)
        new: dict[Path, bytes] = {}
        replacements: list[tuple[Path, bytes, bytes]] = []
        skill_entries = [
            entry for entry in plan.files if entry.path.startswith(f"{skills.STUDIO}/")
        ]
        if skill_entries:
            self.check_skills(skill_entries)
        for entry in plan.files:
            reject_credentials(entry.content, env)
            path = project_file(self.root, entry.path)
            target = entry.content.encode("utf-8")
            before = bounded(path, 131072) if path.exists() else None
            if before == target:
                continue
            if before is None and entry.before is None:
                new[path] = target
            elif before is not None and revision(before) == entry.before:
                replacements.append((path, target, before))
            else:
                raise ManagementError(
                    f"{entry.path} changed since the import was reviewed. "
                    "Restore that file, or discard the pending import",
                    409,
                )

        save_catalog = False
        if plan.catalog is not None:
            self.organizations.validate(plan.catalog)
            with self.organizations.store() as organization_db:
                actual_revision, current = self.organizations.load(organization_db)
            if current != plan.catalog:
                if actual_revision != plan.catalog_revision:
                    raise ManagementError("Organizations changed during the pending import", 409)
                save_catalog = True

        with self.collaborations.store() as collaboration_db:
            pending = []
            for session in plan.sessions:
                self.collaborations.validate(session)
                key = self.collaborations.key(session.id)
                actual = collaboration_db.get(key) if collaboration_db else None
                if actual is None:
                    pending.append(session)
                elif Session.model_validate(actual[1]) != session:
                    raise ManagementError(
                        "An imported workflow changed during the pending import", 409
                    )
            keys = collaboration_db.keys(PREFIX) if collaboration_db else []
            if len(keys) + len(pending) > CAPACITY:
                raise ManagementError(
                    "Collaboration capacity reached during the pending import", 409
                )
            if pending:
                occupied = {
                    entry.title.casefold()
                    for entry in self.collaborations.list().sessions
                    if entry.id not in {session.id for session in plan.sessions}
                }
                if any(session.title.casefold() in occupied for session in pending):
                    raise ManagementError(
                        "A workflow title was taken during the pending import", 409
                    )

        apply_initialization(new)
        for path, target, before in replacements:
            atomic_replace(path, target, before)
        if save_catalog and plan.catalog is not None:
            self.organizations.save(plan.catalog, plan.catalog_revision)
        if pending:
            with self.collaborations.store(create=True) as collaboration_db:
                assert collaboration_db is not None
                for session in pending:
                    collaboration_db.put(
                        self.collaborations.key(session.id),
                        session.model_dump(mode="json"),
                        0,
                        NO_EXPIRY,
                    )

    def check_skills(self, entries: list[BundleFile]) -> None:
        existing = skills.skill_paths(self.root)
        missing = 0
        for entry in entries:
            name = Path(entry.path).stem
            path = skills.local_path(self.root, name)
            skills.validate_text(entry.content)
            if len(entry.content) > SKILL_TEXT_LIMIT or entry.before is not None:
                raise ManagementError("Invalid pending skill entry", 409)
            current = existing.get(name)
            if (current and current[1].source == "project") or (path.exists() and not current):
                raise ManagementError("A skill destination is now reserved", 409)
            if not path.exists():
                missing += 1
        if skills.local_count(self.root) + missing > SKILL_CAPACITY:
            raise ManagementError("Skill capacity reached during the pending import", 409)
