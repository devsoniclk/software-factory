"""Main FastAPI application: registers all routers, CORS, lifespan, security middleware."""
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from backend.config.settings import settings
from backend.models.engine import init_db
from backend.api.middleware import SecurityHeadersMiddleware, RequestSizeLimitMiddleware, APIKeyAuthMiddleware


async def _cache_eviction_loop():
    """Periodically evict expired cache entries (every 10 minutes)."""
    from backend.services.token_engine import token_engine
    import logging
    log = logging.getLogger(__name__)
    while True:
        await asyncio.sleep(600)
        evicted = token_engine.evict_expired()
        if evicted:
            log.info("Token cache: evicted %d expired entries", evicted)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    from backend.models.engine import AsyncSessionLocal
    from backend.seeds.templates import seed_templates
    async with AsyncSessionLocal() as db:
        await seed_templates(db)
        from backend.api.plugins import seed_builtin_plugins
        await seed_builtin_plugins(db)

    # Start background cache eviction
    eviction_task = asyncio.create_task(_cache_eviction_loop())

    yield

    eviction_task.cancel()
    # Shutdown: close persistent HTTP client
    from backend.services.llm_client import llm_client
    await llm_client.close()


app = FastAPI(
    title="1024 Studio",
    description="AI-native SDLC platform: local, free, open-source",
    version="0.1.0",
    lifespan=lifespan,
    # Disable automatic OpenAPI docs in production-like environments
    docs_url="/docs" if settings.debug else None,
    redoc_url=None,
)

# ── API key authentication (all non-exempt routes) ────────────────────────────
app.add_middleware(APIKeyAuthMiddleware, api_key=settings.api_key)

# ── Request body size limit (2 MB; artifact uploads have their own cap) ───────
from backend.api.artifacts_api import MAX_ARTIFACT_BYTES
app.add_middleware(
    RequestSizeLimitMiddleware,
    max_bytes=2 * 1024 * 1024,
    # The upload route stops at MAX_ARTIFACT_BYTES of file data; leave room
    # for the multipart framing and the description field around it.
    path_limits={"/artifacts/project/": MAX_ARTIFACT_BYTES + 256 * 1024},
)

# ── CORS: explicit allowlist only — never use "*" with credentials ────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,   # explicit list, no wildcard
    allow_credentials=False,               # credentials don't apply to localhost API
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept", "X-API-Key"],
    expose_headers=[],
    max_age=600,
)

# ── Host header check (outermost — runs before auth, CORS and routing) ────────
# CORS and the loopback check on /health/api-key both trust the request to be
# what it claims. A page whose domain resolves to 127.0.0.1 (DNS rebinding) is
# same-origin with this API, reaches it from 127.0.0.1 and could read the API
# key. Its requests still carry its own domain in Host, so refuse them here.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

# ── Security headers (outermost — so the 400, 401 and 413 answers that the ────
# middleware above gives without reaching a route get them as well) ──────────
app.add_middleware(SecurityHeadersMiddleware)

# ── Routers ───────────────────────────────────────────────────────────────────
from backend.api.health import router as health_router
from backend.api.projects import router as projects_router
from backend.api.requirements import router as requirements_router
from backend.api.blueprints import router as blueprints_router
from backend.api.work_orders import router as work_orders_router, project_wo_router
from backend.api.feedback import router as feedback_router
from backend.api.tests_api import router as tests_router
from backend.api.audit import router as audit_router
from backend.api.knowledge_graph import router as kg_router
from backend.api.ai_endpoints import router as ai_router
from backend.api.ollama_manager import router as ollama_router
from backend.api.export import router as export_router
from backend.api.referrals import router as referrals_router
from backend.api.token_usage import router as token_usage_router
from backend.api.versions import router as versions_router
from backend.api.plugins import router as plugins_router
from backend.api.templates import router as templates_router
from backend.api.analytics import router as analytics_router
from backend.api.er_diagram import router as er_diagram_router

app.include_router(health_router)
app.include_router(projects_router)
app.include_router(requirements_router)
app.include_router(blueprints_router)
app.include_router(work_orders_router)
app.include_router(project_wo_router)
app.include_router(feedback_router)
app.include_router(tests_router)
app.include_router(audit_router)
app.include_router(kg_router)
app.include_router(ai_router)
app.include_router(ollama_router)
app.include_router(export_router)
app.include_router(referrals_router)
app.include_router(token_usage_router)
app.include_router(versions_router)
app.include_router(plugins_router)
app.include_router(templates_router)
app.include_router(analytics_router)
app.include_router(er_diagram_router)

from backend.api.code_index import router as code_index_router
from backend.api.drift import router as drift_router
from backend.api.mcp_server import router as mcp_router
app.include_router(code_index_router)
app.include_router(drift_router)
app.include_router(mcp_router)

from backend.api.simulator import router as simulator_router
from backend.api.qa_flows import router as qa_flows_router
from backend.api.live_assist import router as live_assist_router
app.include_router(simulator_router)
app.include_router(qa_flows_router)
app.include_router(live_assist_router)

from backend.api.config_api import router as config_router
from backend.api.artifacts_api import router as artifacts_router
from backend.api.hooks_api import router as hooks_router
from backend.api.notifications_api import router as notifications_router
from backend.api.feedback_themes_api import router as feedback_themes_router
from backend.api.lifecycle_api import router as lifecycle_router
from backend.api.external_keys_api import router as external_keys_router
from backend.api.reporting_api import router as reporting_router
app.include_router(config_router)
app.include_router(artifacts_router)
app.include_router(hooks_router)
app.include_router(notifications_router)
app.include_router(feedback_themes_router)
app.include_router(lifecycle_router)
app.include_router(external_keys_router)
app.include_router(reporting_router)

from backend.api.comments_api import router as comments_router, flag_router
from backend.api.tracked_changes_api import router as tracked_changes_router
from backend.api.search_api import router as search_router
from backend.api.agent_chat_api import router as agent_chat_router
from backend.api.wo_extras_api import router as wo_extras_router
from backend.api.mindmap_api import router as mindmap_router
app.include_router(comments_router)
app.include_router(flag_router)
app.include_router(tracked_changes_router)
app.include_router(search_router)
app.include_router(agent_chat_router)
app.include_router(wo_extras_router)
app.include_router(mindmap_router)
