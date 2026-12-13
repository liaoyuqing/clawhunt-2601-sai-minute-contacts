"""Recording CRM stub: the S2-CRM dependency for this slice.

Every method appends to calls so tests can prove both what was sent and what
was never sent (a skipped decision must produce no CRM call at all).
"""
from __future__ import annotations

import uuid
from typing import Any


class RecordingCrm:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.duplicates: list[dict[str, Any]] = []
        self.created: list[dict[str, Any]] = []

    def check_duplicate(self, *, org_id: uuid.UUID, name: str, phone: str) -> list[dict[str, Any]]:
        self.calls.append(("check_duplicate", {"name": name, "phone": phone}))
        return [
            item
            for item in self.duplicates
            if item.get("phone") == phone or item.get("name") == name
        ]

    def create_contact(self, *, org_id: uuid.UUID, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("create_contact", dict(payload)))
        contact_id = uuid.uuid4()
        self.created.append({"contact_id": contact_id, "payload": dict(payload)})
        return {"contact_id": contact_id}

    def update_lead_contact_role(
        self, *, org_id: uuid.UUID, lead_id: uuid.UUID, contact_id: uuid.UUID, role: str
    ) -> dict[str, Any]:
        self.calls.append(
            (
                "update_lead_contact_role",
                {"lead_id": lead_id, "contact_id": contact_id, "role": role},
            )
        )
        return {"ok": True}

    def names(self) -> list[str]:
        return [name for name, _ in self.calls]
