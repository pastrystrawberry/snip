from pydantic import BaseModel, Field, ConfigDict


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    description: str | None = None


class WorkspaceResponse(BaseModel):
    id: int
    tenant_id: int
    name: str
    description: str | None
    is_archived: bool

    model_config = ConfigDict(from_attributes=True)