import base64
import binascii
import hmac
import os
import zipfile
from datetime import date
from typing import Literal
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, HttpUrl, model_validator
from pypdf.errors import PdfReadError
from starlette.middleware.cors import CORSMiddleware

from services.api.ai_gateway import RAGGateway
from services.api.auth import (
    AccountConflictError,
    AccountRepository,
    InvalidCredentialsError,
)
from services.api.build import (
    BuildRepository,
    charge_estimate,
    history_indicators,
    portfolio_plan,
    portfolio_templates,
    replay_history,
)
from services.api.calculator import (
    capital_gains_tax_estimate,
    goal_required_sip,
    inflation_future_cost,
    lump_sum_future_value,
    retirement_corpus_target,
    sip_future_value,
)
from services.api.curriculum_updates import (
    CurriculumUpdateRepository,
    CurriculumUpdateService,
)
from services.api.history import history_response
from services.api.integrations import DataMode, IntegrationStatus
from services.api.library import (
    ExtractedPage,
    MAX_UPLOAD_BYTES,
    LibraryRepository,
    LibraryService,
    SourceDraft,
    SourceKind,
    extract_uploaded_file,
    seed_starter_library,
)
from services.api.providers import configured_market_data_provider
from services.api.research import (
    DailyResearchService,
    ResearchPublicationConfig,
    ResearchRepository,
)

app = FastAPI(title="Rbuta API", version="0.1.0")
cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "RBUTA_CORS_ORIGINS", "http://localhost:8081,http://127.0.0.1:8081"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-Library-Admin-Token"],
)
app.state.rag_gateway = RAGGateway.from_environment()
database_path = os.getenv("RBUTA_LIBRARY_DB", "./data/rbuta.sqlite3")
app.state.library_service = LibraryService(
    LibraryRepository(database_path)
)
app.state.curriculum_update_service = CurriculumUpdateService(
    CurriculumUpdateRepository(database_path)
)
if os.getenv("RBUTA_LIBRARY_SEED_SAMPLE", "true").lower() == "true":
    seed_starter_library(app.state.library_service)
    app.state.library_service.process_all_jobs()
app.state.research_service = DailyResearchService(
    app.state.library_service,
    ResearchRepository(
        os.getenv("RBUTA_RESEARCH_DB", database_path)
    ),
    config=ResearchPublicationConfig(
        allow_sample=os.getenv("RBUTA_ALLOW_SAMPLE_RESEARCH", "false").lower() == "true",
        evals_passed=os.getenv("RBUTA_RESEARCH_EVALS_PASSED", "false").lower() == "true",
        max_data_age_days=max(0, int(os.getenv("RBUTA_RESEARCH_MAX_DATA_AGE_DAYS", "3"))),
        require_recent_news=os.getenv("RBUTA_REQUIRE_RECENT_NEWS", "true").lower() == "true",
    ),
)
app.state.account_repository = AccountRepository(
    os.getenv("RBUTA_AUTH_DB", database_path)
)
app.state.build_repository = BuildRepository(
    os.getenv("RBUTA_AUTH_DB", database_path)
)


class AccountRegistration(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=1024)
    privacy_notice_version: str = Field(min_length=1, max_length=40)
    privacy_notice_accepted: bool

    @model_validator(mode="after")
    def validate_registration(self) -> "AccountRegistration":
        email = self.email.strip()
        if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
            raise ValueError("Enter a valid email address.")
        if not self.privacy_notice_accepted:
            raise ValueError("The current privacy notice must be accepted.")
        return self


class AccountLogin(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class AccountDeletion(BaseModel):
    password: str = Field(min_length=1, max_length=1024)


class PrivacyNoticeAcceptance(BaseModel):
    privacy_notice_version: str = Field(min_length=1, max_length=40)
    privacy_notice_accepted: bool


class LearningProgressUpdate(BaseModel):
    topic: str = Field(min_length=2, max_length=100)
    status: Literal["started", "completed"]

    @model_validator(mode="after")
    def validate_topic(self) -> "LearningProgressUpdate":
        if len(self.topic.strip()) < 2:
            raise ValueError("Topic must contain at least two non-space characters.")
        return self


def get_account_repository(request: Request) -> AccountRepository:
    return request.app.state.account_repository


def get_build_repository(request: Request) -> BuildRepository:
    return request.app.state.build_repository


def require_account(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> tuple[dict[str, object], str]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=401,
            detail="A bearer access token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = authorization[7:].strip()
    account = get_account_repository(request).account_for_token(token) if token else None
    if account is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return account, token


@app.get("/v1/privacy/notice")
def privacy_notice() -> dict[str, object]:
    return {
        "version": os.getenv("RBUTA_PRIVACY_NOTICE_VERSION", "2"),
        "data_collected": [
            "Email address",
            "Password verifier (the password itself is not stored)",
            "Privacy notice acceptance version and timestamp",
            "Hashed session token and session timestamps",
            "Learning topics and their progress status",
            "Virtual paper-trade orders and private Build challenge progress",
            "When enabled, learning topics and retrieved licensed excerpts are processed by the self-hosted RAG service.",
        ],
        "retention": "Account data is retained until the account is deleted. RAG prompts and generated answers are not persisted by the AI service.",
        "account_deletion": "Deleting an account removes its account, sessions, learning progress, paper trades, and Build challenge progress.",
        "shared_library": "Library sources are shared and are not owned by an account.",
        "limitations": "When AI is enabled, it uses locally hosted models and does not send prompts to an external model provider. This notice is an implementation disclosure, not legal advice or a compliance certification.",
    }


@app.post("/v1/auth/register", status_code=201)
def register_account(
    submission: AccountRegistration,
    repository: AccountRepository = Depends(get_account_repository),
) -> dict[str, object]:
    expected_version = os.getenv("RBUTA_PRIVACY_NOTICE_VERSION", "2")
    if submission.privacy_notice_version != expected_version:
        raise HTTPException(status_code=409, detail="The privacy notice has changed; review and accept the current version.")
    try:
        account = repository.create_account(
            submission.email,
            submission.password,
            submission.privacy_notice_version,
        )
        token, expires_at, _ = repository.login(submission.email, submission.password)
    except AccountConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return {
        "account": account,
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at,
    }


@app.post("/v1/auth/login")
def login_account(
    submission: AccountLogin,
    repository: AccountRepository = Depends(get_account_repository),
) -> dict[str, object]:
    try:
        token, expires_at, account = repository.login(submission.email, submission.password)
    except InvalidCredentialsError as error:
        raise HTTPException(status_code=401, detail="Invalid email or password.") from error
    return {
        "account": account,
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at,
    }


@app.get("/v1/auth/me")
def current_account(
    session: tuple[dict[str, object], str] = Depends(require_account),
) -> dict[str, object]:
    return {"account": session[0]}


@app.put("/v1/auth/privacy-notice")
def accept_privacy_notice(
    submission: PrivacyNoticeAcceptance,
    request: Request,
    session: tuple[dict[str, object], str] = Depends(require_account),
) -> dict[str, object]:
    expected_version = os.getenv("RBUTA_PRIVACY_NOTICE_VERSION", "2")
    if submission.privacy_notice_version != expected_version:
        raise HTTPException(status_code=409, detail="Review the current privacy notice before accepting it.")
    if not submission.privacy_notice_accepted:
        raise HTTPException(status_code=422, detail="The current privacy notice must be accepted.")
    account = request.app.state.account_repository.accept_privacy_notice(
        str(session[0]["id"]), expected_version
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    return {"account": account}


@app.post("/v1/auth/logout", status_code=204)
def logout_account(
    request: Request,
    session: tuple[dict[str, object], str] = Depends(require_account),
) -> Response:
    request.app.state.account_repository.revoke_token(session[1])
    return Response(status_code=204)


@app.get("/v1/auth/export")
def export_account_data(
    request: Request,
    session: tuple[dict[str, object], str] = Depends(require_account),
) -> dict[str, object]:
    export = request.app.state.account_repository.export_account(str(session[0]["id"]))
    if export is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    export["build"] = request.app.state.build_repository.export_account(str(session[0]["id"]))
    return export


@app.delete("/v1/auth/me", status_code=204)
def delete_account(
    submission: AccountDeletion,
    request: Request,
    session: tuple[dict[str, object], str] = Depends(require_account),
) -> Response:
    try:
        deleted = request.app.state.account_repository.delete_account(
            str(session[0]["id"]), submission.password
        )
    except InvalidCredentialsError as error:
        raise HTTPException(status_code=403, detail="Password confirmation failed.") from error
    if not deleted:
        raise HTTPException(status_code=404, detail="Account not found.")
    return Response(status_code=204)


class CalculatorInput(BaseModel):
    monthly_amount: float = Field(ge=0, le=10_000_000)
    annual_rate_percent: float = Field(ge=0, le=100)
    months: int = Field(ge=0, le=1200)


class LumpSumInput(BaseModel):
    principal: float = Field(ge=0, le=1_000_000_000_000)
    annual_rate_percent: float = Field(ge=0, le=100)
    years: float = Field(ge=0, le=100)


class GoalInput(BaseModel):
    goal_amount: float = Field(ge=0, le=1_000_000_000_000)
    annual_rate_percent: float = Field(ge=0, le=100)
    months: int = Field(ge=0, le=1200)


class InflationInput(BaseModel):
    amount: float = Field(ge=0, le=1_000_000_000_000)
    annual_inflation_percent: float = Field(ge=0, le=100)
    years: float = Field(ge=0, le=100)


class RetirementInput(BaseModel):
    monthly_expenses_today: float = Field(ge=0, le=10_000_000)
    years_to_retirement: float = Field(ge=0, le=80)
    years_in_retirement: float = Field(ge=1, le=80)
    annual_inflation_percent: float = Field(ge=0, le=100)
    annual_retirement_return_percent: float = Field(ge=0, le=100)


class ChargeEstimateInput(BaseModel):
    trade_value: float = Field(ge=0, le=1_000_000_000_000)
    side: Literal["buy", "sell"]
    brokerage_percent: float = Field(ge=0, le=100)
    exchange_percent: float = Field(ge=0, le=100)
    stamp_percent: float = Field(ge=0, le=100)
    transaction_tax_percent: float = Field(ge=0, le=100)
    gst_percent: float = Field(ge=0, le=100)


class TaxEstimateInput(BaseModel):
    gain: float = Field(ge=0, le=1_000_000_000_000)
    tax_rate_percent: float = Field(ge=0, le=100)
    exemption_amount: float = Field(ge=0, le=1_000_000_000_000)


class ScenarioInput(BaseModel):
    amount: float = Field(gt=0, le=10_000_000)
    start: date
    end: date
    strategy: Literal["monthly", "lump_sum"]


class PortfolioPlanInput(BaseModel):
    portfolio_id: str = Field(min_length=1, max_length=80)
    amount: float = Field(gt=0, le=1_000_000_000_000)


class PaperOrderInput(BaseModel):
    side: Literal["buy", "sell"]
    quantity: float = Field(gt=0, le=10_000)


class ChallengeCompletion(BaseModel):
    challenge_id: str = Field(min_length=1, max_length=80)


class ManualSourceSubmission(BaseModel):
    source_type: SourceKind
    title: str = Field(min_length=1, max_length=240)
    content: str | None = Field(default=None, max_length=1_000_000)
    source_url: HttpUrl | None = None
    author: str | None = Field(default=None, max_length=240)
    published_at: date | None = None
    language: str = Field(default="en", min_length=2, max_length=12)
    license_name: str | None = Field(default=None, max_length=240)
    rights_confirmed: bool = False
    trust_level: Literal["curated", "official", "educational", "news", "unreviewed"] = "unreviewed"

    @model_validator(mode="after")
    def require_content_or_url(self) -> "ManualSourceSubmission":
        if not self.content and not self.source_url:
            raise ValueError("Provide pasted content or a source URL.")
        if self.source_url and urlparse(str(self.source_url)).scheme != "https":
            raise ValueError("Source URLs must use HTTPS.")
        if self.rights_confirmed and self.content and not self.license_name:
            raise ValueError("A license name is required when confirming content rights.")
        return self


class Base64FileSubmission(BaseModel):
    source_type: SourceKind
    title: str = Field(min_length=1, max_length=240)
    filename: str = Field(min_length=1, max_length=240)
    data_base64: str = Field(min_length=1, max_length=14_000_000)
    license_name: str | None = Field(default=None, max_length=240)
    rights_confirmed: bool = False
    language: str = Field(default="en", min_length=2, max_length=12)
    author: str | None = Field(default=None, max_length=240)
    source_url: HttpUrl | None = None
    published_at: date | None = None
    trust_level: Literal["curated", "official", "educational", "news", "unreviewed"] = "unreviewed"

    @model_validator(mode="after")
    def require_license_for_rights(self) -> "Base64FileSubmission":
        if self.rights_confirmed and not self.license_name:
            raise ValueError("A license name is required when confirming content rights.")
        return self


def get_library_service(request: Request) -> LibraryService:
    return request.app.state.library_service


def get_curriculum_update_service(request: Request) -> CurriculumUpdateService:
    return request.app.state.curriculum_update_service


def get_research_service(request: Request) -> DailyResearchService:
    return request.app.state.research_service


def require_library_admin(
    token: str | None = Header(default=None, alias="X-Library-Admin-Token"),
) -> None:
    expected = os.getenv("RBUTA_LIBRARY_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="Manual library intake is not configured.")
    if token is None or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Invalid library admin token.")


def require_curriculum_sync_admin(
    token: str | None = Header(default=None, alias="X-Library-Admin-Token"),
) -> None:
    expected = os.getenv("RBUTA_LIBRARY_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="Official curriculum sync is not configured.")
    if token is None or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Invalid curriculum sync token.")


def _source_draft(
    source_type: SourceKind,
    title: str,
    language: str,
    license_name: str | None,
    rights_confirmed: bool,
    author: str | None = None,
    source_url: str | None = None,
    filename: str | None = None,
    published_at: date | None = None,
    trust_level: str = "unreviewed",
) -> SourceDraft:
    if rights_confirmed and not license_name:
        raise HTTPException(status_code=422, detail="A license name is required when confirming content rights.")
    if source_url and urlparse(source_url).scheme != "https":
        raise HTTPException(status_code=422, detail="Source URLs must use HTTPS.")
    return SourceDraft(
        source_type=source_type,
        title=title,
        license_name=license_name,
        rights_confirmed=rights_confirmed,
        language=language,
        author=author,
        source_url=source_url,
        filename=filename,
        published_at=published_at,
        trust_level=trust_level,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
def readiness(request: Request) -> dict[str, object]:
    repositories = {
        "library": request.app.state.library_service.repository,
        "accounts": request.app.state.account_repository,
        "build": request.app.state.build_repository,
        "research": request.app.state.research_service.repository,
    }
    checks: dict[str, str] = {}
    for name, repository in repositories.items():
        try:
            checks[name] = "ok" if repository.health_check() else "unavailable"
        except Exception:
            checks[name] = "unavailable"
    if any(status != "ok" for status in checks.values()):
        raise HTTPException(
            status_code=503,
            detail={"status": "not_ready", "checks": checks},
        )
    return {"status": "ready", "checks": checks}


@app.get("/v1/market/demo")
def demo_market() -> dict[str, object]:
    result = configured_market_data_provider().fetch()
    as_of = result.provenance.as_of.isoformat() if result.provenance.as_of else None
    if result.value is None:
        return {
            "data": None,
            "source": result.provenance.source,
            "mode": result.provenance.mode.value,
            "as_of": as_of,
            "status": result.status.value,
            "detail": result.detail,
        }

    if isinstance(result.value, BaseModel):
        payload = result.value.model_dump(mode="json")
    elif isinstance(result.value, dict):
        payload = dict(result.value)
    else:
        return {
            "data": None,
            "source": result.provenance.source,
            "mode": DataMode.UNAVAILABLE.value,
            "as_of": None,
            "status": IntegrationStatus.BLOCKED.value,
            "detail": "Provider returned an invalid normalized market-data record.",
        }

    payload.update(
        source=result.provenance.source,
        mode=result.provenance.mode.value,
        as_of=as_of,
        status=result.status.value,
    )
    return payload


@app.get("/v1/market/history")
def demo_market_history() -> dict[str, object]:
    return history_response()


@app.get("/v1/integrations/market-data")
def market_data_status() -> dict[str, object]:
    result = configured_market_data_provider().fetch()
    return {
        "available": result.available,
        "source": result.provenance.source,
        "mode": result.provenance.mode.value,
        "status": result.status.value,
        "as_of": result.provenance.as_of.isoformat() if result.provenance.as_of else None,
        "detail": result.detail,
    }


@app.post("/v1/library/manual")
def submit_manual_source(
    payload: ManualSourceSubmission,
    response: Response,
    _: None = Depends(require_library_admin),
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    draft = _source_draft(
        source_type=payload.source_type,
        title=payload.title,
        language=payload.language,
        license_name=payload.license_name,
        rights_confirmed=payload.rights_confirmed,
        author=payload.author,
        source_url=str(payload.source_url) if payload.source_url else None,
        published_at=payload.published_at,
        trust_level=payload.trust_level,
    )
    pages = [ExtractedPage(None, payload.content)] if payload.content else []
    source = library.ingest(draft, pages)
    response.status_code = 201 if source["status"] == "active" else 202
    return source


@app.put("/v1/library/manual/{source_type}/file")
async def upload_manual_file(
    source_type: SourceKind,
    request: Request,
    response: Response,
    title: str = Query(min_length=1, max_length=240),
    filename: str = Query(min_length=1, max_length=240),
    license_name: str | None = Query(default=None, max_length=240),
    rights_confirmed: bool = Query(default=False),
    language: str = Query(default="en", min_length=2, max_length=12),
    author: str | None = Query(default=None, max_length=240),
    source_url: str | None = Query(default=None, max_length=2048),
    published_at: date | None = Query(default=None),
    trust_level: Literal["curated", "official", "educational", "news", "unreviewed"] = Query(
        default="unreviewed"
    ),
    _: None = Depends(require_library_admin),
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    data = await request.body()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="The uploaded file exceeds the 10 MB limit.")
    if not rights_confirmed:
        draft = _source_draft(
            source_type,
            title,
            language,
            license_name,
            False,
            author,
            source_url,
            filename,
            published_at,
            trust_level,
        )
        source = library.register_url(draft)
        response.status_code = 202
        return source
    draft = _source_draft(
        source_type,
        title,
        language,
        license_name,
        True,
        author,
        source_url,
        filename,
        published_at,
        trust_level,
    )
    try:
        pages = extract_uploaded_file(filename, data)
        source = library.ingest(draft, pages)
    except (ValueError, UnicodeDecodeError, zipfile.BadZipFile, PdfReadError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    response.status_code = 201 if source["status"] == "active" else 202
    return source


@app.post("/v1/library/manual/file")
def upload_manual_file_base64(
    payload: Base64FileSubmission,
    response: Response,
    _: None = Depends(require_library_admin),
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    try:
        data = base64.b64decode(payload.data_base64, validate=True)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="The uploaded file exceeds the 10 MB limit.")
        if not payload.rights_confirmed:
            draft = _source_draft(
                payload.source_type,
                payload.title,
                payload.language,
                payload.license_name,
                False,
                payload.author,
                str(payload.source_url) if payload.source_url else None,
                payload.filename,
                payload.published_at,
                payload.trust_level,
            )
            source = library.register_url(draft)
            response.status_code = 202
            return source
        draft = _source_draft(
            payload.source_type,
            payload.title,
            payload.language,
            payload.license_name,
            True,
            payload.author,
            str(payload.source_url) if payload.source_url else None,
            payload.filename,
            payload.published_at,
            payload.trust_level,
        )
        pages = extract_uploaded_file(payload.filename, data)
        source = library.ingest(draft, pages)
    except (ValueError, UnicodeDecodeError, binascii.Error, zipfile.BadZipFile, PdfReadError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    response.status_code = 202 if source["status"] == "queued" else 201
    return source


@app.get("/v1/library/sources")
def list_library_sources(
    _: None = Depends(require_library_admin),
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    sources = library.repository.list_sources()
    return {
        "sources": sources,
        "source": "Rbuta local library catalog",
        "as_of": date.today().isoformat(),
        "mode": "live" if any(source["mode"] == "live" for source in sources) else "unavailable",
    }


@app.get("/v1/library/jobs")
def list_library_jobs(
    _: None = Depends(require_library_admin),
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    return {
        "jobs": library.repository.list_jobs(),
        "source": "Rbuta local ingestion queue",
        "as_of": date.today().isoformat(),
        "mode": "sample",
    }


@app.get("/v1/library/admin/status")
def library_admin_status(
    _: None = Depends(require_library_admin),
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    sources = library.repository.list_sources()
    connectors: list[dict[str, object]] = []
    for source_type, port, name in (
        ("book", "DocumentSource", "manual-document-library"),
        ("article", "DocumentSource", "manual-document-library"),
        ("transcript", "TranscriptSource", "manual-transcript-library"),
    ):
        matching = [source for source in sources if source["source_type"] == source_type]
        active = [source for source in matching if source["status"] == "active"]
        connector_mode = active[0]["mode"] if active else DataMode.UNAVAILABLE.value
        connectors.append(
            {
                "name": name,
                "port": port,
                "source_type": source_type,
                "mode": connector_mode,
                "status": "active" if active else "pending-access",
                "source_count": len(matching),
                "as_of": active[0]["as_of"] if active else None,
            }
        )
    return {
        "connectors": connectors,
        "source": "Rbuta integration registry and local catalog",
        "as_of": date.today().isoformat(),
        "mode": "sample",
    }


@app.post("/v1/library/jobs/process")
def process_library_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    _: None = Depends(require_library_admin),
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    jobs = library.process_all_jobs(limit)
    return {
        "jobs": jobs,
        "processed": len(jobs),
        "source": "Rbuta local ingestion worker",
        "as_of": date.today().isoformat(),
        "mode": "sample",
    }


@app.post("/v1/library/jobs/{job_id}/retry")
def retry_library_job(
    job_id: str,
    _: None = Depends(require_library_admin),
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    retried = library.repository.retry_job(job_id)
    if not retried:
        raise HTTPException(status_code=404, detail="Failed ingestion job not found.")
    return {
        "job_id": job_id,
        "status": "queued",
        "source": "Rbuta local ingestion queue",
        "as_of": date.today().isoformat(),
        "mode": "sample",
    }


@app.get("/v1/library/sources/{source_id}/chunks")
def preview_library_chunks(
    source_id: str,
    _: None = Depends(require_library_admin),
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    source = library.repository.get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Library source not found.")
    return {
        "chunks": library.repository.preview_chunks(source_id),
        "source": source.get("source_url") or source.get("filename") or f"manual-source:{source_id}",
        "as_of": source["as_of"],
        "mode": source["mode"],
    }


@app.get("/v1/library/search")
def search_library(
    q: str = Query(min_length=2, max_length=200),
    source_type: SourceKind | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    trust_level: Literal["curated", "official", "educational", "news", "unreviewed"] | None = None,
    mode: Literal["live", "sample", "unavailable"] | None = None,
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from must be on or before date_to.")
    return library.search(
        q,
        source_type,
        date_from=date_from,
        date_to=date_to,
        trust_level=trust_level,
        mode=DataMode(mode) if mode else None,
    )


@app.get("/v1/curriculum/updates")
def curriculum_updates(
    limit: int = Query(default=40, ge=1, le=100),
    service: CurriculumUpdateService = Depends(get_curriculum_update_service),
) -> dict[str, object]:
    return service.feed(limit)


@app.post("/v1/curriculum/updates/sync")
def sync_curriculum_updates(
    _: None = Depends(require_curriculum_sync_admin),
    service: CurriculumUpdateService = Depends(get_curriculum_update_service),
) -> dict[str, object]:
    try:
        return service.sync()
    except RuntimeError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@app.post("/v1/research/daily/generate")
def generate_daily_research(
    _: None = Depends(require_library_admin),
    research: DailyResearchService = Depends(get_research_service),
) -> dict[str, object]:
    return research.generate()


@app.get("/v1/research/daily/preview")
def preview_daily_research(
    _: None = Depends(require_library_admin),
    research: DailyResearchService = Depends(get_research_service),
) -> dict[str, object]:
    report = research.latest()
    if report is None:
        raise HTTPException(status_code=404, detail="No daily research draft exists yet.")
    return report


@app.get("/v1/research/daily")
def latest_published_research(
    research: DailyResearchService = Depends(get_research_service),
) -> dict[str, object]:
    report = research.latest_published()
    if report is None:
        raise HTTPException(status_code=404, detail="No approved daily research is available.")
    return report


@app.get("/v1/learn")
def learn(lang: Literal["en", "hi"] = "en") -> dict[str, object]:
    answer = (
        "मेरे पास अभी इसका कोई विश्वसनीय स्रोत नहीं है।"
        if lang == "hi"
        else "I don't have a reliable source for this yet."
    )
    return {
        "answer": answer,
        "confidence": "low",
        "sources": [],
        "as_of": None,
        "mode": "unavailable",
    }


@app.get("/v1/learn/pathway")
def learning_pathway(
    request: Request,
    topic: str = Query(min_length=2, max_length=100),
    news_only: bool = False,
    session: tuple[dict[str, object], str] = Depends(require_account),
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    normalized_topic = topic.strip()
    result = library.search(
        normalized_topic,
        SourceKind.ARTICLE if news_only else None,
        trust_level="news" if news_only else None,
    )
    progress = request.app.state.account_repository.get_learning_progress(
        str(session[0]["id"]), normalized_topic
    )
    answer = str(result["answer"])
    sources = result["sources"]
    notice_current = session[0]["privacy_notice_version"] == os.getenv(
        "RBUTA_PRIVACY_NOTICE_VERSION", "2"
    )
    generation = "retrieval-only; AI disabled, unavailable, or current notice not accepted"
    gateway: RAGGateway | None = request.app.state.rag_gateway
    if sources and gateway is not None and notice_current:
        generated = gateway.answer(
            normalized_topic,
            result["results"],
            str(session[0]["id"]),
        )
        if generated is not None:
            answer = generated.answer
            sources = generated.citations
            generation = "AI_systems local RAG; citations validated"
    return {
        "topic": normalized_topic,
        "lesson": {
            "answer": answer,
            "confidence": "medium" if sources else "low",
            "sources": sources,
            "as_of": result["as_of"],
            "mode": result["mode"],
        },
        "progress": progress,
        "generation": generation,
    }


@app.get("/v1/learn/progress")
def list_learning_progress(
    request: Request,
    session: tuple[dict[str, object], str] = Depends(require_account),
) -> dict[str, object]:
    return {
        "progress": request.app.state.account_repository.list_learning_progress(
            str(session[0]["id"])
        )
    }


@app.put("/v1/learn/progress")
def update_learning_progress(
    submission: LearningProgressUpdate,
    request: Request,
    session: tuple[dict[str, object], str] = Depends(require_account),
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    result = library.search(submission.topic.strip())
    if not result["sources"]:
        raise HTTPException(
            status_code=409,
            detail="Progress can only be recorded for a lesson with a reliable cited source.",
        )
    try:
        progress = request.app.state.account_repository.set_learning_progress(
            str(session[0]["id"]), submission.topic, submission.status
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"progress": progress}


@app.post("/v1/calculator/sip")
def calculate_sip(payload: CalculatorInput) -> dict[str, object]:
    try:
        projected_value = sip_future_value(
            payload.monthly_amount,
            payload.annual_rate_percent,
            payload.months,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "projected_value_inr": projected_value,
        "illustrative_only": True,
        "source": "Rbuta deterministic calculator (services/api/calculator.py)",
        "as_of": "2025-01-01",
        "mode": "sample",
    }


@app.post("/v1/build/calculators/lump-sum")
def calculate_lump_sum(payload: LumpSumInput) -> dict[str, object]:
    try:
        projected_value = lump_sum_future_value(
            payload.principal, payload.annual_rate_percent, payload.years
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "projected_value_inr": projected_value,
        "assumptions": payload.model_dump(),
        "illustrative_only": True,
        "source": "Rbuta deterministic calculator (services/api/calculator.py)",
        "as_of": "user-supplied assumptions; no market data",
        "mode": "sample",
    }


@app.post("/v1/build/calculators/goal")
def calculate_goal(payload: GoalInput) -> dict[str, object]:
    try:
        monthly_amount = goal_required_sip(
            payload.goal_amount, payload.annual_rate_percent, payload.months
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "required_monthly_amount_inr": monthly_amount,
        "assumptions": payload.model_dump(),
        "illustrative_only": True,
        "source": "Rbuta deterministic calculator (services/api/calculator.py)",
        "as_of": "user-supplied assumptions; no market data",
        "mode": "sample",
    }


@app.post("/v1/build/calculators/inflation")
def calculate_inflation(payload: InflationInput) -> dict[str, object]:
    try:
        future_cost = inflation_future_cost(
            payload.amount, payload.annual_inflation_percent, payload.years
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "future_cost_inr": future_cost,
        "assumptions": payload.model_dump(),
        "illustrative_only": True,
        "source": "Rbuta deterministic calculator (services/api/calculator.py)",
        "as_of": "user-supplied assumptions; no market data",
        "mode": "sample",
    }


@app.post("/v1/build/calculators/retirement")
def calculate_retirement(payload: RetirementInput) -> dict[str, object]:
    try:
        corpus = retirement_corpus_target(
            payload.monthly_expenses_today,
            payload.years_to_retirement,
            payload.years_in_retirement,
            payload.annual_inflation_percent,
            payload.annual_retirement_return_percent,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "estimated_corpus_inr": corpus,
        "method": "Expenses are inflated to retirement date, then treated as level nominal monthly withdrawals; no post-retirement inflation is applied.",
        "assumptions": payload.model_dump(),
        "illustrative_only": True,
        "source": "Rbuta deterministic calculator (services/api/calculator.py)",
        "as_of": "user-supplied assumptions; no market data",
        "mode": "sample",
    }


@app.post("/v1/build/calculators/charges")
def calculate_charges(payload: ChargeEstimateInput) -> dict[str, object]:
    try:
        result = charge_estimate(**payload.model_dump())
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        **result,
        "assumptions": payload.model_dump(),
        "illustrative_only": True,
        "source": "User-entered assumptions; not broker or tax guidance",
        "as_of": "user-supplied assumptions; no market data",
        "mode": "sample",
    }


@app.post("/v1/build/calculators/tax")
def calculate_tax(payload: TaxEstimateInput) -> dict[str, object]:
    try:
        estimated_tax = capital_gains_tax_estimate(
            payload.gain, payload.tax_rate_percent, payload.exemption_amount
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "estimated_tax_inr": estimated_tax,
        "assumptions": payload.model_dump(),
        "illustrative_only": True,
        "source": "User-entered assumptions; not tax advice",
        "as_of": "user-supplied assumptions; no market data",
        "mode": "sample",
    }


@app.get("/v1/build/portfolios")
def list_starter_portfolios() -> dict[str, object]:
    return portfolio_templates()


@app.post("/v1/build/plan")
def build_portfolio_plan(payload: PortfolioPlanInput) -> dict[str, object]:
    try:
        return portfolio_plan(payload.portfolio_id, payload.amount)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/v1/build/watchlist")
def build_watchlist() -> dict[str, object]:
    return {"items": [history_indicators()], "mode": "sample"}


@app.post("/v1/build/scenario")
def build_scenario(payload: ScenarioInput) -> dict[str, object]:
    try:
        return replay_history(payload.amount, payload.start, payload.end, payload.strategy)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/v1/build/why")
def build_why(
    topic: str = Query(min_length=2, max_length=100),
    library: LibraryService = Depends(get_library_service),
) -> dict[str, object]:
    result = library.search(topic.strip())
    return {
        "topic": topic.strip(),
        "answer": result["answer"],
        "confidence": result["confidence"],
        "sources": result["sources"],
        "as_of": result["as_of"],
        "mode": result["mode"],
        "generation": "retrieval-only; no investment recommendation",
    }


@app.get("/v1/build/paper")
def get_paper_account(
    session: tuple[dict[str, object], str] = Depends(require_account),
    repository: BuildRepository = Depends(get_build_repository),
) -> dict[str, object]:
    return repository.paper_account(str(session[0]["id"]))


@app.post("/v1/build/paper/orders")
def create_paper_order(
    payload: PaperOrderInput,
    session: tuple[dict[str, object], str] = Depends(require_account),
    repository: BuildRepository = Depends(get_build_repository),
) -> dict[str, object]:
    try:
        return repository.place_paper_order(
            str(session[0]["id"]), payload.side, payload.quantity
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/v1/build/challenges")
def list_build_challenges(
    session: tuple[dict[str, object], str] = Depends(require_account),
    repository: BuildRepository = Depends(get_build_repository),
) -> dict[str, object]:
    return repository.challenges(str(session[0]["id"]))


@app.put("/v1/build/challenges")
def complete_build_challenge(
    submission: ChallengeCompletion,
    session: tuple[dict[str, object], str] = Depends(require_account),
    repository: BuildRepository = Depends(get_build_repository),
) -> dict[str, object]:
    try:
        return repository.complete_challenge(
            str(session[0]["id"]), submission.challenge_id
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error