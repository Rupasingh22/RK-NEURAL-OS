"""Phase 4 AI Integration tests: official google-genai SDK adapter, streaming, persistence, and isolation."""

from __future__ import annotations

import json
from types import SimpleNamespace
from uuid import UUID

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.engine.llm import (
    LLMRequest,
    LLMRouter,
    _build_gemini_config,
    list_provider_descriptors,
    resolve_provider_and_model,
)
from app.models.conversation import AIConversation, AIMessage
from app.services.conversation_service import ConversationService
from tests.conftest import register_and_login


def _make_settings(**overrides) -> Settings:
    base = dict(
        database_url="postgresql+asyncpg://u:p@127.0.0.1:5432/db",
        jwt_secret_key="a" * 32,
        default_llm_provider="gemini",
        gemini_api_key=None,
        gemini_default_model="gemini-helium",
        openai_api_key=None,
        anthropic_api_key=None,
        ollama_base_url=None,
        openai_compatible_base_url=None,
        llm_max_retries=1,
        llm_retry_backoff_seconds=0.1,
    )
    base.update(overrides)
    return Settings(**base)


class _FakeGenAIUsage:
    def __init__(self, p: int, c: int, t: int) -> None:
        self.prompt_token_count = p
        self.candidates_token_count = c
        self.total_token_count = t


class _FakeGenAIModels:
    def __init__(self, response_text: str, stream_chunks: list[str]) -> None:
        self._response_text = response_text
        self._stream_chunks = stream_chunks
        self.last_model: str | None = None
        self.last_contents = None
        self.last_config = None

    async def generate_content(self, *, model: str, contents, config):
        self.last_model = model
        self.last_contents = contents
        self.last_config = config
        return SimpleNamespace(
            text=self._response_text,
            usage_metadata=_FakeGenAIUsage(12, 8, 20),
        )

    async def generate_content_stream(self, *, model: str, contents, config):
        self.last_model = model
        self.last_contents = contents
        self.last_config = config

        async def _gen():
            for idx, text in enumerate(self._stream_chunks):
                usage = (
                    _FakeGenAIUsage(10, 15, 25)
                    if idx == len(self._stream_chunks) - 1
                    else None
                )
                yield SimpleNamespace(text=text, usage_metadata=usage)

        return _gen()


class _FakeGenAIClient:
    def __init__(self, response_text: str = "Hello from Gemini", stream_chunks: list[str] | None = None) -> None:
        self.models_impl = _FakeGenAIModels(
            response_text, stream_chunks or ["Hello ", "from ", "Gemini 4!"]
        )
        self.aio = SimpleNamespace(models=self.models_impl)


def test_gemini_helium_config_omits_temperature() -> None:
    req = LLMRequest(
        system_prompt="You are RK-NEURAL OS.",
        user_prompt="Hello",
        provider="gemini",
        model="gemini-helium",
        temperature=0.8,
        max_tokens=2048,
    )
    cfg = _build_gemini_config(req)
    assert cfg.system_instruction == "You are RK-NEURAL OS."
    assert cfg.max_output_tokens == 2048
    assert cfg.temperature is None


def test_gemini_descriptor_default_model_and_resolution() -> None:
    cfg = _make_settings(gemini_api_key="test-key-not-real")
    descriptors = {d.id: d for d in list_provider_descriptors(cfg)}
    assert descriptors["gemini"].configured is True
    assert descriptors["gemini"].default_model == "gemini-helium"
    provider, model = resolve_provider_and_model(settings=cfg)
    assert provider == "gemini"
    assert model == "gemini-helium"


async def test_gemini_sdk_adapter_complete_and_stream() -> None:
    cfg = _make_settings(gemini_api_key="test-key-not-real")
    fake_client = _FakeGenAIClient(
        response_text="Gemini SDK response",
        stream_chunks=["Part ", "one ", "done."],
    )
    router = LLMRouter(settings=cfg, genai_client=fake_client)

    req = LLMRequest(
        system_prompt="System prompt",
        user_prompt="Hi",
        provider="gemini",
        model="gemini-helium",
        messages=[
            {"role": "user", "content": "First turn"},
            {"role": "assistant", "content": "First reply"},
            {"role": "user", "content": "Second turn"},
        ],
    )
    resp = await router.complete(req)
    assert resp.text == "Gemini SDK response"
    assert resp.provider == "gemini"
    assert resp.model == "gemini-helium"
    assert resp.total_tokens == 20
    assert fake_client.models_impl.last_model == "gemini-helium"
    assert len(fake_client.models_impl.last_contents) == 3

    deltas: list[str] = []
    done_chunk = None
    async for chunk in router.stream(req):
        if chunk.delta:
            deltas.append(chunk.delta)
        if chunk.done:
            done_chunk = chunk
    assert "".join(deltas) == "Part one done."
    assert done_chunk is not None
    assert done_chunk.total_tokens == 25


async def test_ai_presets_and_conversation_crud_isolation(client: AsyncClient) -> None:
    a = await register_and_login(client, "ai-crud-a@example.com")
    b = await register_and_login(client, "ai-crud-b@example.com")
    ha = {"Authorization": f"Bearer {a['tokens']['access_token']}"}
    hb = {"Authorization": f"Bearer {b['tokens']['access_token']}"}

    presets_res = await client.get("/api/v1/ai/presets", headers=ha)
    assert presets_res.status_code == 200
    presets = presets_res.json()
    assert len(presets) >= 4
    assert any(p["id"] == "general_assistant" for p in presets)

    create_res = await client.post(
        "/api/v1/ai/conversations",
        headers=ha,
        json={
            "preset_id": "software_architect",
            "model": "gemini-helium",
            "max_tokens": 2048,
        },
    )
    assert create_res.status_code == 201
    conv = create_res.json()
    conv_id = conv["id"]
    assert conv["provider"] == "gemini"
    assert conv["model"] == "gemini-helium"

    # Cross-user isolation checks
    assert (await client.get(f"/api/v1/ai/conversations/{conv_id}", headers=hb)).status_code == 404
    assert (await client.patch(f"/api/v1/ai/conversations/{conv_id}", headers=hb, json={"title": "Stolen"})).status_code == 404
    assert (await client.delete(f"/api/v1/ai/conversations/{conv_id}", headers=hb)).status_code == 404

    # Update & delete by owner
    patch_res = await client.patch(
        f"/api/v1/ai/conversations/{conv_id}",
        headers=ha,
        json={"title": "Architecture Thread"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["title"] == "Architecture Thread"

    del_res = await client.delete(f"/api/v1/ai/conversations/{conv_id}", headers=ha)
    assert del_res.status_code == 204
    assert (await client.get(f"/api/v1/ai/conversations/{conv_id}", headers=ha)).status_code == 404


async def test_ai_unconfigured_fails_closed_503(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = await register_and_login(client, "ai-503@example.com")
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}
    monkeypatch.setattr("app.services.conversation_service.get_settings", lambda: _make_settings())

    conv_res = await client.post("/api/v1/ai/conversations", headers=headers, json={})
    conv_id = conv_res.json()["id"]

    msg_res = await client.post(
        f"/api/v1/ai/conversations/{conv_id}/messages",
        headers=headers,
        json={"content": "Hello Gemini"},
    )
    assert msg_res.status_code == 503
    assert msg_res.json()["code"] == "llm_not_configured"

    stream_res = await client.post(
        f"/api/v1/ai/conversations/{conv_id}/stream",
        headers=headers,
        json={"content": "Hello Gemini"},
    )
    assert stream_res.status_code == 503
    assert stream_res.json()["code"] == "llm_not_configured"


async def test_conversation_service_streaming_persists_turns(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    session = await register_and_login(client, "ai-stream@example.com")
    from app.models.user import User
    from app.schemas.conversation import AIConversationCreate, SendMessageRequest

    user = await db_session.get(User, UUID(session["user"]["id"]))
    assert user is not None

    cfg = _make_settings(gemini_api_key="test-key-not-real")
    fake_client = _FakeGenAIClient(stream_chunks=["Streaming ", "works ", "cleanly."])
    service = ConversationService(
        db_session,
        llm_router=LLMRouter(settings=cfg, genai_client=fake_client),
        settings=cfg,
    )

    conv = await service.create_conversation(user, AIConversationCreate())
    events: list[tuple[str, dict]] = []
    async for raw_event in service.stream_message(
        user, conv.id, SendMessageRequest(content="Verify streaming persistence")
    ):
        ev_name = ""
        ev_data = {}
        for line in raw_event.strip().splitlines():
            if line.startswith("event:"):
                ev_name = line[6:].strip()
            elif line.startswith("data:"):
                ev_data = json.loads(line[5:].strip())
        if ev_name:
            events.append((ev_name, ev_data))

    names = [e[0] for e in events]
    assert names[0] == "user_message"
    assert names[1] == "start"
    assert "delta" in names
    assert names[-1] == "done"

    db_msgs = list(
        (
            await db_session.execute(
                select(AIMessage)
                .where(AIMessage.conversation_id == conv.id)
                .order_by(AIMessage.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    assert len(db_msgs) == 2
    assert db_msgs[0].role == "user"
    assert db_msgs[1].role == "assistant"
    assert db_msgs[1].content == "Streaming works cleanly."
    assert db_msgs[1].status == "completed"
    assert db_msgs[1].total_tokens == 25

    db_conv = await db_session.get(AIConversation, conv.id)
    assert db_conv is not None
    assert db_conv.total_tokens == 25
    assert db_conv.message_count == 2


async def test_gemini_stream_retries_504_and_recovers() -> None:
    attempts = 0

    class _RetryingModels:
        async def generate_content_stream(self, **_kwargs):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise RuntimeError("504 DEADLINE_EXCEEDED: Deadline expired")

            async def _gen():
                yield SimpleNamespace(text="Recovered ", usage_metadata=None)
                yield SimpleNamespace(
                    text="after retry.",
                    usage_metadata=SimpleNamespace(
                        prompt_token_count=10,
                        candidates_token_count=5,
                        total_token_count=15,
                    ),
                )

            return _gen()

    fake_client = SimpleNamespace(aio=SimpleNamespace(models=_RetryingModels()))
    cfg = _make_settings(
        gemini_api_key="test-key-not-real",
        llm_max_retries=2,
        llm_retry_backoff_seconds=0.1,
    )
    router = LLMRouter(settings=cfg, genai_client=fake_client)
    chunks = [
        c.delta
        async for c in router.stream(
            LLMRequest(
                system_prompt="Be concise.",
                user_prompt="Test 504 recovery",
                provider="gemini",
                model="gemini-helium",
            )
        )
        if not c.done
    ]
    assert attempts == 2
    assert "".join(chunks) == "Recovered after retry."


async def test_gemini_stream_exhausted_503_raises_bad_gateway() -> None:
    from app.core.exceptions import BadGatewayError

    attempts = 0

    class _Always503Models:
        async def generate_content_stream(self, **_kwargs):
            nonlocal attempts
            attempts += 1
            raise RuntimeError("503 UNAVAILABLE: high demand")

    fake_client = SimpleNamespace(aio=SimpleNamespace(models=_Always503Models()))
    cfg = _make_settings(
        gemini_api_key="test-key-not-real",
        llm_max_retries=1,
        llm_retry_backoff_seconds=0.1,
    )
    router = LLMRouter(settings=cfg, genai_client=fake_client)
    with pytest.raises(BadGatewayError):
        async for _ in router.stream(
            LLMRequest(
                system_prompt="Be concise.",
                user_prompt="Test exhausted 503",
                provider="gemini",
                model="gemini-helium",
            )
        ):
            pass
    assert attempts == 2


async def test_gemini_stream_does_not_retry_after_partial_delta() -> None:
    from app.core.exceptions import BadGatewayError

    attempts = 0

    class _PartialFailModels:
        async def generate_content_stream(self, **_kwargs):
            nonlocal attempts
            attempts += 1

            async def _gen():
                yield SimpleNamespace(text="Partial ", usage_metadata=None)
                raise RuntimeError("504 DEADLINE_EXCEEDED mid-stream")

            return _gen()

    fake_client = SimpleNamespace(aio=SimpleNamespace(models=_PartialFailModels()))
    cfg = _make_settings(
        gemini_api_key="test-key-not-real",
        llm_max_retries=2,
        llm_retry_backoff_seconds=0.1,
    )
    router = LLMRouter(settings=cfg, genai_client=fake_client)
    seen: list[str] = []
    with pytest.raises(BadGatewayError):
        async for c in router.stream(
            LLMRequest(
                system_prompt="Be concise.",
                user_prompt="Test partial failure",
                provider="gemini",
                model="gemini-helium",
            )
        ):
            if c.delta:
                seen.append(c.delta)
    assert attempts == 1
    assert seen == ["Partial "]
