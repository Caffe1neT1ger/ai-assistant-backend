"""Pydantic-модели для agents.json и master_agent.json (7.1)."""
from pydantic import BaseModel, Field


class AgentFromJson(BaseModel):
    """Один агент из agents.json."""
    id: str
    name: str
    agent_type: str = Field(alias="type")
    description: str | None = None
    is_protected: bool = False
    is_enabled: bool = True
    category: str | None = None
    required_roles: list[str] | None = None
    config: dict | None = None
    icon: str | None = None
    version: str | None = None
    capabilities: dict | None = None

    class Config:
        populate_by_name = True


class AgentsFile(BaseModel):
    """Корневой объект agents.json."""
    agents: list[AgentFromJson]


class RoutingRuleFromJson(BaseModel):
    """Правило из master_agent.json rules."""
    agent_id: str
    keywords: list[str] = Field(default_factory=list)
    patterns: list[str] = Field(default_factory=list)
    priority: int = 0
    confidence_threshold: float | None = None


class MasterRoutingConfig(BaseModel):
    """Секция routing в master_agent.json."""
    confidence_threshold: float = 0.7
    timeout_ms: int = 500
    fallback_agent: str = "agent-llm"


class MasterAgentFile(BaseModel):
    """Корневой объект master_agent.json."""
    routing: MasterRoutingConfig = Field(default_factory=MasterRoutingConfig)
    rules: list[RoutingRuleFromJson] = Field(default_factory=list, alias="rules")

    class Config:
        populate_by_name = True


# Ответы API (7.3)
class AgentListItem(BaseModel):
    """Элемент списка GET /agents."""
    id: str
    name: str
    type: str
    description: str | None
    icon: str | None
    category: str | None


class AgentDetailResponse(BaseModel):
    """GET /agents/{id}."""
    id: str
    name: str
    type: str
    description: str | None
    icon: str | None
    category: str | None
    is_enabled: bool
    config: dict | None
