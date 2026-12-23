"""Versioned, explicitly projected browser contracts."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, model_validator

from runtime.ollama import LOCAL_MODEL_NAME

AgentProvider = Literal["demo", "openai", "claude", "ollama"]


class AgentSummary(BaseModel):
    name: str
    version: str | None = None
    source: Literal["builtin", "project"]
    config_status: Literal["default", "configured", "invalid"]
    provider: AgentProvider | None = None
    model: str | None = None
    tool_count: int | None = None
    storage: Literal["none", "memory", "sqlite"] | None = None
    config_file: str | None = None


class Workspace(BaseModel):
    name: str
    api_version: Literal["v1"] = "v1"
    mode: Literal["local-workspace"] = "local-workspace"
    agents: list[AgentSummary]
    archived_agents: list[str]
    environment_status: Literal["ready", "invalid"]


class ReadinessCheck(BaseModel):
    id: str
    code: str
    status: Literal["PASS", "WARN", "FAIL"]
    detail: str


class Readiness(BaseModel):
    agent: AgentSummary
    status: Literal["READY", "NOT_READY"]
    network_checked: Literal[False] = False
    write_probe: Literal[False] = False
    checks: list[ReadinessCheck]
    notes: list[str]
    checked_at: str
    duration_ms: float


class Health(BaseModel):
    status: Literal["OK"] = "OK"
    api_version: Literal["v1"] = "v1"


class Session(BaseModel):
    token: str


class ProviderStatus(BaseModel):
    provider: Literal["demo", "openai", "claude"]
    source: Literal["not_required", "missing", "dotenv", "exported"]
    configured: bool
    saved_locally: bool
    use_project_key: bool = False


class Providers(BaseModel):
    revision: str
    providers: list[ProviderStatus]


class ModelCatalog(BaseModel):
    provider: Literal["openai", "claude"]
    status: Literal["missing_key", "not_loaded", "ready", "stale", "error"]
    models: list[str]
    fetched_at: str | None
    truncated: bool
    error_code: str | None


class ModelDiscovery(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    # Explicit consent to a metadata-only request to the selected provider.
    discover: Literal[True]


class LocalModels(BaseModel):
    models: list[str]
    truncated: bool


class LocalModelReadiness(BaseModel):
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")


class LocalModelRun(LocalModelReadiness):
    model_config = ConfigDict(extra="forbid", strict=True)
    model: str = Field(max_length=128, pattern=LOCAL_MODEL_NAME)
    prompt: str = Field(min_length=1, max_length=8192)


class LocalModelAnswer(BaseModel):
    response: str
    metrics_saved: bool = True


class CredentialEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    credential: SecretStr | None = Field(max_length=4096)
    use_environment: bool = False


KnowledgeCollectionName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]


class KnowledgeContent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    title: str = Field(min_length=1, max_length=120)
    source: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=1, max_length=12000)
    collection_name: KnowledgeCollectionName | None = None


class KnowledgeDocument(KnowledgeContent):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    updated_at: str


class KnowledgeCollection(BaseModel):
    revision: str
    documents: list[KnowledgeDocument]


PDF_MAX_BYTES = 2 * 1024 * 1024
PDF_MAX_BASE64 = 4 * ((PDF_MAX_BYTES + 2) // 3)
PDF_MAX_PAGES = 40


class KnowledgePdfImport(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    content: str = Field(min_length=8, max_length=PDF_MAX_BASE64)


class KnowledgePdfPage(BaseModel):
    page: int = Field(ge=1, le=PDF_MAX_PAGES)
    text: str = Field(min_length=1, max_length=12000)


class KnowledgePdfPreview(BaseModel):
    page_count: int = Field(ge=1, le=PDF_MAX_PAGES)
    pages: list[KnowledgePdfPage] = Field(min_length=1, max_length=PDF_MAX_PAGES)


class KnowledgeEdit(KnowledgeContent):
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")


class KnowledgeRemove(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    id: str = Field(pattern=r"^[a-f0-9]{32}$")


class KnowledgeSearch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: str = Field(min_length=1, max_length=500)
    collection_name: KnowledgeCollectionName | None = None
    limit: int | None = Field(default=None, ge=1, le=8)


class KnowledgeHit(BaseModel):
    id: str
    title: str
    source: str
    excerpt: str
    matched_terms: int
    collection_name: KnowledgeCollectionName | None = None


class KnowledgeResults(BaseModel):
    hits: list[KnowledgeHit]


class RetrievalSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    default_mode: Literal["lexical", "semantic", "hybrid"] = "lexical"
    limit: int = Field(default=8, ge=1, le=8)
    semantic_weight: int = Field(default=70, ge=0, le=100)


class RetrievalPreferences(BaseModel):
    revision: str | None = Field(pattern=r"^[a-f0-9]{32}$")
    settings: RetrievalSettings


class RetrievalPreferencesEdit(RetrievalPreferences):
    model_config = ConfigDict(extra="forbid", strict=True)


class ChunkingSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    size: int = Field(default=1000, ge=400, le=2000)
    overlap: int = Field(default=200, ge=0, le=400)

    @model_validator(mode="after")
    def validate_stride(self) -> "ChunkingSettings":
        if self.size - self.overlap < 400:
            raise ValueError("Chunk size minus overlap must be at least 400 characters")
        return self


class KnowledgeIndex(BaseModel):
    status: Literal["missing", "ready", "stale", "invalid"]
    revision: str
    indexed_revision: str | None
    indexed_at: str | None
    document_count: int
    chunk_count: int
    dimensions: int
    algorithm: str
    collections: list[str] = Field(default_factory=list)
    chunking: ChunkingSettings = Field(default_factory=ChunkingSettings)
    retrieval_preferences: RetrievalPreferences = Field(
        default_factory=lambda: RetrievalPreferences(revision=None, settings=RetrievalSettings())
    )


class KnowledgeIndexChange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    action: Literal["rebuild", "clear"]
    chunking: ChunkingSettings | None = None
    preview_token: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class KnowledgeChunkPreview(BaseModel):
    id: str
    title: str
    source: str
    offset: int
    text: str


class KnowledgeIndexPreview(BaseModel):
    revision: str
    chunking: ChunkingSettings
    preview_token: str
    chunks: list[KnowledgeChunkPreview]


class KnowledgeRetrieval(KnowledgeSearch):
    mode: Literal["semantic", "hybrid"]
    semantic_weight: int | None = Field(default=None, ge=0, le=100)


class RetrievalHit(KnowledgeHit):
    score: float
    similarity: float
    offset: int


class RetrievalResults(BaseModel):
    hits: list[RetrievalHit]


class EvaluationCase(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=128)
    prompt: str = Field(min_length=1, max_length=12000)
    criteria: list[str] = Field(min_length=1, max_length=32)
    critical: bool


class EvaluationSuite(BaseModel):
    revision: str
    cases: list[EvaluationCase]


class EvaluationScore(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    criterion_index: int = Field(ge=0, le=31)
    status: Literal["pass", "fail", "not-run"]
    evidence: str | None = Field(max_length=4000)


class EvaluationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    suite_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    case_id: str = Field(min_length=1, max_length=128)
    subject: str = Field(min_length=1, max_length=200)
    reviewer: str = Field(min_length=1, max_length=120)
    answer: str = Field(min_length=1, max_length=12000)
    scores: list[EvaluationScore] = Field(min_length=1, max_length=32)


class CostBasis(BaseModel):
    """Saved rate and fixed input size; enough to price the worst case of one request."""

    input_per_million: float = Field(ge=0, allow_inf_nan=False)
    output_per_million: float = Field(ge=0, allow_inf_nan=False)
    request_tokens: int = Field(ge=0)
    message_tokens: int = Field(ge=0)


class EvaluationJudgePlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    case_id: str = Field(min_length=1, max_length=128)
    provider: Literal["openai", "claude"]
    model: str = Field(min_length=1, max_length=128)


class EvaluationJudgePlan(BaseModel):
    cost: CostBasis | None
    max_output_tokens: int


class EvaluationJudgeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    suite_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    case_id: str = Field(min_length=1, max_length=128)
    subject: str = Field(min_length=1, max_length=200)
    answer: str = Field(min_length=1, max_length=12000)
    provider: Literal["demo", "openai", "claude"]
    model: str | None = Field(default=None, max_length=128)
    approve_paid: bool = False
    # The cost basis shown when the user approved; None when the model has no saved price.
    approved_cost: CostBasis | None = None


class JudgeCriterion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    criterion_index: int = Field(ge=0, le=31)
    score: float | None = Field(ge=0, le=1, allow_inf_nan=False)
    rationale: str = Field(min_length=1, max_length=2000)


class JudgeAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    provider: Literal["demo", "openai", "claude"]
    model: str | None
    rubric_id: str
    rubric_version: str
    pass_threshold: float = Field(ge=0, le=1)
    results: list[JudgeCriterion] = Field(min_length=1, max_length=32)
    elapsed_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)


class EvaluationReview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    created_at: str
    case: EvaluationCase
    suite_revision: str
    subject: str
    reviewer: str
    answer: str
    scores: list[EvaluationScore]
    status: Literal["pass", "fail", "not-run", "incomplete"]
    judge: JudgeAssessment | None = None


class EvaluationSummary(BaseModel):
    id: str
    created_at: str
    case_id: str
    subject: str
    reviewer: str
    status: Literal["pass", "fail", "not-run", "incomplete"]
    passed: int
    failed: int
    not_run: int
    automated: bool = False


class EvaluationHistory(BaseModel):
    reviews: list[EvaluationSummary]


class PlaygroundPlan(BaseModel):
    response_format: Literal["markdown", "structured", "openui"] = "markdown"
    agent: str
    provider: AgentProvider
    model: str | None
    ready: bool
    revision: str
    max_output_tokens: int
    max_context_bytes: int
    deadline_seconds: float
    request_timeout_seconds: float
    cost: CostBasis | None = None


class PlaygroundStart(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    agent: str = Field(min_length=1, max_length=64)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    prompt: str = Field(min_length=1, max_length=16384)
    approve_paid: bool
    stream: bool = False


class PlaygroundCancel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    run_id: str = Field(pattern=r"^[a-f0-9]{32}$")


class PlaygroundEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    stage: Literal["accepted", "model_started", "model_finished", "cancel_requested", "finished"]
    elapsed_ms: float = Field(ge=0, allow_inf_nan=False)


class PlaygroundRun(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    run_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    agent: str = Field(min_length=1, max_length=64)
    provider: AgentProvider
    model: str | None = Field(max_length=128)
    status: Literal["RUNNING", "CANCELLING", "CANCELLED", "COMPLETED", "FAILED"]
    outcome: str | None = Field(default=None, max_length=128)
    response: str | None = Field(default=None, max_length=131072)
    response_format: Literal["markdown", "structured", "openui"] = "markdown"
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    elapsed_ms: float = Field(default=0, ge=0, allow_inf_nan=False)
    history_saved: bool = False
    events: list[PlaygroundEvent] = Field(max_length=16)


class PlaygroundState(BaseModel):
    run: PlaygroundRun | None


class RunRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    saved_at: str = Field(max_length=40)
    prompt: str = Field(max_length=16384)
    run: PlaygroundRun


class ConversationSummary(BaseModel):
    id: str
    agent: str
    title: str
    created_at: str
    updated_at: str
    archived: bool
    run_count: int


class ConversationThread(ConversationSummary):
    revision: str
    runs: list[RunRecord]


class ConversationIndex(BaseModel):
    threads: list[ConversationSummary]
    capacity: int
    run_capacity: int


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    agent: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=120)
    run_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")


class ConversationChange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["append", "rename", "archive", "restore", "delete"]
    revision: str = Field(pattern=r"^[a-f0-9]{32}$")
    run_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    title: str | None = Field(default=None, max_length=120)
    confirmation: str | None = Field(default=None, max_length=120)


class ConversationChanged(BaseModel):
    thread: ConversationThread | None


class ConversationSend(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{32}$")
    plan_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    prompt: str = Field(min_length=1, max_length=16384)
    approve_paid: bool
    stream: bool = False


class CollaborationAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    agent: str = Field(min_length=1, max_length=64)
    role: str = Field(min_length=1, max_length=80)
    responsibility: str = Field(min_length=1, max_length=2000)


class WorkflowEdge(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source: int = Field(ge=0, le=3)
    target: int = Field(ge=0, le=3)


class WorkflowPosition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    x: int = Field(ge=0, le=704)
    y: int = Field(ge=0, le=416)


class CollaborationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    title: str = Field(min_length=1, max_length=120)
    objective: str = Field(min_length=1, max_length=4000)
    assignments: list[CollaborationAssignment] = Field(min_length=2, max_length=4)
    handoffs: list[WorkflowEdge] | None = Field(default=None, max_length=6)
    layout: list[WorkflowPosition | None] | None = Field(default=None, max_length=4)


class OrganizationRole(CollaborationAssignment):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")


class TeamConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    title: str = Field(min_length=1, max_length=120)
    objective: str = Field(min_length=1, max_length=4000)
    role_ids: list[str] = Field(min_length=2, max_length=4)
    handoffs: list[WorkflowEdge] = Field(default_factory=list, max_length=6)
    layout: list[WorkflowPosition | None] | None = Field(default=None, max_length=4)


class OrganizationTeam(TeamConfiguration):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")


ROLE_CAPACITY = 64
TEAM_CAPACITY = 32


class OrganizationCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    roles: list[OrganizationRole] = Field(default_factory=list, max_length=ROLE_CAPACITY)
    teams: list[OrganizationTeam] = Field(default_factory=list, max_length=TEAM_CAPACITY)


class OrganizationIndex(OrganizationCatalog):
    roles: list[OrganizationRole] = Field(max_length=ROLE_CAPACITY)
    teams: list[OrganizationTeam] = Field(max_length=TEAM_CAPACITY)
    revision: str | None
    role_capacity: int
    team_capacity: int


class OrganizationEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str | None = Field(pattern=r"^[a-f0-9]{32}$")
    id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")


class OrganizationRoleEdit(OrganizationEdit):
    role: CollaborationAssignment


class OrganizationTeamEdit(OrganizationEdit):
    team: TeamConfiguration


class OrganizationDelete(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{32}$")
    kind: Literal["role", "team"]
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    confirmation: str = Field(max_length=120)


class CollaborationMember(CollaborationAssignment):
    record: RunRecord | None = None


class CollaborationSummary(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    role_count: int
    attempted_count: int
    completed_count: int


class CollaborationDetail(CollaborationSummary):
    objective: str
    members: list[CollaborationMember]
    revision: str
    handoffs: list[WorkflowEdge] | None = Field(default=None, max_length=6)
    layout: list[WorkflowPosition | None] | None = Field(default=None, max_length=4)


class CollaborationIndex(BaseModel):
    sessions: list[CollaborationSummary]
    capacity: int


class CollaborationRun(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{32}$")
    plan_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    member: int = Field(ge=0, le=3)
    prompt: str = Field(min_length=1, max_length=16384)
    approve_paid: bool
    stream: bool = False


class LiveProgress(BaseModel):
    run_id: str
    surface: Literal["conversation", "collaboration"]
    owner: str
    member: int | None = None
    status: Literal["RUNNING", "CANCELLING"]
    response: str = ""
    elapsed_ms: float = 0


class LiveState(BaseModel):
    active: LiveProgress | None


class CollaborationDelete(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{32}$")
    confirmation: str = Field(max_length=120)


class RunSummary(BaseModel):
    run_id: str
    saved_at: str
    agent: str
    provider: AgentProvider
    model: str | None
    status: Literal["COMPLETED", "FAILED", "CANCELLED"]
    elapsed_ms: float
    input_tokens: int | None
    output_tokens: int | None


class RunHistory(BaseModel):
    runs: list[RunSummary]
    retention_days: int
    capacity: int
    archived_runs: list[RunSummary]
    auto_archive: bool
    archive_capacity: int


AnalyticsSource = Literal[
    "playground", "archive", "conversation", "collaboration", "local-test", "evaluation"
]


class AnalyticsRun(BaseModel):
    source: AnalyticsSource
    saved_at: str
    agent: str | None = None
    provider: AgentProvider
    model: str | None
    status: Literal["COMPLETED", "FAILED", "CANCELLED"]
    elapsed_ms: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    input_tokens: int | None = Field(default=None, ge=0, le=1_000_000_000)
    output_tokens: int | None = Field(default=None, ge=0, le=1_000_000_000)


class AnalyticsPrice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    provider: Literal["openai", "claude"]
    model: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")
    input_per_million: float = Field(ge=0, le=1_000_000, allow_inf_nan=False)
    output_per_million: float = Field(ge=0, le=1_000_000, allow_inf_nan=False)


class AnalyticsPricing(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{32}$")
    prices: list[AnalyticsPrice] = Field(max_length=128)


class AnalyticsSnapshot(BaseModel):
    runs: list[AnalyticsRun]
    pricing: AnalyticsPricing


class SpendingLimit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{32}$")
    monthly_limit: float | None = Field(ge=0, le=1_000_000, allow_inf_nan=False)


class SpendingSummary(BaseModel):
    month: str
    revision: str
    monthly_limit: float | None
    spent: float
    reserved: float
    requests: int
    unpriced_requests: int


class HistorySettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    retention_days: int = Field(default=90, ge=1, le=3650)
    capacity: int = Field(default=200, ge=1, le=1000)
    auto_archive: bool = False


class ArchiveSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    run_ids: list[str] = Field(min_length=1, max_length=2000)


class ArchiveBundle(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[1]
    records: list[RunRecord] = Field(min_length=1, max_length=2000)


class RegisteredTool(BaseModel):
    ref: str
    name: str
    description: str


class CreationOptions(BaseModel):
    toolsets: list[str]
    tools: list[RegisteredTool] = Field(default_factory=list)


ToolReference = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class AgentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=64)
    purpose: str = Field(min_length=1, max_length=2000)
    provider: AgentProvider
    model: str | None = Field(max_length=128)
    toolset: str = Field(min_length=1, max_length=64)
    tools: list[ToolReference] | None = Field(default=None, max_length=64)


class AgentCreated(BaseModel):
    name: str


class LifecyclePreview(BaseModel):
    name: str
    archived: bool
    active_run: bool
    revision: str
    files: list[str]
    preserved: list[str]
    can_duplicate: bool


class LifecycleChange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["archive", "restore", "delete", "duplicate"]
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmation: str | None = Field(default=None, max_length=64)
    new_name: str | None = Field(default=None, max_length=64)


class EditableSettings(BaseModel):
    """Allowlisted persisted settings; deliberately excludes paths and transient actions."""

    model_config = ConfigDict(extra="forbid", strict=True)
    provider: AgentProvider
    response_format: Literal["markdown", "structured", "openui"] = "markdown"
    model: str | None = Field(max_length=128)
    max_output_tokens: int = Field(ge=1, le=1_000_000)
    max_rounds: int = Field(ge=0, le=1000)
    max_calls: int = Field(ge=0, le=10000)
    request_timeout: float = Field(gt=0, le=86400, allow_inf_nan=False)
    deadline: float = Field(gt=0, le=86400, allow_inf_nan=False)
    max_context_bytes: int = Field(ge=1, le=100_000_000)
    store: Literal["none", "memory", "sqlite"]
    enable_memory: bool
    ttl_seconds: int = Field(ge=1, le=315360000)
    recover_read_only: bool
    log_backend: Literal["none", "console", "jsonl", "both"]
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
    log_max_bytes: int = Field(ge=1, le=1_000_000_000)
    log_backup_count: int = Field(ge=1, le=1000)
    metrics_backend: Literal["none", "prometheus_textfile"]


class ConfigEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    settings: EditableSettings


class InstructionsEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    instructions: str = Field(min_length=1, max_length=32768)


class AgentEditor(BaseModel):
    name: str
    toolset: str
    tools: list[ToolReference] | None = None
    settings: EditableSettings
    config_revision: str
    instructions: str | None
    instructions_revision: str | None
    environment_overrides: list[str]


class ToolSelectionEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    toolset: str = Field(min_length=1, max_length=64)
    tools: list[ToolReference] | None = Field(max_length=64)


class AgentVersionSummary(BaseModel):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    saved_at: str
    change: Literal["baseline", "configuration", "instructions", "restore"]
    restored_from: str | None = None


class AgentVersionHistory(BaseModel):
    versions: list[AgentVersionSummary]
    capacity: int


class VersionSettingChange(BaseModel):
    field: str
    before: str | int | float | bool | None
    after: str | int | float | bool | None


class AgentVersionComparison(BaseModel):
    target: AgentVersionSummary
    base: AgentVersionSummary | None
    settings: list[VersionSettingChange]
    instructions_diff: str | None
    restore_revision: str | None


class AgentVersionRestore(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: str = Field(pattern=r"^[a-f0-9]{32}$")
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")


BUNDLE_MAX_BYTES = 2 * 1024 * 1024


class PortableAgent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=64)
    toolset: str = Field(min_length=1, max_length=64)
    tools: list[ToolReference] | None = Field(default=None, max_length=64)
    settings: EditableSettings
    instructions: str = Field(min_length=1, max_length=32768)


class PortableKnowledge(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    agent: str = Field(min_length=1, max_length=64)
    documents: list[KnowledgeContent] = Field(min_length=1, max_length=24)


SKILL_CAPACITY = 64
SKILL_TEXT_LIMIT = 16000


class PortableSkill(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=SKILL_TEXT_LIMIT)


class PortableTeam(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    title: str = Field(min_length=1, max_length=120)
    objective: str = Field(min_length=1, max_length=4000)
    roles: list[Annotated[str, StringConstraints(min_length=1, max_length=80)]] = Field(
        min_length=2, max_length=4
    )
    handoffs: list[WorkflowEdge] = Field(default_factory=list, max_length=6)
    layout: list[WorkflowPosition | None] | None = Field(default=None, max_length=4)


class WorkspaceBundle(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[1]
    agents: list[PortableAgent] = Field(default_factory=list, max_length=16)
    knowledge: list[PortableKnowledge] = Field(default_factory=list, max_length=16)
    roles: list[CollaborationAssignment] = Field(default_factory=list, max_length=64)
    teams: list[PortableTeam] = Field(default_factory=list, max_length=32)
    workflows: list[CollaborationCreate] = Field(default_factory=list, max_length=32)
    skills: list[PortableSkill] = Field(
        default_factory=list, max_length=SKILL_CAPACITY, exclude_if=lambda value: not value
    )


BundleAgentName = Annotated[str, StringConstraints(min_length=1, max_length=64)]
BundleEntryID = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]


class BundleSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    agents: list[BundleAgentName] = Field(default_factory=list, max_length=16)
    knowledge: list[BundleAgentName] = Field(default_factory=list, max_length=16)
    roles: list[BundleEntryID] = Field(default_factory=list, max_length=64)
    teams: list[BundleEntryID] = Field(default_factory=list, max_length=32)
    workflows: list[BundleEntryID] = Field(default_factory=list, max_length=32)
    skills: list[BundleAgentName] = Field(default_factory=list, max_length=SKILL_CAPACITY)


class BundleResolution(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    key: str = Field(min_length=1, max_length=80)
    target: str = Field(min_length=1, max_length=120)
    reuse: bool = False


class BundleReview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    bundle: WorkspaceBundle
    resolutions: list[BundleResolution] = Field(default_factory=list, max_length=320)


class BundleApply(BundleReview):
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")


BundleKind = Literal["agent", "knowledge", "role", "team", "workflow", "skill"]


class BundleRow(BaseModel):
    key: str
    kind: BundleKind
    source: str
    target: str
    status: Literal["add", "reuse", "skip", "conflict"]
    detail: str
    editable: bool = True
    reuse: bool | None = None


class BundlePreview(BaseModel):
    revision: str
    rows: list[BundleRow]
    ready: bool


class BundleReceipt(BaseModel):
    revision: str
    entries: int


class BundleResume(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")


class PublicUrl(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    url: str = Field(min_length=1, max_length=2048)


class WebPagePreview(BaseModel):
    url: str
    title: str
    text: str
    truncated: bool


class SkillSummary(BaseModel):
    name: str
    source: Literal["project", "studio"]


class SkillEntry(SkillSummary):
    text: str
    revision: str


class SkillEdit(PortableSkill):
    revision: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class SkillImportPreview(BaseModel):
    text: str
