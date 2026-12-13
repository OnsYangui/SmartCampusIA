from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

SourceId = Literal["catalogue", "admission", "fees", "rag_documents"]
Audience = Literal["visitor", "candidate", "academic_manager", "interview_manager", "admin"]
DEFAULT_AUDIENCES: tuple[Audience, ...] = (
    "visitor",
    "candidate",
    "academic_manager",
    "interview_manager",
    "admin",
)
Revision = Annotated[int, Field(strict=True, ge=0)]
ToolId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")]


class ChangedBy(BaseModel):
    updated_at: datetime | None = None
    updated_by: UUID | None = None


class AgentState(ChangedBy):
    model_config = ConfigDict(extra="forbid")

    revision: Revision = 0
    enabled: StrictBool = True
    audiences: tuple[Audience, ...] = DEFAULT_AUDIENCES
    tools: dict[ToolId, StrictBool] = Field(default_factory=dict)
    sources: dict[SourceId, StrictBool] = Field(default_factory=dict)
    changes: dict[str, ChangedBy] = Field(default_factory=dict)

    def permits(self, role: str) -> bool:
        return self.enabled and role in self.audiences

    def tool_enabled(self, name: str) -> bool:
        return self.tools.get(name, True)

    def source_enabled(self, name: SourceId) -> bool:
        return self.sources.get(name, True)


class AgentPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: Revision
    enabled: StrictBool | None = None
    audiences: tuple[Audience, ...] | None = None
    tools: dict[ToolId, StrictBool] = Field(default_factory=dict, max_length=32)
    sources: dict[SourceId, StrictBool] = Field(default_factory=dict)

    @field_validator("enabled", "audiences", mode="before")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("Ce paramètre ne peut pas être nul.")
        return value

    @field_validator("audiences")
    @classmethod
    def distinct_audiences(cls, value):
        if len(value) != len(set(value)):
            raise ValueError("Chaque catégorie d’utilisateur doit être unique.")
        return value


class EnabledPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: Revision
    enabled: StrictBool


class EntryOut(ChangedBy):
    id: str
    name: str
    description: str
    category: str
    enabled: bool
    available: bool


class ToolOut(EntryOut):
    roles: list[str]
    source_ids: list[SourceId]
    read_only: bool
    arguments_schema: dict


class AgentConfigurationOut(ChangedBy):
    revision: int
    enabled: bool
    audiences: tuple[Audience, ...]
    tools: list[ToolOut]
    sources: list[EntryOut]
