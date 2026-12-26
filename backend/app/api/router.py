"""Top-level API v1 router registration."""

from fastapi import APIRouter

from app.api.v1.endpoints.agents import router as agents_router
from app.api.v1.endpoints.ai import router as ai_router
from app.api.v1.endpoints.analytics import router as analytics_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.documents import router as documents_router
from app.api.v1.endpoints.executions import checkpoints_router, router as executions_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.llm import router as llm_router
from app.api.v1.endpoints.memory import router as memory_router
from app.api.v1.endpoints.rag import eval_router, ingest_router, rag_router
from app.api.v1.endpoints.system import router as system_router
from app.api.v1.endpoints.tasks import router as tasks_router
from app.api.v1.endpoints.tools import steps_router, tools_router
from app.api.v1.endpoints.users import router as users_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(system_router)
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(tasks_router)
api_router.include_router(agents_router)
api_router.include_router(documents_router)
api_router.include_router(ingest_router)
api_router.include_router(rag_router)
api_router.include_router(eval_router)
api_router.include_router(memory_router)
api_router.include_router(analytics_router)
api_router.include_router(executions_router)
api_router.include_router(checkpoints_router)
api_router.include_router(llm_router)
api_router.include_router(ai_router)
api_router.include_router(tools_router)
api_router.include_router(steps_router)
