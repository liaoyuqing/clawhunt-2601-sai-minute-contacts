"""Port for the S2-CRM dependency.

The real adapter is owned by the CRM team; tests inject a recording stub
through the get_crm dependency.
"""
from __future__ import annotations

import uuid
from typing import Any, Protocol


class CrmPort(Protocol):
    def check_duplicate(
        self, *, org_id: uuid.UUID, name: str, phone: str
    ) -> list[dict[str, Any]]:
        """Return suspected duplicate contacts; empty list means clean."""

    def create_contact(
        self, *, org_id: uuid.UUID, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """Create a contact in CRM and return its contact_id."""

    def update_lead_contact_role(
        self, *, org_id: uuid.UUID, lead_id: uuid.UUID, contact_id: uuid.UUID, role: str
    ) -> dict[str, Any]:
        """Attach the role to the contact inside the lead."""


def get_crm() -> CrmPort:
    raise RuntimeError("CRM adapter is not configured; inject a CrmPort implementation")
