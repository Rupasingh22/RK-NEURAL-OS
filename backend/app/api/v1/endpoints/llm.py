"""LLM provider readiness and live connectivity probe endpoints."""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.engine.llm import (
    LLMRequest,
    LLMRouter,
    list_provider_descriptors,
    resolve_provider_and_model,
)
from app.models.user import User
from app.schemas.orchestration import (
    LLMProviderStatus,
    LLMProvidersResponse,
    LLMTestRequest,
    LLMTestResponse,
)

router = APIRouter(prefix="/llm", tags=["LLM Providers"])


@router.get(
    "/providers",
    response_model=LLMProvidersResponse,
    summary="List LLM provider readiness without exposing secrets",
)
async def get_llm_providers(
    _current_user: User = Depends(get_current_user),
) -> LLMProvidersResponse:
    settings = get_settings()
    descriptors = list_provider_descriptors(settings)
    active_provider: str | None = None
    active_model: str | None = None
    try:
        active_provider, active_model = resolve_provider_and_model(settings=settings)
    except Exception:
        pass

    return LLMProvidersResponse(
        ready=active_provider is not None,
        active_provider=active_provider,
        active_model=active_model,
        providers=[
            LLMProviderStatus(
                id=d.id,
                label=d.label,
                configured=d.configured,
                requires_api_key=d.requires_api_key,
                env_var_hint=d.env_var_hint,
                default_model=d.default_model,
                base_url=d.base_url,
            )
            for d in descriptors
        ],
    )


@router.post(
    "/test",
    response_model=LLMTestResponse,
    summary="Probe a configured LLM provider with a live minimal completion request",
)
async def test_llm_provider(
    payload: LLMTestRequest,
    _current_user: User = Depends(get_current_user),
) -> LLMTestResponse:
    settings = get_settings()
    provider, model = resolve_provider_and_model(
        preferred_provider=payload.provider,
        preferred_model=payload.model,
        settings=settings,
    )
    response = await LLMRouter(settings=settings).complete(
        LLMRequest(
            system_prompt="You are a connectivity diagnostic endpoint. Reply briefly.",
            user_prompt=payload.prompt,
            provider=provider,
            model=model,
            temperature=0.0,
            max_tokens=512,
            json_mode=False,
        )
    )
    return LLMTestResponse(
        ok=True,
        provider=response.provider,
        model=response.model,
        latency_ms=response.latency_ms,
        total_tokens=response.total_tokens,
        reply_preview=response.text.strip()[:200],
    )
