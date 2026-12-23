"""Offline human review of supplied responses against a versioned case suite."""

import json
import os
import re
import secrets
import tempfile
import time
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, cast

from evals import judge
from runtime.definitions import project_file
from runtime.environment import environment
from runtime.telemetry import token_counts
from scripts.validation import outcome

from .management import ManagementError, bounded, reject_credentials, revision, validate_model
from .models import (
    CostBasis,
    EvaluationCase,
    EvaluationCreate,
    EvaluationHistory,
    EvaluationJudgePlan,
    EvaluationJudgePlanRequest,
    EvaluationJudgeRequest,
    EvaluationReview,
    EvaluationScore,
    EvaluationSuite,
    EvaluationSummary,
    JudgeAssessment,
    JudgeCriterion,
)
from .spending import Spending, cost_basis

DIRECTORY = ".agent-state/studio-evaluations"
MAX_REVIEWS = 64
MAX_BYTES = 131072


def validate_case(case: EvaluationCase) -> None:
    if (
        not case.prompt.strip()
        or any(not item.strip() or len(item) > 2000 for item in case.criteria)
        or len(set(case.criteria)) != len(case.criteria)
    ):
        raise ManagementError("Invalid evaluation case criteria", 409)


def suite(root: Path) -> EvaluationSuite:
    raw = bounded(project_file(root, "evals/cases.json"), MAX_BYTES)
    data = json.loads(raw)
    if not isinstance(data, list) or not 1 <= len(data) <= 64:
        raise ManagementError("Invalid evaluation suite", 409)
    cases = [EvaluationCase.model_validate(item) for item in data]
    if len({case.id for case in cases}) != len(cases):
        raise ManagementError("Duplicate evaluation case IDs", 409)
    for case in cases:
        validate_case(case)
    reject_credentials(raw.decode("utf-8"), environment(root))
    return EvaluationSuite(revision=revision(raw), cases=cases)


def validate_scores(
    case: EvaluationCase, scores: list[EvaluationScore]
) -> Literal["pass", "fail", "not-run", "incomplete"]:
    if [score.criterion_index for score in scores] != list(range(len(case.criteria))):
        raise ManagementError("Review every criterion exactly once in case order")
    for score in scores:
        if score.status == "not-run":
            if score.evidence is not None:
                raise ManagementError("Unrun criteria must have no evidence")
        elif not score.evidence or not score.evidence.strip():
            raise ManagementError("Each scored criterion requires evidence")
    return cast(
        Literal["pass", "fail", "not-run", "incomplete"],
        outcome([score.status for score in scores]),
    )


def location(root: Path, ident: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}", ident):
        raise ManagementError("Evaluation review not found", 404)
    return project_file(root, f"{DIRECTORY}/{ident}.json")


def read(root: Path, ident: str) -> EvaluationReview:
    path = location(root, ident)
    if not path.exists():
        raise ManagementError("Evaluation review not found", 404)
    record = EvaluationReview.model_validate_json(bounded(path, MAX_BYTES))
    validate_case(record.case)
    if record.id != ident or record.status != validate_scores(record.case, record.scores):
        raise ManagementError("Invalid saved evaluation review", 409)
    if record.judge and record.scores != judge_scores(record.judge):
        raise ManagementError("Invalid saved judge assessment", 409)
    reject_credentials(record.model_dump_json(), environment(root))
    return record


def ids(root: Path) -> list[str]:
    folder = project_file(root, DIRECTORY)
    if not folder.exists():
        return []
    if not folder.is_dir():
        raise ManagementError("Invalid evaluation storage", 409)
    names = [
        path.stem for path in folder.iterdir() if re.fullmatch(r"[a-f0-9]{32}\.json", path.name)
    ]
    if len(names) > MAX_REVIEWS:
        raise ManagementError("Evaluation history exceeds local capacity", 409)
    return names


def history(root: Path) -> EvaluationHistory:
    reviews = []
    for ident in ids(root):
        record = read(root, ident)
        statuses = [score.status for score in record.scores]
        reviews.append(
            EvaluationSummary(
                id=record.id,
                created_at=record.created_at,
                case_id=record.case.id,
                subject=record.subject,
                reviewer=record.reviewer,
                status=record.status,
                passed=statuses.count("pass"),
                failed=statuses.count("fail"),
                not_run=statuses.count("not-run"),
                automated=record.judge is not None,
            )
        )
    reviews.sort(key=lambda item: (item.created_at, item.id), reverse=True)
    return EvaluationHistory(reviews=reviews)


def create(
    root: Path, request: EvaluationCreate, assessment: JudgeAssessment | None = None
) -> EvaluationReview:
    current = suite(root)
    if request.suite_revision != current.revision:
        raise ManagementError("Case suite changed; reload before reviewing", 409)
    case = next((case for case in current.cases if case.id == request.case_id), None)
    if case is None:
        raise ManagementError("Evaluation case not found", 404)
    status = validate_scores(case, request.scores)
    if not all(value.strip() for value in (request.subject, request.reviewer, request.answer)):
        raise ManagementError("Provide a subject, reviewer and answer")
    reject_credentials(request.model_dump_json(), environment(root))
    if len(ids(root)) >= MAX_REVIEWS:
        raise ManagementError("Evaluation history is full; archive old reviews locally", 409)
    record = EvaluationReview(
        id=secrets.token_hex(16),
        created_at=datetime.now(timezone.utc).isoformat(),
        case=case,
        suite_revision=current.revision,
        subject=request.subject.strip(),
        reviewer=request.reviewer.strip(),
        answer=request.answer.strip(),
        scores=request.scores,
        status=status,
        judge=assessment,
    )
    reject_credentials(record.model_dump_json(), environment(root))
    content = record.model_dump_json(indent=2).encode("utf-8") + b"\n"
    if len(content) > MAX_BYTES:
        raise ManagementError("Evaluation review exceeds local size limit")
    path = location(root, record.id)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    project_file(root, path.relative_to(root).as_posix())
    fd, temporary_name = tempfile.mkstemp(prefix=".review-", dir=path.parent)
    temp = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return record


def judge_scores(assessment: JudgeAssessment) -> list[EvaluationScore]:
    return [
        EvaluationScore(
            criterion_index=row.criterion_index,
            status="not-run"
            if row.score is None
            else "pass"
            if row.score >= assessment.pass_threshold
            else "fail",
            evidence=None if row.score is None else row.rationale,
        )
        for row in assessment.results
    ]


def judge_config(provider: str, model: str | None, case_id: str) -> dict[str, Any]:
    return judge.config(
        {
            "provider": provider,
            "model": model if provider != "demo" else None,
            "case_ids": [case_id],
            "max_calls": 1,
            "deadline": 60.0,
        }
    )


def judge_job(c: dict[str, Any], case: EvaluationCase, answer: str) -> dict[str, Any]:
    responses = [{"case_id": case.id, "answer": answer, "evidence": []}]
    return judge.prepare(c, [case.model_dump()], {"schema_version": 1, "responses": responses})[0]


def judge_cost(root: Path, c: dict[str, Any], job: dict[str, Any]) -> CostBasis | None:
    """Price everything the judge receives except the answer, which is counted separately."""
    fixed = judge.SYSTEM.format(rubric=c["rubric"]) + json.dumps({**job, "answer": ""})
    return cost_basis(root, c["provider"], c["model"], fixed)


def judge_plan(root: Path, request: EvaluationJudgePlanRequest) -> EvaluationJudgePlan:
    case = next((item for item in suite(root).cases if item.id == request.case_id), None)
    if case is None:
        raise ManagementError("Evaluation case not found", 404)
    validate_model(request.model, environment(root))
    c = judge_config(request.provider, request.model, case.id)
    return EvaluationJudgePlan(
        cost=judge_cost(root, c, judge_job(c, case, "-")),
        max_output_tokens=c["max_output_tokens"],
    )


def automated(
    root: Path,
    request: EvaluationJudgeRequest,
    edits: AbstractContextManager[object],
    spending: Spending,
) -> EvaluationReview:
    """Hold the edit lock for local reads and writes, not for the judge request."""
    with edits:
        current = suite(root)
        if request.suite_revision != current.revision:
            raise ManagementError("Case suite changed; reload before judging", 409)
        case = next((item for item in current.cases if item.id == request.case_id), None)
        if case is None:
            raise ManagementError("Evaluation case not found", 404)
        if not request.subject.strip() or not request.answer.strip():
            raise ManagementError("Provide a subject and response")
        env = environment(root)
        reject_credentials(request.model_dump_json(), env)
        reject_credentials(request.answer, env)
        reject_credentials(request.subject, env)
        validate_model(request.model, env)
        if len(ids(root)) >= MAX_REVIEWS:
            raise ManagementError("Evaluation history is full", 409)
        if request.provider != "demo" and not request.approve_paid:
            raise ManagementError("Explicit paid-run approval is required", 403)
        c = judge_config(request.provider, request.model, case.id)
        job = judge_job(c, case, request.answer.strip())
        cost = judge_cost(root, c, job)
        if cost != request.approved_cost:
            raise ManagementError(
                "The price changed since you approved; review the new maximum", 409
            )
        judge.authorize(c, request.approve_paid, env)
        charge = spending.reserve(
            request.provider,
            cost,
            [json.dumps(job["answer"])[1:-1]],
            c["max_output_tokens"],
        )
    started = time.monotonic()
    report = judge.evaluate(c, [job], allow_paid=request.approve_paid, env=env)
    elapsed_ms = round((time.monotonic() - started) * 1000, 2)
    result = report["cases"][0]
    spending.settle(charge, result.get("error", "COMPLETED"), token_counts(result.get("usage")))
    if result["status"] in ("ERROR", "NOT_RUN"):
        raise ManagementError("Judge did not return a valid assessment; no review saved", 502)
    for row in result["results"]:
        reject_credentials(row["rationale"], env)
    assessment = JudgeAssessment(
        provider=request.provider,
        model=c["model"],
        rubric_id=c["rubric_id"],
        rubric_version=c["rubric_version"],
        pass_threshold=c["pass_threshold"],
        elapsed_ms=elapsed_ms,
        **token_counts(result.get("usage")),
        results=[
            JudgeCriterion.model_validate(
                {key: row[key] for key in ("criterion_index", "score", "rationale")}
            )
            for row in result["results"]
        ],
    )
    with edits:
        return create(
            root,
            EvaluationCreate(
                suite_revision=request.suite_revision,
                case_id=case.id,
                subject=request.subject,
                reviewer="Automated judge",
                answer=request.answer,
                scores=judge_scores(assessment),
            ),
            assessment,
        )
