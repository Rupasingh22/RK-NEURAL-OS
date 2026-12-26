"""Configurable multi-provider LLM client with official Google Gen AI SDK, streaming, retries, and timeouts.

All API keys are loaded strictly from environment settings and never logged or
exposed in API responses. No mock or simulated completions are produced when
no provider is configured.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
import json
import logging
import random
import re
import time
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.core.exceptions import BadGatewayError, ServiceUnavailableError

logger = logging.getLogger(__name__)

SUPPORTED_PROVIDERS = (
    "gemini",
    "openai",
    "anthropic",
    "ollama",
    "openai_compatible",
)

TRANSIENT_STATUS_CODES = {408, 429, 500, 502, 503, 504}


@dataclass(frozen=True)
class ProviderDescriptor:
    """Safe, secret-free metadata describing an LLM provider's readiness."""

    id: str
    label: str
    configured: bool
    requires_api_key: bool
    env_var_hint: str
    default_model: str
    base_url: str | None


@dataclass(frozen=True)
class LLMRequest:
    """Normalized prompt request sent to any configured LLM provider."""

    system_prompt: str
    user_prompt: str
    provider: str
    model: str
    temperature: float = 0.2
    max_tokens: int = 2048
    json_mode: bool = False
    messages: list[dict[str, str]] | None = None

    def normalized_messages(self) -> list[dict[str, str]]:
        """Return multi-turn chat messages or a single user turn."""
        if self.messages:
            return self.messages
        return [{"role": "user", "content": self.user_prompt}]


@dataclass(frozen=True)
class LLMResponse:
    """Normalized completion response from an LLM provider."""

    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0
    retries_used: int = 0
    raw_meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class LLMStreamChunk:
    """Normalized streaming chunk yielded by an LLM provider."""

    delta: str = ""
    done: bool = False
    provider: str = ""
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Extract and parse the first valid JSON object from an LLM text response."""
    stripped = raw_text.strip()
    if not stripped:
        raise ValueError("LLM returned an empty response when JSON was expected")

    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, re.DOTALL)
    if fence_match:
        parsed = json.loads(fence_match.group(1))
        if isinstance(parsed, dict):
            return parsed

    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(stripped[start : end + 1])
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("Unable to extract a valid JSON object from LLM response")


def list_provider_descriptors(settings: Settings | None = None) -> list[ProviderDescriptor]:
    """Return readiness metadata for all supported providers without leaking secrets."""
    cfg = settings or get_settings()
    return [
        ProviderDescriptor(
            id="gemini",
            label="Google Gemini (google-genai SDK)",
            configured=bool(cfg.gemini_api_key and cfg.gemini_api_key.strip()),
            requires_api_key=True,
            env_var_hint="GEMINI_API_KEY",
            default_model=cfg.gemini_default_model,
            base_url=cfg.gemini_base_url,
        ),
        ProviderDescriptor(
            id="openai",
            label="OpenAI",
            configured=bool(cfg.openai_api_key and cfg.openai_api_key.strip()),
            requires_api_key=True,
            env_var_hint="OPENAI_API_KEY",
            default_model=cfg.openai_default_model,
            base_url=cfg.openai_base_url,
        ),
        ProviderDescriptor(
            id="anthropic",
            label="Anthropic Claude",
            configured=bool(cfg.anthropic_api_key and cfg.anthropic_api_key.strip()),
            requires_api_key=True,
            env_var_hint="ANTHROPIC_API_KEY",
            default_model=cfg.anthropic_default_model,
            base_url=cfg.anthropic_base_url,
        ),
        ProviderDescriptor(
            id="ollama",
            label="Ollama (Local)",
            configured=bool(cfg.ollama_base_url and cfg.ollama_base_url.strip()),
            requires_api_key=False,
            env_var_hint="OLLAMA_BASE_URL",
            default_model=cfg.ollama_default_model,
            base_url=cfg.ollama_base_url,
        ),
        ProviderDescriptor(
            id="openai_compatible",
            label="OpenAI-Compatible Endpoint",
            configured=bool(
                cfg.openai_compatible_base_url
                and cfg.openai_compatible_base_url.strip()
            ),
            requires_api_key=True,
            env_var_hint="OPENAI_COMPATIBLE_BASE_URL (+ OPENAI_COMPATIBLE_API_KEY)",
            default_model=cfg.openai_compatible_default_model,
            base_url=cfg.openai_compatible_base_url,
        ),
    ]


def _normalize_provider_hint(hint: str | None) -> str | None:
    if not hint:
        return None
    lower = hint.strip().lower()
    if lower in SUPPORTED_PROVIDERS:
        return lower
    if "openai-compat" in lower or "openrouter" in lower or "groq" in lower or "deepseek" in lower:
        return "openai_compatible"
    if "openai" in lower:
        return "openai"
    if "anthropic" in lower or "claude" in lower:
        return "anthropic"
    if "gemini" in lower or "google" in lower:
        return "gemini"
    if "ollama" in lower or "local" in lower:
        return "ollama"
    return None


def resolve_provider_and_model(
    preferred_provider: str | None = None,
    preferred_model: str | None = None,
    settings: Settings | None = None,
) -> tuple[str, str]:
    """Select an active configured provider and model, or raise 503 honestly."""
    cfg = settings or get_settings()
    descriptors = {d.id: d for d in list_provider_descriptors(cfg)}

    explicit = _normalize_provider_hint(preferred_provider)
    if explicit and explicit in descriptors and not descriptors[explicit].configured:
        desc = descriptors[explicit]
        raise ServiceUnavailableError(
            message=(
                f"LLM provider '{desc.label}' is not configured. "
                f"Set {desc.env_var_hint} in backend/.env and restart the backend."
            ),
            code="llm_not_configured",
        )

    candidates = [
        explicit,
        _normalize_provider_hint(cfg.default_llm_provider),
    ]
    chosen_id: str | None = None
    for candidate in candidates:
        if candidate and candidate in descriptors and descriptors[candidate].configured:
            chosen_id = candidate
            break

    if chosen_id is None:
        for pid in SUPPORTED_PROVIDERS:
            if descriptors[pid].configured:
                chosen_id = pid
                break

    if chosen_id is None:
        raise ServiceUnavailableError(
            message=(
                "No LLM provider is configured. Set GEMINI_API_KEY (recommended), "
                "OPENAI_API_KEY, ANTHROPIC_API_KEY, OLLAMA_BASE_URL, or "
                "OPENAI_COMPATIBLE_BASE_URL in backend/.env to enable AI generation."
            ),
            code="llm_not_configured",
        )

    desc = descriptors[chosen_id]
    model = (preferred_model or "").strip()
    if not model or "pending" in model.lower() or "staged" in model.lower():
        model = (cfg.default_llm_model or "").strip() or desc.default_model

    return chosen_id, model


def _omits_custom_temperature(model: str) -> bool:
    """Return True for Gemini models that ignore custom temperature/top_p/top_k."""
    lower = model.lower()
    return lower.startswith("gemini-helium") or lower.startswith("gemini-4")


def _build_gemini_config(req: LLMRequest) -> Any:
    """Build types.GenerateContentConfig respecting Gemini model parameter conventions."""
    from google.genai import types

    config_kwargs: dict[str, Any] = {
        "max_output_tokens": req.max_tokens,
    }
    if req.system_prompt.strip():
        config_kwargs["system_instruction"] = req.system_prompt.strip()
    if not _omits_custom_temperature(req.model):
        config_kwargs["temperature"] = req.temperature
    if req.json_mode:
        config_kwargs["response_mime_type"] = "application/json"
    return types.GenerateContentConfig(**config_kwargs)


def _build_gemini_contents(req: LLMRequest) -> list[Any]:
    """Convert normalized conversation messages into official google-genai Content objects."""
    from google.genai import types

    contents: list[Any] = []
    for msg in req.normalized_messages():
        role = msg.get("role", "user")
        text = msg.get("content", "")
        if not text:
            continue
        if role == "assistant":
            gemini_role = "model"
        elif role == "system":
            continue
        else:
            gemini_role = "user"
        contents.append(
            types.Content(
                role=gemini_role,
                parts=[types.Part.from_text(text=text)],
            )
        )
    if not contents:
        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=req.user_prompt)],
            )
        )
    return contents


def _extract_gemini_usage(response_obj: Any) -> tuple[int, int, int]:
    """Safely extract prompt/completion/total token counts from google-genai usage metadata."""
    usage = getattr(response_obj, "usage_metadata", None)
    if usage is None:
        return 0, 0, 0
    prompt_t = int(getattr(usage, "prompt_token_count", 0) or 0)
    comp_t = int(getattr(usage, "candidates_token_count", 0) or 0)
    total_t = int(getattr(usage, "total_token_count", 0) or (prompt_t + comp_t))
    return prompt_t, comp_t, total_t


def _is_transient_sdk_error(exc: Exception) -> bool:
    """Detect transient Gemini SDK errors (429, 500, 503, 504, timeouts) for retry."""
    msg = str(exc).lower()
    if any(tok in msg for tok in ("429", "500", "502", "503", "504", "timeout", "deadline", "unavailable", "rate limit", "resource exhausted")):
        return True
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    return isinstance(status_code, int) and status_code in TRANSIENT_STATUS_CODES


class LLMRouter:
    """Async multi-provider LLM client with official Google Gen AI SDK and streaming."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        genai_client: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.transport = transport
        self.genai_client = genai_client

    def _create_genai_client(self) -> Any:
        """Instantiate an official google.genai.Client using env-loaded API key."""
        if self.genai_client is not None:
            return self.genai_client
        if not self.settings.gemini_api_key or not self.settings.gemini_api_key.strip():
            raise ServiceUnavailableError(
                "GEMINI_API_KEY is not configured. Add it to backend/.env and restart.",
                code="llm_not_configured",
            )
        from google import genai
        from google.genai import types

        timeout_ms = int(self.settings.llm_request_timeout_seconds * 1000)
        http_opts = types.HttpOptions(timeout=timeout_ms)
        return genai.Client(
            api_key=self.settings.gemini_api_key.strip(),
            http_options=http_opts,
        )

    async def complete(
        self,
        request: LLMRequest,
        on_retry: Callable[[int, str], Awaitable[None]] | None = None,
    ) -> LLMResponse:
        """Execute a completion request with transient-error retries and timeouts."""
        max_retries = self.settings.llm_max_retries
        backoff = self.settings.llm_retry_backoff_seconds
        timeout = httpx.Timeout(self.settings.llm_request_timeout_seconds)

        last_error: str = "Unknown provider error"
        async with httpx.AsyncClient(timeout=timeout, transport=self.transport) as client:
            for attempt in range(max_retries + 1):
                started = time.perf_counter()
                try:
                    response = await self._dispatch(client, request)
                    elapsed_ms = int((time.perf_counter() - started) * 1000)
                    return LLMResponse(
                        text=response.text,
                        provider=response.provider,
                        model=response.model,
                        prompt_tokens=response.prompt_tokens,
                        completion_tokens=response.completion_tokens,
                        total_tokens=response.total_tokens,
                        latency_ms=elapsed_ms,
                        retries_used=attempt,
                        raw_meta=response.raw_meta,
                    )
                except ServiceUnavailableError:
                    raise
                except httpx.HTTPStatusError as exc:
                    status_code = exc.response.status_code
                    body_snippet = exc.response.text[:300]
                    last_error = f"{request.provider} HTTP {status_code}: {body_snippet}"
                    if status_code in TRANSIENT_STATUS_CODES and attempt < max_retries:
                        if on_retry:
                            await on_retry(attempt + 1, last_error)
                        await asyncio.sleep(backoff * (2**attempt))
                        continue
                    raise BadGatewayError(
                        message=f"LLM provider request failed ({last_error})",
                        code="provider_http_error",
                    ) from exc
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_error = f"{request.provider} transport error: {exc}"
                    if attempt < max_retries:
                        if on_retry:
                            await on_retry(attempt + 1, last_error)
                        await asyncio.sleep(backoff * (2**attempt))
                        continue
                    raise BadGatewayError(
                        message=f"LLM provider unreachable ({last_error})",
                        code="provider_unreachable",
                    ) from exc
                except (KeyError, IndexError, ValueError) as exc:
                    raise BadGatewayError(
                        message=f"Malformed response from LLM provider '{request.provider}': {exc}",
                        code="provider_malformed_response",
                    ) from exc
                except Exception as exc:
                    last_error = f"{request.provider} error: {exc}"
                    if _is_transient_sdk_error(exc) and attempt < max_retries:
                        if on_retry:
                            await on_retry(attempt + 1, last_error)
                        await asyncio.sleep(backoff * (2**attempt))
                        continue
                    raise BadGatewayError(
                        message=f"LLM provider request failed ({last_error})",
                        code="provider_error",
                    ) from exc

        raise BadGatewayError(
            message=f"LLM provider request exhausted retries: {last_error}",
            code="provider_retries_exhausted",
        )

    async def stream(self, request: LLMRequest) -> AsyncIterator[LLMStreamChunk]:
        """Yield real token-by-token chunks from the configured LLM provider."""
        started = time.perf_counter()

        if request.provider == "gemini" and self.transport is None:
            client = self._create_genai_client()
            config = _build_gemini_config(request)
            contents = _build_gemini_contents(request)
            max_retries = self.settings.llm_max_retries
            backoff = self.settings.llm_retry_backoff_seconds
            prompt_tokens = 0
            completion_tokens = 0
            total_tokens = 0
            emitted_any = False

            for attempt in range(max_retries + 1):
                try:
                    response_stream = await asyncio.wait_for(
                        client.aio.models.generate_content_stream(
                            model=request.model,
                            contents=contents,
                            config=config,
                        ),
                        timeout=self.settings.llm_request_timeout_seconds,
                    )
                    async for chunk in response_stream:
                        text = getattr(chunk, "text", None) or ""
                        p_t, c_t, t_t = _extract_gemini_usage(chunk)
                        if p_t or c_t or t_t:
                            prompt_tokens, completion_tokens, total_tokens = p_t, c_t, t_t
                        if text:
                            emitted_any = True
                            yield LLMStreamChunk(
                                delta=text,
                                done=False,
                                provider="gemini",
                                model=request.model,
                            )
                    break
                except ServiceUnavailableError:
                    raise
                except asyncio.TimeoutError as exc:
                    if not emitted_any and attempt < max_retries:
                        delay = backoff * (2**attempt) + random.uniform(0.0, 0.35)
                        logger.warning(
                            "Gemini stream timed out (attempt %d/%d); retrying in %.2fs",
                            attempt + 1,
                            max_retries + 1,
                            delay,
                        )
                        await asyncio.sleep(delay)
                        continue
                    raise BadGatewayError(
                        message=(
                            f"Gemini request timed out after {self.settings.llm_request_timeout_seconds}s "
                            "(the provider is temporarily slow or overloaded). Please retry."
                        ),
                        code="provider_timeout",
                    ) from exc
                except Exception as exc:
                    if not emitted_any and _is_transient_sdk_error(exc) and attempt < max_retries:
                        delay = backoff * (2**attempt) + random.uniform(0.0, 0.35)
                        logger.warning(
                            "Transient Gemini stream error (attempt %d/%d): %s; retrying in %.2fs",
                            attempt + 1,
                            max_retries + 1,
                            str(exc)[:180],
                            delay,
                        )
                        await asyncio.sleep(delay)
                        continue
                    raise BadGatewayError(
                        message=f"Gemini streaming request failed: {exc}",
                        code="provider_stream_error",
                    ) from exc

            elapsed_ms = int((time.perf_counter() - started) * 1000)
            yield LLMStreamChunk(
                delta="",
                done=True,
                provider="gemini",
                model=request.model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                latency_ms=elapsed_ms,
            )
            return

        if request.provider in {"openai", "openai_compatible"}:
            async for chunk in self._stream_openai_compat(request, started):
                yield chunk
            return

        # Fallback for other providers: invoke complete() and emit final text once.
        resp = await self.complete(request)
        if resp.text:
            yield LLMStreamChunk(
                delta=resp.text,
                done=False,
                provider=resp.provider,
                model=resp.model,
            )
        yield LLMStreamChunk(
            delta="",
            done=True,
            provider=resp.provider,
            model=resp.model,
            prompt_tokens=resp.prompt_tokens,
            completion_tokens=resp.completion_tokens,
            total_tokens=resp.total_tokens,
            latency_ms=resp.latency_ms,
        )

    async def _stream_openai_compat(
        self, request: LLMRequest, started: float
    ) -> AsyncIterator[LLMStreamChunk]:
        base_url = (
            self.settings.openai_base_url
            if request.provider == "openai"
            else (self.settings.openai_compatible_base_url or "")
        )
        api_key = (
            self.settings.openai_api_key
            if request.provider == "openai"
            else self.settings.openai_compatible_api_key
        )
        if not base_url:
            raise ServiceUnavailableError(
                "OpenAI-compatible base URL is not configured",
                code="llm_not_configured",
            )
        url = f"{base_url.rstrip('/')}/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_key and api_key.strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"

        chat_messages = []
        if request.system_prompt.strip():
            chat_messages.append({"role": "system", "content": request.system_prompt})
        chat_messages.extend(request.normalized_messages())

        payload: dict[str, Any] = {
            "model": request.model,
            "messages": chat_messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": True,
        }
        timeout = httpx.Timeout(self.settings.llm_request_timeout_seconds)
        async with httpx.AsyncClient(timeout=timeout, transport=self.transport) as client:
            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        data = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    choices = data.get("choices") or []
                    if choices:
                        delta = (choices[0].get("delta") or {}).get("content") or ""
                        if delta:
                            yield LLMStreamChunk(
                                delta=delta,
                                done=False,
                                provider=request.provider,
                                model=request.model,
                            )

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        yield LLMStreamChunk(
            delta="",
            done=True,
            provider=request.provider,
            model=request.model,
            latency_ms=elapsed_ms,
        )

    async def _dispatch(
        self, client: httpx.AsyncClient, req: LLMRequest
    ) -> LLMResponse:
        if req.provider == "gemini":
            # Use mock HTTP transport ONLY if explicitly injected by unit tests.
            if self.transport is not None and self.genai_client is None:
                return await self._call_gemini_http(client, req)
            return await self._call_gemini_sdk(req)
        if req.provider == "openai":
            return await self._call_openai_compat(
                client=client,
                req=req,
                base_url=self.settings.openai_base_url,
                api_key=self.settings.openai_api_key,
            )
        if req.provider == "openai_compatible":
            if not self.settings.openai_compatible_base_url:
                raise ServiceUnavailableError(
                    "OPENAI_COMPATIBLE_BASE_URL is not configured",
                    code="llm_not_configured",
                )
            return await self._call_openai_compat(
                client=client,
                req=req,
                base_url=self.settings.openai_compatible_base_url,
                api_key=self.settings.openai_compatible_api_key,
            )
        if req.provider == "anthropic":
            return await self._call_anthropic(client, req)
        if req.provider == "ollama":
            return await self._call_ollama(client, req)

        raise ServiceUnavailableError(
            f"Unsupported LLM provider '{req.provider}'",
            code="llm_unsupported_provider",
        )

    async def _call_gemini_sdk(self, req: LLMRequest) -> LLMResponse:
        """Invoke Google Gemini using the official google-genai async SDK."""
        client = self._create_genai_client()
        config = _build_gemini_config(req)
        contents = _build_gemini_contents(req)
        response = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=req.model,
                contents=contents,
                config=config,
            ),
            timeout=self.settings.llm_request_timeout_seconds,
        )
        text = getattr(response, "text", None) or ""
        prompt_t, comp_t, total_t = _extract_gemini_usage(response)
        return LLMResponse(
            text=text,
            provider="gemini",
            model=req.model,
            prompt_tokens=prompt_t,
            completion_tokens=comp_t,
            total_tokens=total_t,
            raw_meta={"sdk": "google-genai"},
        )

    async def _call_gemini_http(
        self, client: httpx.AsyncClient, req: LLMRequest
    ) -> LLMResponse:
        if not self.settings.gemini_api_key:
            raise ServiceUnavailableError(
                "GEMINI_API_KEY is not configured", code="llm_not_configured"
            )
        url = (
            f"{self.settings.gemini_base_url.rstrip('/')}"
            f"/v1beta/models/{req.model}:generateContent"
        )
        params = {"key": self.settings.gemini_api_key.strip()}
        gen_cfg: dict[str, Any] = {"maxOutputTokens": req.max_tokens}
        if not _omits_custom_temperature(req.model):
            gen_cfg["temperature"] = req.temperature
        if req.json_mode:
            gen_cfg["responseMimeType"] = "application/json"
        contents = [
            {
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [{"text": m["content"]}],
            }
            for m in req.normalized_messages()
            if m.get("role") != "system" and m.get("content")
        ]
        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": req.system_prompt}]},
            "contents": contents,
            "generationConfig": gen_cfg,
        }
        resp = await client.post(url, params=params, json=payload)
        resp.raise_for_status()
        data = resp.json()
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        usage = data.get("usageMetadata") or {}
        prompt_t = int(usage.get("promptTokenCount") or 0)
        comp_t = int(usage.get("candidatesTokenCount") or 0)
        total_t = int(usage.get("totalTokenCount") or (prompt_t + comp_t))
        return LLMResponse(
            text=text,
            provider=req.provider,
            model=req.model,
            prompt_tokens=prompt_t,
            completion_tokens=comp_t,
            total_tokens=total_t,
        )

    async def _call_openai_compat(
        self,
        client: httpx.AsyncClient,
        req: LLMRequest,
        base_url: str,
        api_key: str | None,
    ) -> LLMResponse:
        url = f"{base_url.rstrip('/')}/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_key and api_key.strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"

        chat_messages = []
        if req.system_prompt.strip():
            chat_messages.append({"role": "system", "content": req.system_prompt})
        chat_messages.extend(req.normalized_messages())

        payload: dict[str, Any] = {
            "model": req.model,
            "messages": chat_messages,
            "temperature": req.temperature,
            "max_tokens": req.max_tokens,
        }
        if req.json_mode and req.provider == "openai":
            payload["response_format"] = {"type": "json_object"}

        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        prompt_t = int(usage.get("prompt_tokens") or 0)
        comp_t = int(usage.get("completion_tokens") or 0)
        total_t = int(usage.get("total_tokens") or (prompt_t + comp_t))
        return LLMResponse(
            text=text if isinstance(text, str) else str(text),
            provider=req.provider,
            model=data.get("model") or req.model,
            prompt_tokens=prompt_t,
            completion_tokens=comp_t,
            total_tokens=total_t,
        )

    async def _call_anthropic(
        self, client: httpx.AsyncClient, req: LLMRequest
    ) -> LLMResponse:
        if not self.settings.anthropic_api_key:
            raise ServiceUnavailableError(
                "ANTHROPIC_API_KEY is not configured", code="llm_not_configured"
            )
        url = f"{self.settings.anthropic_base_url.rstrip('/')}/v1/messages"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.settings.anthropic_api_key.strip(),
            "anthropic-version": "2023-06-01",
        }
        msgs = [
            {"role": m["role"], "content": m["content"]}
            for m in req.normalized_messages()
            if m.get("role") in {"user", "assistant"} and m.get("content")
        ]
        payload: dict[str, Any] = {
            "model": req.model,
            "system": req.system_prompt,
            "messages": msgs,
            "temperature": min(max(req.temperature, 0.0), 1.0),
            "max_tokens": req.max_tokens,
        }
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        blocks = data.get("content") or []
        text_parts = [b.get("text", "") for b in blocks if b.get("type") == "text"]
        usage = data.get("usage") or {}
        prompt_t = int(usage.get("input_tokens") or 0)
        comp_t = int(usage.get("output_tokens") or 0)
        return LLMResponse(
            text="".join(text_parts),
            provider=req.provider,
            model=data.get("model") or req.model,
            prompt_tokens=prompt_t,
            completion_tokens=comp_t,
            total_tokens=prompt_t + comp_t,
        )

    async def _call_ollama(
        self, client: httpx.AsyncClient, req: LLMRequest
    ) -> LLMResponse:
        if not self.settings.ollama_base_url:
            raise ServiceUnavailableError(
                "OLLAMA_BASE_URL is not configured", code="llm_not_configured"
            )
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"
        chat_messages = []
        if req.system_prompt.strip():
            chat_messages.append({"role": "system", "content": req.system_prompt})
        chat_messages.extend(req.normalized_messages())

        payload: dict[str, Any] = {
            "model": req.model,
            "stream": False,
            "messages": chat_messages,
            "options": {
                "temperature": req.temperature,
                "num_predict": req.max_tokens,
            },
        }
        if req.json_mode:
            payload["format"] = "json"
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        text = data["message"]["content"]
        prompt_t = int(data.get("prompt_eval_count") or 0)
        comp_t = int(data.get("eval_count") or 0)
        return LLMResponse(
            text=text,
            provider=req.provider,
            model=data.get("model") or req.model,
            prompt_tokens=prompt_t,
            completion_tokens=comp_t,
            total_tokens=prompt_t + comp_t,
        )
