"""Local FastAPI service for reviewed category suggestions."""

from contextlib import asynccontextmanager
import hashlib
import logging
import os
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..core.proposals import OllamaProposer
from ..core.support_knowledge import Knowledge
from .request_store import RequestStore
from ..core import semantic_bundle
from ..version import __version__
from ..core.predict import MAX_TEXT_LENGTH, TicketPredictor
from ..core.breakdown import BreakdownRequest, preview

logger = logging.getLogger("support_ticket_ai.api")


class PredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, Field(strict=True, min_length=1, max_length=MAX_TEXT_LENGTH)]
    mode: Literal["word", "semantic"] = "word"
    check_multiple_requests: Annotated[bool, Field(strict=True)] = False

    @model_validator(mode="after")
    def check_semantic_option(self):
        if self.check_multiple_requests and self.mode != "semantic":
            raise ValueError("The separate-request check is available only in semantic mode.")
        return self

    @field_validator("text")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Ticket text cannot be blank.")
        return value.strip()


class PredictionResponse(BaseModel):
    suggested_category: str | None
    model_top_category: str
    decision: Literal["suggestion", "abstain"]
    abstention_threshold: Annotated[float, Field(gt=0, le=1)] | None
    uncalibrated_probability: Annotated[float, Field(ge=0, le=1)]
    requires_human_review: Literal[True]
    review_reason: str
    model_sha256: str
    model_mode: Literal["word", "semantic"] = "word"
    model_name: str = "Word baseline"
    scope_score: Annotated[float, Field(ge=0, le=1)] | None = None
    scope_threshold: Annotated[float, Field(gt=0, le=1)] | None = None
    input_truncated: bool = False
    multiple_request_check_enabled: bool = False
    multiple_requests_detected: bool = False
    request_check_status: str | None = None
    request_check_version: int | None = None


def create_app(model_dir: Path | None = None, semantic_model_dir: Path | None = None, requests_db: Path | None = None, proposal_model: str | None = None, proposal_evidence_mode: str = 'fragments', knowledge_base: Path | None = None) -> FastAPI:
    """Load one trusted bundle per worker at startup, not per request."""

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.proposer = None
        configured_proposal = proposal_model if proposal_model is not None else os.environ.get('SUPPORT_TICKET_PROPOSAL_MODEL')
        if configured_proposal:
            try:
                application.state.proposer = OllamaProposer(configured_proposal, evidence_mode=proposal_evidence_mode)
            except ValueError:
                logger.error('Invalid local proposal model configuration')
        application.state.support_knowledge = Knowledge()
        configured_knowledge = knowledge_base if knowledge_base is not None else os.environ.get('SUPPORT_TICKET_KNOWLEDGE_BASE')
        if configured_knowledge:
            try:
                application.state.support_knowledge = Knowledge.load(configured_knowledge)
            except (OSError, ValueError, TypeError, RecursionError):
                application.state.support_knowledge = None
                logger.error('Support knowledge configuration is invalid; chat guidance unavailable')
        application.state.request_store = None
        database = requests_db if requests_db is not None else os.environ.get("SUPPORT_TICKET_REQUESTS_DB")
        if database:
            try:
                application.state.request_store = RequestStore(Path(database))
            except Exception as error:
                logger.error("Request storage initialization failed (%s)", type(error).__name__)
        application.state.predictor = None
        application.state.semantic_predictor = None
        configured = model_dir if model_dir is not None else os.environ.get("SUPPORT_TICKET_MODEL_DIR")
        if configured:
            try:
                application.state.predictor = TicketPredictor(Path(configured))
            except Exception as error:
                # Keep paths and bundle details out of HTTP responses and logs.
                logger.error("Model initialization failed (%s)", type(error).__name__)
        semantic_configured = (semantic_model_dir if semantic_model_dir is not None else
                               os.environ.get("SUPPORT_TICKET_SEMANTIC_MODEL_DIR"))
        if semantic_configured:
            try:
                application.state.semantic_predictor = semantic_bundle.SemanticPredictor(Path(semantic_configured))
            except Exception as error:
                logger.error("Semantic initialization failed (%s)", type(error).__name__)
        yield
        application.state.request_store = None
        application.state.predictor = None
        application.state.semantic_predictor = None

    application = FastAPI(
        title="Support Ticket AI",
        version=__version__,
        description="Category suggestions requiring human review; scores are not calibrated.",
        lifespan=lifespan,
    )
    web_directory = Path(__file__).resolve().parents[1] / "web"
    # Content-address the entire module graph, including relative JS imports.
    digest = hashlib.sha256()
    for asset in sorted(web_directory.iterdir()):
        if asset.suffix in {'.html', '.css', '.js'}:
            digest.update(asset.name.encode()); digest.update(b'\0'); digest.update(asset.read_bytes())
    frontend_build = digest.hexdigest()[:16]
    application.mount(f"/assets/{frontend_build}", StaticFiles(directory=web_directory), name="versioned-assets")
    application.mount("/assets", StaticFiles(directory=web_directory), name="assets")

    if os.environ.get("SUPPORT_TICKET_REDACT_PII") == "1":
        from .privacy import RedactPII
        application.add_middleware(RedactPII)

    @application.middleware('http')
    async def fresh_workspace(request, call_next):
        response = await call_next(request)
        if request.url.path == '/' or request.url.path.startswith('/assets/') or request.url.path == '/diagnostics' or request.url.path.startswith('/requests'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @application.get('/diagnostics')
    def diagnostics():
        def identity(attribute):
            predictor = getattr(application.state, attribute, None)
            return {'loaded': predictor is not None,
                    'model_sha256': predictor.metadata.get('model_sha256') if predictor else None}
        proposer = application.state.proposer
        return {'application_version': __version__, 'frontend_build': frontend_build,
                'models': {'word': identity('predictor'), 'semantic': identity('semantic_predictor')},
                'proposals': proposer.status() if proposer else {'configured': False, 'available': False},
                'storage_available': application.state.request_store is not None,
                'human_review_required': True}

    @application.get("/", include_in_schema=False)
    def workspace():
        html = (web_directory / 'index.html').read_text(encoding='utf-8')
        html = html.replace('/assets/', f'/assets/{frontend_build}/').replace('__WORKSPACE_BUILD__', frontend_build)
        return HTMLResponse(html)

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(request, error):
        # Framework defaults can echo submitted input; return schema errors only.
        details = [{"loc": item["loc"], "msg": item["msg"], "type": item["type"]}
                   for item in error.errors()]
        return JSONResponse(status_code=422, content={"detail": details})

    def predictor_or_unavailable(mode="word"):
        attribute = "predictor" if mode == "word" else "semantic_predictor"
        predictor = getattr(application.state, attribute, None)
        if predictor is None:
            raise HTTPException(status_code=503, detail="Model is not ready.")
        return predictor

    @application.get("/healthz")
    def health():
        return {"status": "alive"}

    @application.get("/models")
    def models():
        return {"default": "word", "modes": [
            {"mode": "word", "name": "Word baseline", "available": getattr(application.state, "predictor", None) is not None},
            {"mode": "semantic", "name": "Semantic encoder + scope gate (experimental)",
             "supports_multiple_request_check": True,
             "available": getattr(application.state, "semantic_predictor", None) is not None},
        ]}

    @application.get("/readyz")
    def readiness(mode: Literal["word", "semantic"] = "word"):
        predictor = predictor_or_unavailable(mode)
        return {"status": "ready", "model_sha256": predictor.metadata["model_sha256"], "model_mode": mode}

    @application.get('/proposals/status')
    def proposal_status():
        proposer = application.state.proposer
        return proposer.status() if proposer else {'configured':False,'available':False,
            'detail':'Optional local language-model proposals are not configured.'}

    @application.post('/proposals')
    def propose_needs(body: BreakdownRequest):
        from ..core.proposals import ProposalFailure, PROMPT_VERSION
        if application.state.proposer is None:
            raise HTTPException(status_code=503,detail='Configure a local proposal model to generate needs.')
        try:
            return application.state.proposer.propose(body.text)
        except ProposalFailure as error:
            return JSONResponse(status_code=error.status,content={'detail':str(error),'code':error.code,
                'validation_code':error.validation_code,'attempts':error.attempts,'prompt_version':getattr(application.state.proposer,'prompt_version',PROMPT_VERSION),
                'evidence_mode':getattr(application.state.proposer,'evidence_mode',None)})
        except Exception as error:
            logger.error('Proposal generation failed (%s)',type(error).__name__)
            raise HTTPException(status_code=500,detail='The proposal could not be generated. No draft was applied.') from error

    @application.post("/breakdown")
    def breakdown(body: BreakdownRequest):
        """Stateless evidence fragments; works without a loaded model or database."""
        return preview(body.text)

    @application.post("/predict", response_model=PredictionResponse)
    def predict(body: PredictionRequest):
        predictor = predictor_or_unavailable(body.mode)
        try:
            if body.check_multiple_requests:
                from ..core.multi_intent import VERSION, guarded_prediction
                outcomes = guarded_prediction(body.text, predictor)
                inspection = outcomes["inspection"]
                result = {**outcomes["guarded"], "multiple_request_check_enabled": True,
                          "multiple_requests_detected": inspection["review_triggered"],
                          "request_check_status": inspection["status"], "request_check_version": VERSION}
            else:
                result = predictor.predict(body.text)
            from .privacy import review_prompt
            prompt = review_prompt(body.text)
            if prompt:
                result = {**result, "decision":"abstain", "suggested_category":None, "review_reason":prompt}
            return {**result, "model_mode": body.mode, "model_name": "Word baseline" if body.mode == "word" else "Semantic encoder + scope gate (experimental)"}
        except Exception as error:
            logger.error("Prediction failed (%s)", type(error).__name__)
            raise HTTPException(status_code=500, detail="Prediction could not be completed.") from error

    from .request_api import register_request_routes
    register_request_routes(application, predict, PredictionRequest, PredictionResponse)
    from .chat_api import register_chat_routes
    register_chat_routes(application)
    return application


app = create_app()
