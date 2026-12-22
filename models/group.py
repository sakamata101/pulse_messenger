from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass(slots=True)
class Group:

    group_id: str
    name: str
    member_ids: list[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)

    def payload(self) -> dict:
        return {
            "type": "group",
            "group_id": self.group_id,
            "name": self.name,
            "member_ids": list(self.member_ids),
            "created_at": self.created_at,
        }

    @classmethod
    def from_payload(cls, payload: dict) -> "Group":
        member_ids = payload.get("member_ids") or []
        if not isinstance(member_ids, list):
            member_ids = []
        created_at = payload.get("created_at", time.time())
        try:
            created_at = float(created_at)
        except (TypeError, ValueError):
            created_at = time.time()
        return cls(
            group_id=str(payload.get("group_id", "")),
            name=str(payload.get("name", "Group")),
            member_ids=[str(member_id) for member_id in member_ids if str(member_id)],
            created_at=created_at,
        )
