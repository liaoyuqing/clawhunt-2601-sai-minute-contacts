"""Manual contact creation with CRM duplicate checking.

The request model forbids extra fields and the outgoing CRM payload is built
from an explicit whitelist, so an AI summary or suggestion cannot ride along
into a new CRM contact. A missing field is a 422 from validation, never a
fallback to a value produced by a model.
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from sai.crm_port import CrmPort, get_crm
from sai.db import get_db
from sai.deps import current_org
from sai.models import Contact

router = APIRouter(prefix="/api/sai", tags=["contacts"])

ALLOWED_FIELDS = ("name", "title", "phone")


class ManualContactIn(BaseModel):
    """Exactly the three fields a salesperson types in by hand."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=6, max_length=32, pattern=r"^[0-9+\- ]+$")


class CreatedContactOut(BaseModel):
    contact_id: uuid.UUID
    duplicate_checked: bool
    created_from_manual_input: bool


def build_contact_payload(manual: ManualContactIn) -> dict[str, Any]:
    """Project the manual input onto the CRM whitelist.

    Only these keys ever reach the CRM adapter; nothing from minute content,
    AI output or the request's unknown fields is copied in.
    """
    return {field: getattr(manual, field) for field in ALLOWED_FIELDS}


@router.post("/contacts", response_model=CreatedContactOut, status_code=201)
def create_contact(
    payload: ManualContactIn,
    confirm_duplicate: bool = Query(default=False),
    org_id: uuid.UUID = Depends(current_org),
    db: Session = Depends(get_db),
    crm: CrmPort = Depends(get_crm),
) -> CreatedContactOut:
    duplicates = crm.check_duplicate(org_id=org_id, name=payload.name, phone=payload.phone)
    if duplicates and not confirm_duplicate:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "possible_duplicate_contact",
                "message": "CRM 中可能存在重复联系人，请人工确认后再新建",
                "possible_duplicates": duplicates,
            },
        )

    created = crm.create_contact(org_id=org_id, payload=build_contact_payload(payload))
    contact_id = uuid.UUID(str(created["contact_id"]))

    db.add(
        Contact(
            id=contact_id,
            org_id=org_id,
            name=payload.name,
            title=payload.title,
            phone=payload.phone,
            aliases=[],
        )
    )
    db.commit()

    return CreatedContactOut(
        contact_id=contact_id,
        duplicate_checked=True,
        created_from_manual_input=True,
    )
