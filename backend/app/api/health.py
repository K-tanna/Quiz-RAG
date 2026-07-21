from fastapi import APIRouter

from app.core.config import settings
from app.models.schemas import HealthResponse
from app.services.vector_store import vector_store

router = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check",
    tags=["health"],
)
async def health_check() -> HealthResponse:
    chroma_ok = vector_store.health_check()

    # Check Gemini key is configured (don't make a live call here)
    gemini_ok = bool(settings.GEMINI_API_KEY)

    return HealthResponse(
        status="ok" if (chroma_ok and gemini_ok) else "degraded",
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        services={
            "chromadb": "ok" if chroma_ok else "error",
            "gemini": "configured" if gemini_ok else "missing_key",
        },
    )
