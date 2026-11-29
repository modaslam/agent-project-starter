"""Local reusable roles and teams. A catalog revision covers all references."""

import secrets
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, TypeVar

from runtime.definitions import project_file, validate_name
from runtime.environment import environment
from runtime.storage import SQLiteStore, StateError

from .history import NO_EXPIRY
from .management import ManagementError, reject_credentials
from .models import (
    ROLE_CAPACITY,
    TEAM_CAPACITY,
    OrganizationCatalog,
    OrganizationDelete,
    OrganizationIndex,
    OrganizationRole,
    OrganizationRoleEdit,
    OrganizationTeam,
    OrganizationTeamEdit,
)
from .service import agent_names
from .workflow import validate_handoffs, validate_layout

PATH = ".agent-state/studio-organizations.sqlite3"
KEY = "organizations:v1"
Entry = TypeVar("Entry", OrganizationRole, OrganizationTeam)


def upsert(entries: list[Entry], entry: Entry, ident: str | None, capacity: int) -> None:
    if ident is None:
        if len(entries) >= capacity:
            raise ManagementError("Catalog capacity reached", 409)
        entries.append(entry)
        return
    for position, previous in enumerate(entries):
        if previous.id == ident:
            entries[position] = entry
            return
    raise ManagementError("Catalog entry not found", 404)


class Organizations:
    def __init__(self, root: Path):
        self.root = root

    @contextmanager
    def store(self, *, create: bool = False) -> Iterator[SQLiteStore | None]:
        path = project_file(self.root, PATH)
        if not path.exists() and not create:
            yield None
            return
        if path.exists() and not path.is_file():
            raise ManagementError("Invalid local organizations database", 409)
        db = SQLiteStore(path)
        try:
            yield db
        finally:
            db.close()

    def validate(self, catalog: OrganizationCatalog) -> None:
        env = environment(self.root)
        roles = {role.id for role in catalog.roles}
        team_ids = {team.id for team in catalog.teams}
        names = {role.role.casefold() for role in catalog.roles}
        titles = {team.title.casefold() for team in catalog.teams}
        if len(roles) != len(catalog.roles) or len(team_ids) != len(catalog.teams):
            raise ManagementError("Duplicate catalog IDs", 409)
        if len(names) != len(roles) or len(titles) != len(team_ids):
            raise ManagementError("Use unique role names and unique team titles", 409)
        for role in catalog.roles:
            validate_name(role.agent)
            self.validate_text(role.role, role.responsibility)
            for value in (role.agent, role.role, role.responsibility):
                reject_credentials(value, env)
        for team in catalog.teams:
            self.validate_text(team.title, team.objective)
            for value in (team.title, team.objective):
                reject_credentials(value, env)
            if len(set(team.role_ids)) != len(team.role_ids) or not roles.issuperset(team.role_ids):
                raise ManagementError("Select distinct roles from the role library")
            validate_handoffs(team.handoffs, len(team.role_ids))
            validate_layout(team.layout, len(team.role_ids))

    @staticmethod
    def validate_text(name: str, description: str) -> None:
        if not name.strip() or not description.strip():
            raise ManagementError("Enter a name and description")
        if any(ord(char) < 32 for char in name) or "\0" in description:
            raise ManagementError("Enter a single-line name and valid description")
        name.encode("utf-8")
        description.encode("utf-8")

    def load(self, db: SQLiteStore | None) -> tuple[str | None, OrganizationCatalog]:
        row = db.get(KEY) if db else None
        if row is None:
            return None, OrganizationCatalog()
        revision, raw = row
        catalog = OrganizationCatalog.model_validate(raw)
        self.validate(catalog)
        return revision, catalog

    @staticmethod
    def index(revision: str | None, catalog: OrganizationCatalog) -> OrganizationIndex:
        return OrganizationIndex(
            revision=revision,
            roles=catalog.roles,
            teams=catalog.teams,
            role_capacity=ROLE_CAPACITY,
            team_capacity=TEAM_CAPACITY,
        )

    def get(self) -> OrganizationIndex:
        with self.store() as db:
            return self.index(*self.load(db))

    def change(
        self, request: OrganizationRoleEdit | OrganizationTeamEdit | OrganizationDelete
    ) -> OrganizationIndex:
        with self.store() as db:
            revision, catalog = self.load(db)
        if request.revision != revision:
            raise ManagementError("Organizations changed; refresh before saving", 409)
        if isinstance(request, OrganizationRoleEdit):
            role = request.role
            if role.agent not in agent_names(self.root):
                raise ManagementError("Select a registered agent", 404)
            entry = OrganizationRole(
                id=request.id or secrets.token_hex(16),
                agent=role.agent,
                role=role.role.strip(),
                responsibility=role.responsibility.strip(),
            )
            upsert(catalog.roles, entry, request.id, ROLE_CAPACITY)
        elif isinstance(request, OrganizationTeamEdit):
            team = request.team
            layout = team.layout
            if request.id and "layout" not in team.model_fields_set:
                previous = next((item for item in catalog.teams if item.id == request.id), None)
                if previous and previous.layout:
                    count = len(team.role_ids)
                    positions = (previous.layout + [None] * count)[:count]
                    layout = positions if any(positions) else None
            entry_team = OrganizationTeam(
                id=request.id or secrets.token_hex(16),
                title=team.title.strip(),
                objective=team.objective.strip(),
                role_ids=team.role_ids,
                handoffs=team.handoffs,
                layout=layout,
            )
            upsert(catalog.teams, entry_team, request.id, TEAM_CAPACITY)
        else:
            self.remove(catalog, request)
        self.validate(catalog)
        updated = self.save(catalog, revision)
        return self.index(updated, catalog)

    def save(self, catalog: OrganizationCatalog, revision: str | None) -> str:
        with self.store(create=True) as db:
            assert db is not None
            try:
                updated = db.put(KEY, catalog.model_dump(mode="json"), revision or 0, NO_EXPIRY)
            except StateError:
                raise ManagementError("Organizations changed; refresh before saving", 409) from None
        return updated

    @staticmethod
    def remove(catalog: OrganizationCatalog, request: OrganizationDelete) -> None:
        if request.kind == "role":
            role = next((item for item in catalog.roles if item.id == request.id), None)
            if role is None:
                raise ManagementError("Role not found", 404)
            if request.confirmation != role.role:
                raise ManagementError("Enter the exact role name to delete it", 409)
            if any(role.id in team.role_ids for team in catalog.teams):
                raise ManagementError("Remove this role from its teams before deleting it", 409)
            catalog.roles.remove(role)
        else:
            team = next((item for item in catalog.teams if item.id == request.id), None)
            if team is None:
                raise ManagementError("Team not found", 404)
            if request.confirmation != team.title:
                raise ManagementError("Enter the exact team title to delete it", 409)
            catalog.teams.remove(team)
