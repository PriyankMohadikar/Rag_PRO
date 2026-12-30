from fastapi import APIRouter

from app.api.deps import Services
from app.schemas.api import PublicConfig

router = APIRouter(tags=["health"])


# Free uptime monitors send HEAD.
@router.head("/health", include_in_schema=False)
@router.get("/health")
async def health(services: Services) -> dict[str, str]:
    """Touches the database too, so one scheduled ping keeps both the server and a free Supabase project awake."""
    await services.pool.fetchval("select 1")
    return {"status": "ok"}


@router.get("/config")
async def config(services: Services) -> PublicConfig:
    """What the UI has to know about this server."""
    s = services.settings
    return PublicConfig(max_upload_mb=s.max_upload_mb, max_pages=s.max_pages, max_documents=s.max_uploads_per_session,
                        answer_model=s.local_llm_model or s.groq_answer_model.split("/")[-1], runs_locally=bool(s.local_llm_model))
