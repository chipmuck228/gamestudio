from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4


class Fault(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


@dataclass(frozen=True)
class Project:
    project_id: str
    name: str
    created_at: str
    row_version: int = 0
    target: str = "godot4"
    schema_version: str = "0.1"
    style_head: dict[str,str] | None = None

    @classmethod
    def create(cls, name):
        return cls(
            "prj_" + uuid4().hex,
            name.strip(),
            datetime.now(timezone.utc).isoformat(timespec="microseconds"),
        )
