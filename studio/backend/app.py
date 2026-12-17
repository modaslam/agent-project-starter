"""Local-only FastAPI app; serves the compiled frontend on the same origin."""

import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from runtime.definitions import ROOT, tool_options, toolset_names
from runtime.environment import environment
from runtime.ollama import OllamaError
from runtime.telemetry import token_counts

from . import evaluation, knowledge, lifecycle, ollama, pdf_import, vectors
from .analytics import Analytics
from .bundles import Bundles
from .collaboration import Collaborations
from .conversations import Conversations
from .credentials import Provider, inventory, update
from .discovery import Catalog
from .management import ManagementError, create_agent, save_tools
from .models import (
    BUNDLE_MAX_BYTES,
    LOCAL_MODEL_NAME,
    PDF_MAX_BASE64,
    AgentCreate,
    AgentCreated,
    AgentEditor,
    AgentVersionComparison,
    AgentVersionHistory,
    AgentVersionRestore,
    AnalyticsPricing,
    AnalyticsSnapshot,
    ArchiveBundle,
    ArchiveSelection,
    ChunkingSettings,
    ConfigEdit,
    ConversationChange,
    ConversationChanged,
    ConversationCreate,
    ConversationIndex,
    ConversationSend,
    ConversationThread,
    CreationOptions,
    CredentialEdit,
    EvaluationCreate,
    EvaluationHistory,
    EvaluationJudgePlan,
    EvaluationJudgePlanRequest,
    EvaluationJudgeRequest,
    EvaluationReview,
    EvaluationSuite,
    Health,
    HistorySettings,
    InstructionsEdit,
    KnowledgeCollection,
    KnowledgeEdit,
    KnowledgeIndex,
    KnowledgeIndexChange,
    KnowledgeIndexPreview,
    KnowledgePdfImport,
    KnowledgePdfPreview,
    KnowledgeRemove,
    KnowledgeResults,
    KnowledgeRetrieval,
    KnowledgeSearch,
    LifecycleChange,
    LifecyclePreview,
    LiveState,
    LocalModelAnswer,
    LocalModelReadiness,
    LocalModelRun,
    LocalModels,
    ModelCatalog,
    ModelDiscovery,
    PlaygroundCancel,
    PlaygroundPlan,
    PlaygroundRun,
    PlaygroundStart,
    PlaygroundState,
    Providers,
    Readiness,
    RetrievalPreferences,
    RetrievalPreferencesEdit,
    RetrievalResults,
    RunHistory,
    RunRecord,
    Session,
    SpendingLimit,
    SpendingSummary,
    ToolSelectionEdit,
    Workspace,
)
from .organizations import Organizations
from .playground import Playground
from .routes.bundles import create_router as create_bundles_router
from .routes.collaborations import create_router as create_collaborations_router
from .routes.organizations import create_router as create_organizations_router
from .routes.resources import create_router as create_resources_router
from .service import UnknownAgent, readiness, workspace
from .versions import AgentVersions


def create_app(root: Path = ROOT, *, serve_frontend: bool = True) -> FastAPI:
    root = root.resolve()
    app = FastAPI(
        title="Agent Studio", version="1.0.0", docs_url=None, redoc_url=None, openapi_url=None
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    token = secrets.token_urlsafe(32)
    credential_revision_key = secrets.token_urlsafe(32)
    edits = threading.RLock()
    playground = Playground(root)
    catalog = Catalog(root)
    conversations = Conversations(root, playground.history)
    collaborations = Collaborations(root, playground)
    organizations = Organizations(root)
    analytics = Analytics(root)
    agent_versions = AgentVersions(root)

    @contextmanager
    def run_access():
        with edits, playground.lock:
            yield

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        # Pydantic's default validation response includes submitted input. Do not
        # echo arbitrary authored prompts, malformed objects or credential strings.
        return JSONResponse(
            {"detail": "Invalid request; review field values and required settings."},
            status_code=422,
        )

    @app.exception_handler(ManagementError)
    async def management_error(request: Request, exc: ManagementError):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @app.exception_handler(OllamaError)
    async def ollama_error(request: Request, exc: OllamaError):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status)

    def require_scope(request: Request, *, mutation: bool = False) -> None:
        host = request.headers.get("host", "")
        allowed = {"http://" + host}
        # The fixed Vite proxy rewrites Host but preserves the browser Origin.
        if host == "127.0.0.1:8765":
            allowed.add("http://127.0.0.1:5173")
        origin = request.headers.get("origin")
        if (
            request.headers.get("sec-fetch-site") not in (None, "none", "same-origin")
            or (origin is not None and origin not in allowed)
            or (mutation and origin not in allowed)
        ):
            raise HTTPException(
                status_code=403, detail="Studio accepts same-origin local requests only"
            )

    def require_token(request: Request, *, mutation: bool = False) -> None:
        require_scope(request, mutation=mutation)
        supplied = request.headers.get("x-studio-token", "")
        if not secrets.compare_digest(supplied.encode(), token.encode()):
            raise HTTPException(status_code=403, detail="Studio session expired; reload this page")

    @app.middleware("http")
    async def local_boundary(request: Request, call_next):
        # No CORS. Browser requests may originate only from a loopback UI.
        origin = request.headers.get("origin")
        if (
            origin
            and not re.fullmatch(r"http://(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", origin)
        ) or request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Local requests only"}, status_code=403)
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url.path.startswith(
            "/api/v1/"
        ):
            try:
                require_token(request, mutation=True)
            except HTTPException as exc:
                return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
            try:
                content_length = int(request.headers.get("content-length", "-1"))
            except ValueError:
                content_length = -1
            limit = 262144
            if request.url.path == "/api/v1/playground/history/import":
                limit = 1048576
            elif request.url.path == "/api/v1/knowledge/pdf-preview":
                limit = PDF_MAX_BASE64 + 32
            elif request.url.path in ("/api/v1/bundles/preview", "/api/v1/bundles/import"):
                limit = BUNDLE_MAX_BYTES + 131072
            if not 0 <= content_length <= limit or request.headers.get("transfer-encoding"):
                return JSONResponse({"detail": "Request body size is unsupported"}, status_code=413)
            if (
                request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                != "application/json"
            ):
                return JSONResponse({"detail": "Expected JSON request"}, status_code=415)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        return response

    @app.post("/api/v1/knowledge/pdf-preview", operation_id="previewKnowledgePdf")
    def preview_knowledge_pdf(body: KnowledgePdfImport, request: Request) -> KnowledgePdfPreview:
        require_token(request, mutation=True)
        try:
            return pdf_import.preview(root, body.content)
        except ManagementError:
            raise
        except (ValueError, OSError, RuntimeError):
            raise HTTPException(status_code=409, detail="Unable to prepare PDF preview") from None

    @app.get("/api/v1/health", response_model=Health, operation_id="getHealth")
    def health() -> Health:
        return Health()

    @app.get("/api/v1/workspace", response_model=Workspace, operation_id="getWorkspace")
    def get_workspace() -> Workspace:
        try:
            with edits:
                return workspace(root)
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(status_code=503, detail="Workspace inventory unavailable") from None

    @app.get(
        "/api/v1/agents/{name}/readiness", response_model=Readiness, operation_id="getReadiness"
    )
    def get_readiness(name: str, include_dev: bool = False) -> Readiness:
        try:
            with edits:
                return readiness(root, name, include_dev=include_dev)
        except UnknownAgent:
            raise HTTPException(status_code=404, detail="Agent not found") from None
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(status_code=503, detail="Readiness check unavailable") from None

    @app.get("/api/v1/session", response_model=Session, operation_id="getSession")
    def session(request: Request) -> Session:
        require_scope(request)
        return Session(token=token)

    @app.get(
        "/api/v1/evaluations/cases",
        response_model=EvaluationSuite,
        operation_id="getEvaluationCases",
    )
    def evaluation_cases(request: Request) -> EvaluationSuite:
        require_token(request)
        try:
            return evaluation.suite(root)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=409, detail="Review the local evaluation case suite"
            ) from None

    @app.get(
        "/api/v1/evaluations/reviews",
        response_model=EvaluationHistory,
        operation_id="getEvaluationReviews",
    )
    def evaluation_reviews(request: Request) -> EvaluationHistory:
        require_token(request)
        try:
            with edits:
                return evaluation.history(root)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(status_code=409, detail="Review local evaluation storage") from None

    @app.post(
        "/api/v1/evaluations/reviews",
        response_model=EvaluationReview,
        status_code=201,
        operation_id="createEvaluationReview",
    )
    def create_evaluation_review(
        request: EvaluationCreate, http_request: Request
    ) -> EvaluationReview:
        require_token(http_request, mutation=True)
        try:
            with edits:
                return evaluation.create(root, request)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=409, detail="Unable to save local evaluation review"
            ) from None

    @app.post("/api/v1/evaluations/judge/plan", operation_id="planEvaluationJudge")
    def plan_evaluation_judge(
        body: EvaluationJudgePlanRequest, request: Request
    ) -> EvaluationJudgePlan:
        require_token(request, mutation=True)
        try:
            with edits:
                return evaluation.judge_plan(root, body)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=409, detail="Unable to price this assessment; check configuration"
            ) from None

    @app.post(
        "/api/v1/evaluations/judge",
        response_model=EvaluationReview,
        status_code=201,
        operation_id="judgeEvaluation",
    )
    def judge_evaluation(body: EvaluationJudgeRequest, request: Request) -> EvaluationReview:
        require_token(request, mutation=True)
        try:
            activity = playground.begin()
            try:
                return evaluation.automated(root, body, edits, playground.spending)
            finally:
                playground.finish(activity)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=409, detail="Unable to judge response; check configuration or storage"
            ) from None

    @app.get(
        "/api/v1/evaluations/reviews/{review_id}",
        response_model=EvaluationReview,
        operation_id="getEvaluationReview",
    )
    def evaluation_review(review_id: str, request: Request) -> EvaluationReview:
        require_token(request)
        try:
            return evaluation.read(root, review_id)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=409, detail="Unable to read local evaluation review"
            ) from None

    @app.get(
        "/api/v1/agents/{name}/knowledge",
        response_model=KnowledgeCollection,
        operation_id="getKnowledge",
    )
    def get_knowledge(name: str, request: Request) -> KnowledgeCollection:
        require_token(request)
        try:
            with edits:
                return knowledge.collection(root, name)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=409, detail="Review the local knowledge collection"
            ) from None

    @app.put(
        "/api/v1/agents/{name}/knowledge",
        response_model=KnowledgeCollection,
        operation_id="saveKnowledge",
    )
    def save_knowledge(
        name: str, request: KnowledgeEdit, http_request: Request
    ) -> KnowledgeCollection:
        require_token(http_request, mutation=True)
        try:
            with edits:
                return knowledge.update(root, name, request)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(status_code=409, detail="Unable to save local knowledge") from None

    @app.post(
        "/api/v1/agents/{name}/knowledge/remove",
        response_model=KnowledgeCollection,
        operation_id="removeKnowledge",
    )
    def remove_knowledge(
        name: str, request: KnowledgeRemove, http_request: Request
    ) -> KnowledgeCollection:
        require_token(http_request, mutation=True)
        try:
            with edits:
                return knowledge.update(root, name, request)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=409, detail="Unable to remove local knowledge"
            ) from None

    @app.post(
        "/api/v1/agents/{name}/knowledge/search",
        response_model=KnowledgeResults,
        operation_id="searchKnowledge",
    )
    def search_knowledge(
        name: str, request: KnowledgeSearch, http_request: Request
    ) -> KnowledgeResults:
        require_token(http_request, mutation=True)
        try:
            with edits:
                preferences, chunking = vectors.keyword_settings(root, name)
                limit = request.limit or preferences.settings.limit
                return knowledge.search(
                    root, name, request.query, request.collection_name, limit, chunking
                )
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=409, detail="Unable to search local knowledge"
            ) from None

    @app.get(
        "/api/v1/agents/{name}/knowledge/index",
        response_model=KnowledgeIndex,
        operation_id="getKnowledgeIndex",
    )
    def knowledge_index(name: str, request: Request) -> KnowledgeIndex:
        require_token(request)
        try:
            with edits:
                return vectors.status(root, name)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            raise HTTPException(status_code=409, detail="Review the local vector index") from None

    @app.get(
        "/api/v1/agents/{name}/knowledge/index/preview",
        operation_id="previewKnowledgeIndex",
    )
    def preview_knowledge_index(
        name: str, request: Request, size: int | None = None, overlap: int | None = None
    ) -> KnowledgeIndexPreview:
        require_token(request)
        try:
            chunking = (
                ChunkingSettings(size=size, overlap=overlap)
                if size is not None and overlap is not None
                else None
            )
        except ValueError:
            raise ManagementError(
                "Choose a size of 400–2,000 and overlap of 0–400 with at least 400 characters between chunk starts"
            ) from None
        if (size is None) != (overlap is None):
            raise ManagementError("Provide both chunk size and overlap")
        try:
            with edits:
                return vectors.preview(root, name, chunking)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=409, detail="Unable to preview knowledge chunks"
            ) from None

    @app.post(
        "/api/v1/agents/{name}/knowledge/index",
        response_model=KnowledgeIndex,
        operation_id="changeKnowledgeIndex",
    )
    def change_knowledge_index(
        name: str, request: KnowledgeIndexChange, http_request: Request
    ) -> KnowledgeIndex:
        require_token(http_request, mutation=True)
        try:
            with edits:
                return vectors.change(root, name, request)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            raise HTTPException(
                status_code=409, detail="Unable to change the local vector index"
            ) from None

    @app.put(
        "/api/v1/agents/{name}/knowledge/retrieval-settings",
        operation_id="saveRetrievalPreferences",
    )
    def save_retrieval_preferences(
        name: str, body: RetrievalPreferencesEdit, request: Request
    ) -> RetrievalPreferences:
        require_token(request, mutation=True)
        try:
            with edits:
                return vectors.save_preferences(root, name, body)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            raise HTTPException(
                status_code=409, detail="Unable to save local retrieval settings"
            ) from None

    @app.post(
        "/api/v1/agents/{name}/knowledge/retrieve",
        response_model=RetrievalResults,
        operation_id="retrieveKnowledge",
    )
    def retrieve_knowledge(
        name: str, request: KnowledgeRetrieval, http_request: Request
    ) -> RetrievalResults:
        require_token(http_request, mutation=True)
        try:
            with edits:
                return vectors.search(root, name, request)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            raise HTTPException(
                status_code=409,
                detail="Unable to search the local vector index; rebuild it if necessary",
            ) from None

    @app.get(
        "/api/v1/agents/{name}/playground",
        response_model=PlaygroundPlan,
        operation_id="getPlaygroundPlan",
    )
    def playground_plan(name: str, request: Request) -> PlaygroundPlan:
        require_token(request)
        try:
            with edits:
                return playground.plan(name)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=409, detail="Review the agent configuration and instructions"
            ) from None

    @app.get("/api/v1/live", response_model=LiveState, operation_id="getLiveProgress")
    def live_progress(request: Request) -> LiveState:
        require_token(request)
        return playground.live.state()

    @app.post("/api/v1/live/cancel", response_model=LiveState, operation_id="cancelLiveProgress")
    def cancel_live_progress(body: PlaygroundCancel, request: Request) -> LiveState:
        require_token(request, mutation=True)
        return playground.live.cancel(body.run_id)

    @app.get(
        "/api/v1/playground/run", response_model=PlaygroundState, operation_id="getPlaygroundRun"
    )
    def playground_state(request: Request) -> PlaygroundState:
        require_token(request)
        try:
            return playground.state()
        except ManagementError:
            raise
        except (OSError, ValueError, sqlite3.Error, RuntimeError):
            raise HTTPException(status_code=409, detail="Unable to read run history") from None

    @app.get("/api/v1/playground/history", response_model=RunHistory, operation_id="getRunHistory")
    def run_history(request: Request) -> RunHistory:
        require_token(request)
        try:
            with playground.lock:
                return playground.history.list()
        except ManagementError:
            raise
        except (OSError, ValueError, sqlite3.Error, RuntimeError):
            raise HTTPException(status_code=409, detail="Unable to read run history") from None

    def ollama_environment() -> dict[str, str]:
        try:
            return environment(root)
        except (OSError, ValueError):
            raise ManagementError(
                "Review the workspace environment before using Ollama.", 409
            ) from None

    @app.get("/api/v1/playground/local-models", operation_id="discoverLocalModels")
    def discover_local_models(request: Request) -> LocalModels:
        require_token(request)
        return ollama.discover(ollama_environment())

    @app.get("/api/v1/playground/local-models/readiness", operation_id="checkLocalModel")
    def check_local_model(
        request: Request, model: str = Query(max_length=128, pattern=LOCAL_MODEL_NAME)
    ) -> LocalModelReadiness:
        require_token(request)
        return LocalModelReadiness(digest=ollama.check(model, ollama_environment()))

    @app.post("/api/v1/playground/local-models/run", operation_id="runLocalModel")
    def run_local_model(request: Request, body: LocalModelRun) -> LocalModelAnswer:
        require_token(request, mutation=True)
        activity = playground.begin()
        try:
            env = ollama_environment()
            started = time.monotonic()
            try:
                turn = ollama.run(body, env)
            except OllamaError:
                save_local_metrics(body.model, started, False, {})
                raise
            saved = save_local_metrics(body.model, started, turn.complete, token_counts(turn.usage))
            return LocalModelAnswer(response=turn.text, metrics_saved=saved)
        finally:
            playground.finish(activity)

    def save_local_metrics(model: str, started: float, complete: bool, usage: dict) -> bool:
        try:
            with edits:
                analytics.record_test(
                    model,
                    round((time.monotonic() - started) * 1000, 2),
                    "COMPLETED" if complete else "FAILED",
                    usage,
                )
        except (OSError, ValueError, sqlite3.Error):
            return False
        return True

    @app.get("/api/v1/analytics", operation_id="getAnalytics")
    def get_analytics(request: Request) -> AnalyticsSnapshot:
        require_token(request)
        try:
            with edits, playground.lock:
                return analytics.snapshot(playground.history, conversations, collaborations)
        except (OSError, ValueError, sqlite3.Error):
            raise HTTPException(status_code=409, detail="Unable to read local analytics") from None

    @app.put("/api/v1/analytics/pricing", operation_id="saveAnalyticsPricing")
    def save_analytics_pricing(body: AnalyticsPricing, request: Request) -> AnalyticsPricing:
        require_token(request, mutation=True)
        try:
            with edits:
                return analytics.update(body)
        except ManagementError:
            raise
        except (OSError, ValueError, sqlite3.Error):
            raise HTTPException(status_code=409, detail="Unable to save local pricing") from None

    @app.get("/api/v1/spending", operation_id="getSpending")
    def get_spending(request: Request) -> SpendingSummary:
        require_token(request)
        return playground.spending.summary()

    @app.put("/api/v1/spending/limit", operation_id="saveSpendingLimit")
    def save_spending_limit(body: SpendingLimit, request: Request) -> SpendingSummary:
        require_token(request, mutation=True)
        return playground.spending.set_limit(body)

    app.include_router(create_organizations_router(organizations, require_token, edits))
    app.include_router(create_resources_router(root, require_token, edits))
    app.include_router(
        create_bundles_router(Bundles(root, organizations, collaborations), require_token, edits)
    )
    app.include_router(
        create_collaborations_router(collaborations, require_token, edits, run_access)
    )

    @app.get(
        "/api/v1/conversations", response_model=ConversationIndex, operation_id="getConversations"
    )
    def get_conversations(request: Request) -> ConversationIndex:
        require_token(request)
        try:
            with edits:
                return conversations.list()
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            raise HTTPException(
                status_code=409, detail="Unable to read local conversations"
            ) from None

    @app.post(
        "/api/v1/conversations",
        response_model=ConversationThread,
        status_code=201,
        operation_id="createConversation",
    )
    def create_conversation(body: ConversationCreate, request: Request) -> ConversationThread:
        require_token(request, mutation=True)
        try:
            with edits, playground.lock:
                return conversations.create(body)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            raise HTTPException(
                status_code=409, detail="Unable to create local conversation"
            ) from None

    @app.get(
        "/api/v1/conversations/{ident}",
        response_model=ConversationThread,
        operation_id="getConversation",
    )
    def get_conversation(ident: str, request: Request) -> ConversationThread:
        require_token(request)
        try:
            playground.wait_settled(ident)
            with edits:
                return conversations.get(ident)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            raise HTTPException(
                status_code=409, detail="Unable to read local conversation"
            ) from None

    @app.post(
        "/api/v1/conversations/{ident}/send",
        response_model=ConversationThread,
        operation_id="sendConversationMessage",
    )
    def send_conversation_message(
        ident: str, body: ConversationSend, request: Request
    ) -> ConversationThread:
        require_token(request, mutation=True)
        try:
            return conversations.send(ident, body, playground, run_access)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            raise HTTPException(
                status_code=409, detail="Unable to save conversation turn; refresh before retrying"
            ) from None

    @app.post(
        "/api/v1/conversations/{ident}/change",
        response_model=ConversationChanged,
        operation_id="changeConversation",
    )
    def change_conversation(
        ident: str, body: ConversationChange, request: Request
    ) -> ConversationChanged:
        require_token(request, mutation=True)
        try:
            with edits, playground.lock:
                playground.require_settled(ident)
                return ConversationChanged(thread=conversations.change(ident, body))
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            raise HTTPException(
                status_code=409, detail="Unable to change local conversation"
            ) from None

    @app.get(
        "/api/v1/playground/history/{run_id}", response_model=RunRecord, operation_id="getRunRecord"
    )
    def run_record(run_id: str, request: Request) -> RunRecord:
        require_token(request)
        try:
            with playground.lock:
                return playground.history.detail(run_id)
        except ManagementError:
            raise
        except (OSError, ValueError, sqlite3.Error, RuntimeError):
            raise HTTPException(status_code=409, detail="Unable to read stored run") from None

    @app.post(
        "/api/v1/playground/history/delete",
        response_model=RunHistory,
        operation_id="deleteRunRecord",
    )
    def delete_run_record(request: PlaygroundCancel, http_request: Request) -> RunHistory:
        require_token(http_request, mutation=True)
        try:
            playground.delete_history(request.run_id)
            return playground.history.list()
        except ManagementError:
            raise
        except (OSError, ValueError, sqlite3.Error, RuntimeError):
            raise HTTPException(status_code=409, detail="Unable to delete stored run") from None

    @app.put(
        "/api/v1/playground/history/settings",
        response_model=RunHistory,
        operation_id="updateHistorySettings",
    )
    def history_settings(settings: HistorySettings, request: Request) -> RunHistory:
        require_token(request, mutation=True)
        try:
            with playground.lock:
                if playground.current and playground.current.status in ("RUNNING", "CANCELLING"):
                    raise ManagementError(
                        "Wait for the active run before changing history settings", 409
                    )
                playground.history.update_settings(settings)
                return playground.history.list()
        except ManagementError:
            raise
        except (OSError, ValueError, sqlite3.Error, RuntimeError):
            raise HTTPException(
                status_code=409, detail="Unable to change history settings"
            ) from None

    @app.post(
        "/api/v1/playground/history/archive",
        response_model=RunHistory,
        operation_id="archiveRuns",
    )
    def archive_runs(selection: ArchiveSelection, request: Request) -> RunHistory:
        require_token(request, mutation=True)
        try:
            with playground.lock:
                if (
                    playground.current
                    and playground.current.status in ("RUNNING", "CANCELLING")
                    and playground.current.run_id in selection.run_ids
                ):
                    raise ManagementError(
                        "Wait for the active run before archiving its marker", 409
                    )
                playground.history.archive(selection.run_ids)
                return playground.history.list()
        except ManagementError:
            raise
        except (OSError, ValueError, sqlite3.Error, RuntimeError):
            raise HTTPException(status_code=409, detail="Unable to archive selected runs") from None

    @app.post(
        "/api/v1/playground/history/export",
        response_model=ArchiveBundle,
        operation_id="exportArchive",
    )
    def export_archive(selection: ArchiveSelection, request: Request) -> ArchiveBundle:
        require_token(request, mutation=True)
        try:
            with playground.lock:
                return playground.history.export(selection.run_ids)
        except ManagementError:
            raise
        except (OSError, ValueError, sqlite3.Error, RuntimeError):
            raise HTTPException(status_code=409, detail="Unable to export selected runs") from None

    @app.post(
        "/api/v1/playground/history/import",
        response_model=RunHistory,
        operation_id="importArchive",
    )
    def import_archive(bundle: ArchiveBundle, request: Request) -> RunHistory:
        require_token(request, mutation=True)
        try:
            with playground.lock:
                if (
                    playground.current
                    and playground.current.status in ("RUNNING", "CANCELLING")
                    and any(
                        record.run.run_id == playground.current.run_id for record in bundle.records
                    )
                ):
                    raise ManagementError("Archive contains an active run ID", 409)
                playground.history.import_bundle(bundle)
                return playground.history.list()
        except ManagementError:
            raise
        except (OSError, ValueError, sqlite3.Error, RuntimeError):
            raise HTTPException(status_code=409, detail="Unable to import archive") from None

    @app.post(
        "/api/v1/playground/run",
        response_model=PlaygroundRun,
        status_code=202,
        operation_id="startPlaygroundRun",
    )
    def playground_start(request: PlaygroundStart, http_request: Request) -> PlaygroundRun:
        require_token(http_request, mutation=True)
        try:
            with edits:
                return playground.start(request)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=422, detail="Unable to prepare the run; review local settings"
            ) from None

    @app.post(
        "/api/v1/playground/cancel",
        response_model=PlaygroundState,
        operation_id="cancelPlaygroundRun",
    )
    def playground_cancel(request: PlaygroundCancel, http_request: Request) -> PlaygroundState:
        require_token(http_request, mutation=True)
        return playground.cancel(request.run_id)

    @app.get("/api/v1/providers", response_model=Providers, operation_id="getProviders")
    def providers(request: Request) -> Providers:
        require_token(request)
        try:
            with edits:
                return inventory(root, credential_revision_key)
        except ManagementError:
            raise
        except (OSError, ValueError):
            raise HTTPException(status_code=409, detail="Review the local .env file") from None

    @app.get(
        "/api/v1/providers/{provider}/models",
        response_model=ModelCatalog,
        operation_id="getModelCatalog",
    )
    def model_catalog(provider: Provider, request: Request) -> ModelCatalog:
        require_token(request)
        try:
            return catalog.view(provider)
        except (OSError, ValueError):
            raise HTTPException(
                status_code=409, detail="Review the local provider configuration"
            ) from None

    @app.post(
        "/api/v1/providers/{provider}/models",
        response_model=ModelCatalog,
        operation_id="discoverModels",
    )
    def discover_models(
        provider: Provider, consent: ModelDiscovery, request: Request
    ) -> ModelCatalog:
        require_token(request, mutation=True)
        try:
            return catalog.refresh(provider)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=409,
                detail="Model discovery unavailable; review the local provider configuration",
            ) from None

    @app.put(
        "/api/v1/providers/{provider}", response_model=Providers, operation_id="saveCredential"
    )
    def credential(provider: Provider, request: CredentialEdit, http_request: Request) -> Providers:
        require_token(http_request, mutation=True)
        try:
            with edits, catalog.lock:
                result = update(root, provider, request, credential_revision_key)
                catalog.invalidate(provider)
                return result
        except ManagementError:
            raise
        except (OSError, ValueError):
            raise HTTPException(
                status_code=409, detail="Unable to update the local .env file"
            ) from None

    @app.get(
        "/api/v1/agents/options", response_model=CreationOptions, operation_id="getCreationOptions"
    )
    def options() -> CreationOptions:
        return CreationOptions.model_validate(
            {"toolsets": list(toolset_names()), "tools": tool_options()}
        )

    @app.post(
        "/api/v1/agents", response_model=AgentCreated, status_code=201, operation_id="createAgent"
    )
    def create(request: AgentCreate, http_request: Request) -> AgentCreated:
        require_token(http_request, mutation=True)
        try:
            with edits:
                name = create_agent(root, request)
                return AgentCreated(name=name)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                status_code=422, detail="Unable to create agent; check inputs and local permissions"
            ) from None

    @app.get(
        "/api/v1/agents/{name}/lifecycle",
        response_model=LifecyclePreview,
        operation_id="getAgentLifecycle",
    )
    def lifecycle_preview(name: str, request: Request) -> LifecyclePreview:
        require_token(request)
        try:
            with edits, playground.lock:
                return lifecycle.inspect(root, name, playground.has_active_run(name))[0]
        except ManagementError:
            raise
        except (OSError, ValueError, TypeError, RuntimeError):
            raise HTTPException(
                status_code=409, detail="Agent files cannot be safely managed in Studio"
            ) from None

    @app.post(
        "/api/v1/agents/{name}/lifecycle",
        response_model=AgentCreated,
        operation_id="changeAgentLifecycle",
    )
    def lifecycle_change(
        name: str, request: LifecycleChange, http_request: Request
    ) -> AgentCreated:
        require_token(http_request, mutation=True)
        try:
            with edits, playground.lock:
                agent_versions.require_settled(name)
                return AgentCreated(
                    name=lifecycle.change(root, name, request, playground.has_active_run(name))
                )
        except ManagementError:
            raise
        except (OSError, ValueError, TypeError, RuntimeError):
            raise HTTPException(
                status_code=409,
                detail="Agent lifecycle operation rejected; review local files and target name",
            ) from None

    @app.get(
        "/api/v1/agents/{name}/editor", response_model=AgentEditor, operation_id="getAgentEditor"
    )
    def editor(name: str, request: Request) -> AgentEditor:
        require_token(request)
        try:
            with edits:
                return agent_versions.open_editor(name)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            raise HTTPException(
                status_code=409,
                detail="Agent files cannot be safely edited in Studio; review them locally",
            ) from None

    @app.put("/api/v1/agents/{name}/tools", operation_id="saveAgentTools")
    def tools_edit(name: str, body: ToolSelectionEdit, request: Request) -> AgentEditor:
        require_token(request, mutation=True)
        try:
            with edits, playground.lock:
                agent_versions.require_settled(name)
                if playground.has_active_run(name):
                    raise ManagementError("Wait for the active run to finish", 409)
                return save_tools(root, name, body)
        except ManagementError:
            raise
        except (OSError, ValueError):
            raise HTTPException(
                status_code=422, detail="Choose distinct registered tools with unique names"
            ) from None

    @app.put(
        "/api/v1/agents/{name}/config", response_model=AgentEditor, operation_id="saveAgentConfig"
    )
    def config_edit(name: str, request: ConfigEdit, http_request: Request) -> AgentEditor:
        require_token(http_request, mutation=True)
        try:
            with edits:
                return agent_versions.change(name, request)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            raise HTTPException(
                status_code=422,
                detail="Configuration rejected; review settings, scope, and local files",
            ) from None

    @app.put(
        "/api/v1/agents/{name}/instructions",
        response_model=AgentEditor,
        operation_id="saveAgentInstructions",
    )
    def instructions_edit(
        name: str, request: InstructionsEdit, http_request: Request
    ) -> AgentEditor:
        require_token(http_request, mutation=True)
        try:
            with edits:
                return agent_versions.change(name, request)
        except ManagementError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            raise HTTPException(
                status_code=422, detail="Instructions rejected; review local files and text"
            ) from None

    @app.get("/api/v1/agents/{name}/versions", operation_id="getAgentVersions")
    def list_agent_versions(name: str, request: Request) -> AgentVersionHistory:
        require_token(request)
        try:
            with edits:
                return agent_versions.list(name)
        except ManagementError:
            raise
        except (OSError, ValueError, sqlite3.Error):
            raise HTTPException(
                status_code=409, detail="Unable to read local version history"
            ) from None

    @app.get("/api/v1/agents/{name}/versions/{version_id}", operation_id="compareAgentVersions")
    def compare_agent_versions(
        name: str,
        version_id: str,
        request: Request,
        against: str | None = Query(default=None, pattern=r"^[a-f0-9]{32}$"),
    ) -> AgentVersionComparison:
        require_token(request)
        try:
            with edits:
                return agent_versions.compare(name, version_id, against)
        except ManagementError:
            raise
        except (OSError, ValueError, sqlite3.Error):
            raise HTTPException(
                status_code=409, detail="Unable to compare agent versions"
            ) from None

    @app.post("/api/v1/agents/{name}/versions/restore", operation_id="restoreAgentVersion")
    def restore_agent_version(
        name: str, body: AgentVersionRestore, request: Request
    ) -> AgentEditor:
        require_token(request, mutation=True)
        try:
            with edits, playground.lock:
                if playground.has_active_run(name):
                    raise ManagementError(
                        "Wait for the agent's active Playground run to finish", 409
                    )
                return agent_versions.change(name, body)
        except ManagementError:
            raise
        except (OSError, ValueError, sqlite3.Error):
            raise HTTPException(
                status_code=409, detail="Unable to restore this version. Reload the editor."
            ) from None

    # Do not let unknown API routes fall through to the SPA or static tree.
    @app.get("/api/{path:path}", include_in_schema=False)
    def missing_api(path: str):
        raise HTTPException(status_code=404, detail="API route not found")

    dist = Path(__file__).resolve().parents[1] / "frontend/dist"
    if serve_frontend and (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True), name="studio")
    else:

        @app.get("/", include_in_schema=False)
        def missing_frontend():
            return JSONResponse(
                {"detail": "Build Studio frontend or start its Vite development server."},
                status_code=503,
            )

    return app
