"""Export portable Studio assets and validate a reviewed import plan."""

import json
import secrets
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

from runtime.definitions import project_file, toolset_names, validate_name
from runtime.environment import environment
from runtime.initializer import plan_initialization

from . import knowledge, skills
from .bundle_storage import BundleFile, BundleStorage, PendingBundle
from .collaboration import Collaborations, Session
from .conversations import now
from .lifecycle import DELETED_AGENTS
from .management import (
    ManagementError,
    config_content,
    instructions_content,
    reject_credentials,
    revision,
    snapshot,
)
from .models import (
    BUNDLE_MAX_BYTES,
    ROLE_CAPACITY,
    SKILL_CAPACITY,
    SKILL_TEXT_LIMIT,
    TEAM_CAPACITY,
    BundleApply,
    BundleKind,
    BundlePreview,
    BundleReceipt,
    BundleReview,
    BundleRow,
    BundleSelection,
    CollaborationAssignment,
    CollaborationCreate,
    KnowledgeContent,
    KnowledgeDocument,
    OrganizationCatalog,
    OrganizationRole,
    OrganizationTeam,
    PortableAgent,
    PortableKnowledge,
    PortableSkill,
    PortableTeam,
    WorkspaceBundle,
)
from .organizations import Organizations
from .service import ARCHIVED_AGENTS, agent_names
from .versions import DIRECTORY as VERSIONS_DIRECTORY
from .versions import AgentVersions
from .workflow import validate_handoffs, validate_layout


def unique(values: Iterable[str]) -> bool:
    items = list(values)
    return len(items) == len(set(items))


def assignment(role: CollaborationAssignment) -> CollaborationAssignment:
    return CollaborationAssignment(
        agent=role.agent, role=role.role, responsibility=role.responsibility
    )


def document(doc: KnowledgeDocument) -> KnowledgeContent:
    return KnowledgeContent(
        title=doc.title, source=doc.source, text=doc.text, collection_name=doc.collection_name
    )


class PreviewRows:
    def __init__(self, review: BundleReview):
        if not unique(entry.key for entry in review.resolutions):
            raise ManagementError("Use only one resolution for each bundle entry")
        self.resolutions = {entry.key: entry for entry in review.resolutions}
        self.rows: list[BundleRow] = []

    def target(self, key: str, default: str, reuse: bool | None = None) -> tuple[str, bool | None]:
        resolution = self.resolutions.pop(key, None)
        if resolution is None:
            return default.strip(), reuse
        if reuse is None and resolution.reuse:
            raise ManagementError("Only agent dependencies can be mapped to existing agents")
        return resolution.target.strip(), resolution.reuse if reuse is not None else None

    def add(
        self,
        key: str,
        kind: BundleKind,
        source: str,
        target: str,
        status: Literal["add", "reuse", "skip", "conflict"],
        detail: str,
        *,
        reuse: bool | None = None,
        editable: bool = True,
    ) -> None:
        self.rows.append(
            BundleRow(
                key=key,
                kind=kind,
                source=source,
                target=target,
                status=status,
                detail=detail,
                editable=editable,
                reuse=reuse,
            )
        )


class Bundles:
    def __init__(self, root: Path, organizations: Organizations, collaborations: Collaborations):
        self.root = root
        self.organizations = organizations
        self.collaborations = collaborations
        self.storage = BundleStorage(root, organizations, collaborations)

    def check_bundle(self, bundle: WorkspaceBundle) -> None:
        payload = bundle.model_dump_json()
        if len(payload.encode("utf-8")) > BUNDLE_MAX_BYTES:
            raise ManagementError("Bundle exceeds the 2 MiB size limit", 413)
        reject_credentials(payload, environment(self.root))
        if not any(
            (
                bundle.agents,
                bundle.knowledge,
                bundle.roles,
                bundle.teams,
                bundle.workflows,
                bundle.skills,
            )
        ):
            raise ManagementError("Select at least one asset for the bundle")
        for names in (
            (agent.name for agent in bundle.agents),
            (group.agent for group in bundle.knowledge),
            (role.role.casefold().strip() for role in bundle.roles),
            (skill.name for skill in bundle.skills),
        ):
            if not unique(names):
                raise ManagementError(
                    "Bundle contains duplicate agents, knowledge groups, roles or skills"
                )

    def export(self, selection: BundleSelection) -> WorkspaceBundle:
        if any(
            not unique(names)
            for names in (
                selection.agents,
                selection.knowledge,
                selection.roles,
                selection.teams,
                selection.workflows,
                selection.skills,
            )
        ):
            raise ManagementError("Select each export item only once")
        agents = []
        for name in selection.agents:
            AgentVersions(self.root).require_settled(name)
            editor, raw, _, _ = snapshot(self.root, name)
            if editor.instructions is None or raw.get("skill"):
                raise ManagementError(
                    "Export requires an agent with its own instructions and a registered toolset"
                )
            instructions_content(self.root, editor.instructions)
            agents.append(
                PortableAgent(
                    name=name,
                    toolset=editor.toolset,
                    tools=editor.tools,
                    settings=editor.settings,
                    instructions=editor.instructions,
                )
            )
        notes = []
        for name in selection.knowledge:
            docs = [document(doc) for doc in knowledge.collection(self.root, name).documents]
            if not docs:
                raise ManagementError(f"{validate_name(name)} has no knowledge documents to export")
            notes.append(PortableKnowledge(agent=name, documents=docs))
        catalog = self.organizations.get()
        roles = {role.id: role for role in catalog.roles}
        teams = {team.id: team for team in catalog.teams}
        selected_roles = dict.fromkeys(selection.roles)
        exported_teams = []
        for ident in selection.teams:
            team = teams.get(ident)
            if team is None:
                raise ManagementError("Selected team was removed; refresh the export list", 409)
            selected_roles.update(dict.fromkeys(team.role_ids))
            exported_teams.append(
                PortableTeam(
                    title=team.title,
                    objective=team.objective,
                    roles=[roles[role_id].role for role_id in team.role_ids],
                    handoffs=team.handoffs,
                    layout=team.layout,
                )
            )
        if not roles.keys() >= selected_roles.keys():
            raise ManagementError("Selected role was removed; refresh the export list", 409)
        workflows = []
        for ident in selection.workflows:
            session = self.collaborations.get(ident)
            workflows.append(
                CollaborationCreate(
                    title=session.title,
                    objective=session.objective,
                    assignments=[assignment(member) for member in session.members],
                    handoffs=session.handoffs,
                    layout=session.layout,
                )
            )
        portable_skills = []
        for name in selection.skills:
            entry = skills.read(self.root, name)
            if entry.source != "studio":
                raise ManagementError("Only local Studio skills can be exported")
            skills.validate_text(entry.text)
            if len(entry.text) > SKILL_TEXT_LIMIT:
                raise ManagementError("A selected skill exceeds the Studio editing limit")
            portable_skills.append(PortableSkill(name=entry.name, text=entry.text))
        result = WorkspaceBundle(
            version=1,
            agents=agents,
            knowledge=notes,
            roles=[assignment(roles[key]) for key in selected_roles],
            teams=exported_teams,
            workflows=workflows,
            skills=portable_skills,
        )
        self.check_bundle(result)
        return result

    def agent_files(self, item: PortableAgent, name: str) -> list[BundleFile]:
        if item.toolset not in toolset_names():
            raise ManagementError("This toolset is unavailable in the destination workspace")
        blocked = (
            f"{ARCHIVED_AGENTS}/{name}",
            f"{DELETED_AGENTS}/{name}",
            f".agent-state/{name}",
            f".agent-state/studio-knowledge/{name}.json",
            f".agent-state/studio-vectors/{name}.sqlite3",
            f"{VERSIONS_DIRECTORY}/{name}.sqlite3",
        )
        if any(project_file(self.root, path).exists() for path in blocked):
            raise ManagementError("Name is reserved by archived or retained local agent data", 409)
        instructions = instructions_content(self.root, item.instructions)
        plan = plan_initialization(
            name,
            root=self.root,
            purpose=f"Imported agent {name}; review before use.",
            toolset=item.toolset,
            tools=item.tools,
            overrides=item.settings.model_dump(),
        )
        config = project_file(self.root, f"runtime/agents/{name}/config.json")
        plan[config] = config_content(self.root, name, json.loads(plan[config]), item.settings)
        plan[project_file(self.root, f"runtime/agents/{name}/instructions.md")] = instructions
        return [
            BundleFile(path=path.relative_to(self.root).as_posix(), content=content.decode("utf-8"))
            for path, content in plan.items()
        ]

    def plan(self, request: BundleReview) -> tuple[BundlePreview, PendingBundle]:
        bundle = request.bundle
        self.check_bundle(bundle)
        reject_credentials(request.model_dump_json(), environment(self.root))
        rows = PreviewRows(request)
        existing = agent_names(self.root)
        import_agents = {item.name: item for item in bundle.agents}
        references = dict.fromkeys(
            [
                *import_agents,
                *(item.agent for item in bundle.knowledge),
                *(role.agent for role in bundle.roles),
                *(member.agent for workflow in bundle.workflows for member in workflow.assignments),
            ]
        )
        mapped: dict[str, str] = {}
        creating: set[str] = set()
        files: list[BundleFile] = []
        for source in references:
            validate_name(source)
            key = f"agent:{source}"
            target, reuse = rows.target(key, source, source not in import_agents)
            try:
                validate_name(target)
                if reuse:
                    if target not in existing:
                        raise ManagementError("Choose an existing destination agent")
                    AgentVersions(self.root).require_settled(target)
                    detail, status = "Use the existing destination agent", "reuse"
                else:
                    if target in existing or target in creating:
                        raise ManagementError("Choose a new name or reuse an existing agent")
                    item = import_agents.get(source)
                    if item is None:
                        raise ManagementError("This dependency needs an existing destination agent")
                    files.extend(self.agent_files(item, target))
                    creating.add(target)
                    detail, status = (
                        "Create a project agent with the bundled settings and instructions",
                        "add",
                    )
                mapped[source] = target
            except ManagementError as exc:
                detail, status = str(exc), "conflict"
            except (OSError, ValueError):
                detail, status = (
                    "Invalid name, unsupported toolset, or unavailable scaffold destination",
                    "conflict",
                )
            rows.add(key, "agent", source, target, status, detail, reuse=reuse)

        catalog = self.organizations.get()
        before_catalog = OrganizationCatalog(roles=list(catalog.roles), teams=list(catalog.teams))
        new_catalog = before_catalog.model_copy(deep=True)
        role_map: dict[str, str] = {}
        for index, role in enumerate(bundle.roles):
            key = f"role:{index}"
            target, _ = rows.target(key, role.role)
            try:
                self.organizations.validate_text(target, role.responsibility)
                if len(target) > 80:
                    raise ManagementError("Role names may contain at most 80 characters")
                if role.agent not in mapped:
                    raise ManagementError("Resolve the role’s agent dependency first")
                previous = next(
                    (r for r in new_catalog.roles if r.role.casefold() == target.casefold()), None
                )
                agent = mapped[role.agent]
                if previous:
                    if (
                        previous.agent != agent
                        or previous.responsibility != role.responsibility.strip()
                    ):
                        raise ManagementError("This role name is already used; enter a new name")
                    entry = previous
                    detail, status = "Reuse the matching role", "reuse"
                else:
                    if len(new_catalog.roles) >= ROLE_CAPACITY:
                        raise ManagementError("The destination role library is full")
                    entry = OrganizationRole(
                        id=secrets.token_hex(16),
                        agent=agent,
                        role=target,
                        responsibility=role.responsibility.strip(),
                    )
                    new_catalog.roles.append(entry)
                    detail, status = "Add a reusable role", "add"
                role_map[role.role.strip().casefold()] = entry.id
            except ManagementError as exc:
                detail, status = str(exc), "conflict"
            rows.add(key, "role", role.role, target, status, detail)

        for index, team in enumerate(bundle.teams):
            key = f"team:{index}"
            target, _ = rows.target(key, team.title)
            try:
                self.organizations.validate_text(target, team.objective)
                if target.casefold() in {entry.title.casefold() for entry in new_catalog.teams}:
                    raise ManagementError("This team title is already used; enter a new title")
                if len(new_catalog.teams) >= TEAM_CAPACITY:
                    raise ManagementError("The destination team library is full")
                role_names = [name.strip().casefold() for name in team.roles]
                if not set(role_names) <= role_map.keys():
                    raise ManagementError("Resolve the team’s role dependencies first")
                role_ids = [role_map[name] for name in role_names]
                if not unique(role_ids):
                    raise ManagementError("The team must use distinct destination roles")
                validate_handoffs(team.handoffs, len(role_ids))
                validate_layout(team.layout, len(role_ids))
                new_catalog.teams.append(
                    OrganizationTeam(
                        id=secrets.token_hex(16),
                        title=target,
                        objective=team.objective.strip(),
                        role_ids=role_ids,
                        handoffs=team.handoffs,
                        layout=team.layout,
                    )
                )
                detail, status = "Add a team with its handoffs and layout", "add"
            except ManagementError as exc:
                detail, status = str(exc), "conflict"
            rows.add(key, "team", team.title, target, status, detail)

        existing_workflows = self.collaborations.list()
        titles = {entry.title.casefold() for entry in existing_workflows.sessions}
        sessions: list[Session] = []
        for index, workflow in enumerate(bundle.workflows):
            key = f"workflow:{index}"
            target, _ = rows.target(key, workflow.title)
            try:
                if target.casefold() in titles:
                    raise ManagementError("This workflow title is already used; enter a new title")
                if len(existing_workflows.sessions) + len(sessions) >= existing_workflows.capacity:
                    raise ManagementError("The destination collaboration list is full")
                if any(member.agent not in mapped for member in workflow.assignments):
                    raise ManagementError("Resolve the workflow’s agent dependencies first")
                sessions.append(
                    self.collaborations.build_session(
                        workflow.model_copy(
                            update={
                                "title": target,
                                "assignments": [
                                    member.model_copy(update={"agent": mapped[member.agent]})
                                    for member in workflow.assignments
                                ],
                            }
                        )
                    )
                )
                titles.add(target.casefold())
                detail, status = "Create a new collaboration with no contributions", "add"
            except ManagementError as exc:
                detail, status = str(exc), "conflict"
            rows.add(key, "workflow", workflow.title, target, status, detail)

        knowledge_checks: list[bytes] = []
        groups: dict[str, list[KnowledgeContent]] = {}
        for group in bundle.knowledge:
            if group.agent not in mapped:
                rows.add(
                    f"knowledge:source:{group.agent}",
                    "knowledge",
                    group.agent,
                    group.agent,
                    "conflict",
                    "Resolve the knowledge owner first",
                    editable=False,
                )
            else:
                groups.setdefault(mapped[group.agent], []).extend(group.documents)
        for target, docs in groups.items():
            try:
                file, detail, fingerprint = self.plan_knowledge(target, docs, target in creating)
                knowledge_checks.append(fingerprint.encode())
                status = "skip" if file is None else "add"
                if file:
                    files.append(file)
            except ManagementError as exc:
                detail, status = str(exc), "conflict"
            rows.add(
                f"knowledge:target:{target}",
                "knowledge",
                target,
                target,
                status,
                detail,
                editable=False,
            )

        files.extend(self.plan_skills(bundle.skills, rows))
        if rows.resolutions:
            raise ManagementError("A resolution does not refer to an entry in this bundle")
        added = sum(row.status == "add" for row in rows.rows)
        binding = revision(
            bundle.model_dump_json().encode(),
            *(entry.model_dump_json().encode() for entry in request.resolutions),
            (catalog.revision or "").encode(),
            existing_workflows.model_dump_json().encode(),
            *(row.model_dump_json().encode() for row in rows.rows),
            *knowledge_checks,
        )
        ready = added > 0 and all(row.status != "conflict" for row in rows.rows)
        return BundlePreview(revision=binding, rows=rows.rows, ready=ready), PendingBundle(
            receipt=BundleReceipt(revision=binding, entries=added),
            files=files,
            sessions=sessions,
            catalog=new_catalog if new_catalog != before_catalog else None,
            catalog_revision=catalog.revision,
            reused_agents=sorted(set(mapped.values()) - creating),
        )

    def plan_skills(self, entries: list[PortableSkill], rows: PreviewRows) -> list[BundleFile]:
        if not entries:
            return []
        existing = skills.skill_paths(self.root)
        occupied = skills.local_count(self.root)
        files: list[BundleFile] = []
        destinations: set[str] = set()
        for entry in entries:
            key = f"skill:{entry.name}"
            target, _ = rows.target(key, entry.name)
            try:
                validate_name(entry.name)
                path = skills.local_path(self.root, target)
                skills.validate_text(entry.text)
                previous = existing.get(target)
                if target in destinations:
                    raise ManagementError("Choose a distinct destination for each skill")
                if previous:
                    if (
                        previous[1].source != "studio"
                        or skills.read(self.root, target).text != entry.text
                    ):
                        raise ManagementError("This skill name is already used; enter a new name")
                    detail, status = "An identical local skill already exists", "skip"
                else:
                    if path.exists():
                        raise ManagementError(
                            "This skill destination is reserved; enter a new name"
                        )
                    if occupied + len(files) >= SKILL_CAPACITY:
                        raise ManagementError("The destination skill library is full")
                    files.append(
                        BundleFile(path=path.relative_to(self.root).as_posix(), content=entry.text)
                    )
                    detail, status = "Add an editable local skill", "add"
                destinations.add(target)
            except ManagementError as exc:
                detail, status = str(exc), "conflict"
            except (OSError, ValueError):
                detail, status = "Invalid name or unavailable skill destination", "conflict"
            rows.add(key, "skill", entry.name, target, status, detail)
        return files

    def plan_knowledge(
        self, target: str, docs: list[KnowledgeContent], create: bool
    ) -> tuple[BundleFile | None, str, str]:
        path = project_file(self.root, f".agent-state/studio-knowledge/{target}.json")
        raw, existing = None, []
        if not create:
            _, raw, group = knowledge.load(self.root, target)
            existing = list(group.documents)
        original_count = len(existing)
        fingerprint = revision(raw or b"")
        names = knowledge.collection_names(existing)
        seen = {document(item).model_dump_json() for item in existing}
        for item in docs:
            if not all(
                value.strip() and "\0" not in value
                for value in (item.title, item.source, item.text)
            ):
                raise ManagementError("Knowledge documents need a title, source and nonempty text")
            values = item.model_dump()
            values.update(
                title=item.title.strip(), source=item.source.strip(), text=item.text.strip()
            )
            if item.collection_name:
                values["collection_name"] = names.setdefault(
                    item.collection_name.casefold(), item.collection_name
                )
            normalized = KnowledgeContent.model_validate(values)
            key = normalized.model_dump_json()
            if key not in seen:
                existing.append(
                    KnowledgeDocument(**values, id=secrets.token_hex(16), updated_at=now())
                )
                seen.add(key)
        added = len(existing) - original_count
        if not added:
            return None, "Identical knowledge documents already exist", fingerprint
        content = knowledge.serialized(existing).decode()
        return (
            BundleFile(
                path=path.relative_to(self.root).as_posix(),
                content=content,
                before=fingerprint if raw is not None else None,
            ),
            f"Add {added} document(s); skip identical notes",
            fingerprint,
        )

    def apply(self, request: BundleApply) -> BundleReceipt:
        if self.storage.pending():
            raise ManagementError("Finish the pending import before starting another", 409)
        review, plan = self.plan(request)
        if request.revision != review.revision or not review.ready:
            raise ManagementError("Workspace or import choices changed; review a new preview", 409)
        return self.storage.start(plan)
