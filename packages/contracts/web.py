from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class Named(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(max_length=120, pattern=r"\S")


class Create(Named):
    target: Literal["godot4"]


class Rename(Named):
    expected_row_version: int = Field(ge=0, le=2**63 - 1)


class Record(BaseModel):
    schema_version: Literal["0.1"]
    project_id: str
    name: str
    target: Literal["godot4"]
    created_at: str
    style_head: dict[str,str] | None
    row_version: int


class Page(BaseModel):
    items: list[Record]
    next_cursor: str | None


class Tool(BaseModel):
    available: bool
    path: str | None
    version: str | None
    reason: str | None
