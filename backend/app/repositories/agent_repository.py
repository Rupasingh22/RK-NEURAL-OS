"""Agent and AgentConfiguration repository."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.agent import Agent, AgentConfiguration

DEFAULT_AGENT_PROFILES = [
    {
        "role_key": "planner",
        "codename": "PLAN-01",
        "name": "Planner Agent",
        "role_title": "Strategic Decomposition & DAG Architect",
        "description": (
            "Decomposes high-level objectives into deterministic execution graphs, "
            "dependency milestones, and agent handoff contracts."
        ),
        "capabilities": [
            "Goal Decomposition",
            "Dependency Mapping",
            "Stage Sequencing",
            "Constraint Validation",
        ],
        "model_slot": "Reasoning Tier (Staged for Phase 4)",
        "temperature": 0.2,
        "max_tokens": 4096,
        "concurrency_limit": 3,
        "tool_access": {
            "knowledge_search": True,
            "memory_read_write": True,
            "code_sandbox": False,
            "external_connectors": False,
        },
    },
    {
        "role_key": "research",
        "codename": "RSRCH-02",
        "name": "Research Agent",
        "role_title": "Corpus Retrieval & Evidence Synthesis",
        "description": (
            "Queries indexed Knowledge Hub corpora, extracts verifiable citations, "
            "and compiles structured evidence briefs."
        ),
        "capabilities": [
            "Semantic Retrieval",
            "Citation Extraction",
            "Cross-Document Synthesis",
            "Source Ranking",
        ],
        "model_slot": "Retrieval Tier (Staged for Phase 4)",
        "temperature": 0.1,
        "max_tokens": 8192,
        "concurrency_limit": 5,
        "tool_access": {
            "knowledge_search": True,
            "memory_read_write": True,
            "code_sandbox": False,
            "external_connectors": True,
        },
    },
    {
        "role_key": "analysis",
        "codename": "ANLYT-03",
        "name": "Analysis Agent",
        "role_title": "Quantitative & Structural Evaluation",
        "description": (
            "Evaluates retrieved evidence, performs comparative trade-off modeling, "
            "and surfaces risks and quantitative patterns."
        ),
        "capabilities": [
            "Comparative Modeling",
            "Anomaly Detection",
            "Risk Scoring",
            "Structured Reasoning",
        ],
        "model_slot": "Analytical Tier (Staged for Phase 4)",
        "temperature": 0.15,
        "max_tokens": 6144,
        "concurrency_limit": 4,
        "tool_access": {
            "knowledge_search": True,
            "memory_read_write": True,
            "code_sandbox": True,
            "external_connectors": False,
        },
    },
    {
        "role_key": "writer",
        "codename": "SYNTH-04",
        "name": "Writer Agent",
        "role_title": "Technical Specification & Executive Authoring",
        "description": (
            "Transforms verified analytical findings into cohesive engineering "
            "specifications, briefs, and structured artifacts."
        ),
        "capabilities": [
            "Technical Authoring",
            "Schema Formatting",
            "Executive Summarization",
            "Citation Binding",
        ],
        "model_slot": "Synthesis Tier (Staged for Phase 4)",
        "temperature": 0.4,
        "max_tokens": 8192,
        "concurrency_limit": 4,
        "tool_access": {
            "knowledge_search": True,
            "memory_read_write": True,
            "code_sandbox": False,
            "external_connectors": False,
        },
    },
    {
        "role_key": "verification",
        "codename": "VERIF-05",
        "name": "Verification Agent",
        "role_title": "Policy Gate & Factual Integrity Auditor",
        "description": (
            "Audits final outputs against source evidence, schema constraints, "
            "and enterprise safety policies prior to release."
        ),
        "capabilities": [
            "Claim Verification",
            "Schema Compliance",
            "Hallucination Guard",
            "Policy Gatekeeping",
        ],
        "model_slot": "Audit Tier (Gemini)",
        "temperature": 0.0,
        "max_tokens": 4096,
        "concurrency_limit": 6,
        "tool_access": {
            "knowledge_search": True,
            "memory_read_write": False,
            "code_sandbox": True,
            "external_connectors": False,
        },
    },
    {
        "role_key": "coordinator",
        "codename": "COORD-00",
        "name": "Coordinator Agent",
        "role_title": "Dynamic Routing & Multi-Agent Supervisor",
        "description": (
            "Selects the optimal agent graph path per task intent, supervises handoffs, "
            "enforces hop limits, and coordinates parallel specialist stages."
        ),
        "capabilities": [
            "Dynamic Routing",
            "Budget Enforcement",
            "Graph Supervision",
            "Parallel Dispatch",
        ],
        "model_slot": "Coordinator Tier (Gemini)",
        "temperature": 0.1,
        "max_tokens": 4096,
        "concurrency_limit": 4,
        "tool_access": {
            "knowledge_search": True,
            "memory_read_write": True,
            "code_sandbox": False,
            "external_connectors": False,
        },
    },
    {
        "role_key": "reasoning",
        "codename": "REAS-06",
        "name": "Reasoning Agent",
        "role_title": "Deep Multi-Step Logic & Hypothesis Evaluation",
        "description": (
            "Performs structured chain-of-thought decomposition, constraint verification, "
            "and counterfactual testing on complex analytical or design problems."
        ),
        "capabilities": [
            "Multi-Step Deduction",
            "Constraint Solving",
            "Counterfactual Analysis",
            "Edge-Case Discovery",
        ],
        "model_slot": "Reasoning Tier (Gemini)",
        "temperature": 0.15,
        "max_tokens": 8192,
        "concurrency_limit": 3,
        "tool_access": {
            "knowledge_search": True,
            "memory_read_write": True,
            "code_sandbox": False,
            "external_connectors": False,
        },
    },
    {
        "role_key": "coding",
        "codename": "CODE-07",
        "name": "Coding Agent",
        "role_title": "Code Architecture & Implementation Specialist",
        "description": (
            "Produces typed, secure, production-ready code proposals, diffs, and unit "
            "test plans without executing arbitrary OS commands."
        ),
        "capabilities": [
            "Code Synthesis",
            "Refactoring Plans",
            "API Design",
            "Test Generation",
        ],
        "model_slot": "Coding Tier (Gemini)",
        "temperature": 0.1,
        "max_tokens": 8192,
        "concurrency_limit": 3,
        "tool_access": {
            "knowledge_search": True,
            "memory_read_write": True,
            "code_sandbox": True,
            "external_connectors": False,
        },
    },
    {
        "role_key": "execution",
        "codename": "EXEC-08",
        "name": "Execution Agent",
        "role_title": "Sandboxed Action & Dry-Run Planner",
        "description": (
            "Validates structured execution steps in an isolated dry-run mode. "
            "Never runs unrestricted shell commands or external actions without operator approval."
        ),
        "capabilities": [
            "Dry-Run Validation",
            "Safety Gate Checks",
            "Action Plan Packaging",
            "Audit Logging",
        ],
        "model_slot": "Execution Tier (Gemini)",
        "temperature": 0.0,
        "max_tokens": 4096,
        "concurrency_limit": 2,
        "tool_access": {
            "knowledge_search": True,
            "memory_read_write": False,
            "code_sandbox": True,
            "external_connectors": False,
        },
    },
    {
        "role_key": "memory",
        "codename": "MEM-09",
        "name": "Memory Agent",
        "role_title": "Long-Term Knowledge & Context Curator",
        "description": (
            "Curates user-isolated durable memories from verified multi-agent runs "
            "and manages cross-task semantic recall."
        ),
        "capabilities": [
            "Fact Extraction",
            "Deduplication",
            "Context Recall",
            "Retention Scoring",
        ],
        "model_slot": "Memory Tier (Gemini)",
        "temperature": 0.1,
        "max_tokens": 4096,
        "concurrency_limit": 4,
        "tool_access": {
            "knowledge_search": True,
            "memory_read_write": True,
            "code_sandbox": False,
            "external_connectors": False,
        },
    },
]


class AgentRepository:
    """Data access methods for user-scoped Agents and AgentConfigurations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def provision_defaults_for_user(self, user_id: UUID) -> list[Agent]:
        created: list[Agent] = []
        for profile in DEFAULT_AGENT_PROFILES:
            agent = Agent(
                user_id=user_id,
                role_key=str(profile["role_key"]),
                codename=str(profile["codename"]),
                name=str(profile["name"]),
                role_title=str(profile["role_title"]),
                description=str(profile["description"]),
                status="standby",
                enabled=True,
                capabilities=list(profile["capabilities"]),  # type: ignore[arg-type]
            )
            config = AgentConfiguration(
                agent=agent,
                user_id=user_id,
                model_slot=str(profile["model_slot"]),
                temperature=float(profile["temperature"]),  # type: ignore[arg-type]
                max_tokens=int(profile["max_tokens"]),  # type: ignore[arg-type]
                concurrency_limit=int(profile["concurrency_limit"]),  # type: ignore[arg-type]
                tool_access=dict(profile["tool_access"]),  # type: ignore[arg-type]
            )
            self.session.add(agent)
            self.session.add(config)
            created.append(agent)
        await self.session.flush()
        return created

    async def ensure_defaults_for_user(self, user_id: UUID) -> list[Agent]:
        """Idempotently add any missing default agent profiles for existing users."""
        existing_stmt = select(Agent.role_key).where(Agent.user_id == user_id)
        existing_roles = set((await self.session.execute(existing_stmt)).scalars().all())
        created: list[Agent] = []
        for profile in DEFAULT_AGENT_PROFILES:
            if str(profile["role_key"]) in existing_roles:
                continue
            agent = Agent(
                user_id=user_id,
                role_key=str(profile["role_key"]),
                codename=str(profile["codename"]),
                name=str(profile["name"]),
                role_title=str(profile["role_title"]),
                description=str(profile["description"]),
                status="standby",
                enabled=True,
                capabilities=list(profile["capabilities"]),  # type: ignore[arg-type]
            )
            config = AgentConfiguration(
                agent=agent,
                user_id=user_id,
                model_slot=str(profile["model_slot"]),
                temperature=float(profile["temperature"]),  # type: ignore[arg-type]
                max_tokens=int(profile["max_tokens"]),  # type: ignore[arg-type]
                concurrency_limit=int(profile["concurrency_limit"]),  # type: ignore[arg-type]
                tool_access=dict(profile["tool_access"]),  # type: ignore[arg-type]
            )
            self.session.add(agent)
            self.session.add(config)
            created.append(agent)
        if created:
            await self.session.flush()
        return created

    async def list_for_user(
        self,
        user_id: UUID,
        enabled: bool | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Agent], int]:
        filters = [Agent.user_id == user_id]
        if enabled is not None:
            filters.append(Agent.enabled == enabled)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                Agent.name.ilike(pattern)
                | Agent.codename.ilike(pattern)
                | Agent.role_title.ilike(pattern)
            )

        count_stmt = select(func.count(Agent.id)).where(*filters)
        total = int((await self.session.execute(count_stmt)).scalar_one())

        stmt = (
            select(Agent)
            .options(selectinload(Agent.configuration))
            .where(*filters)
            .order_by(Agent.codename.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def get_for_user(self, user_id: UUID, agent_id: UUID) -> Agent | None:
        stmt = (
            select(Agent)
            .options(selectinload(Agent.configuration))
            .where(Agent.id == agent_id, Agent.user_id == user_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
