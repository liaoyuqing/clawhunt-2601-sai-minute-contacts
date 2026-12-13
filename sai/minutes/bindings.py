"""contact_bindings storage and CRM write-back.

Bindings live on an immutable minute version: every confirmation appends a new
version row that copies the previous content and merges the binding map, so a
re-confirmation overwrites the same person_ref instead of appending a second
entry, and old versions stay byte-identical for audit.

Write-back walks the decision list in order. A decision without a binding is
skipped before any CRM call is made and is reported in unbound_person_refs in
the same stable order the review page shows.
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from sai.crm_port import CrmPort, get_crm
from sai.db import get_db
from sai.deps import current_org
from sai.minutes.context import (
    decisions_of,
    latest_version,
    load_minute,
    load_visit,
    require_latest_version,
)
from sai.models import Contact, MinuteVersion

router = APIRouter(prefix="/api/sai", tags=["minutes"])


class BindingsRequest(BaseModel):
    bindings: dict[str, uuid.UUID] = Field(default_factory=dict)


class BindingsResponse(BaseModel):
    visit_id: uuid.UUID
    task_id: uuid.UUID
    version_no: int
    contact_bindings: dict[str, str]


class ReviewDecision(BaseModel):
    person_ref: str
    title_hint: str | None
    contact_id: uuid.UUID | None
    bound: bool


class ReviewResponse(BaseModel):
    visit_id: uuid.UUID
    task_id: uuid.UUID
    version_no: int
    decisions: list[ReviewDecision]
    unbound_person_refs: list[str]


class AppliedBinding(BaseModel):
    person_ref: str
    contact_id: uuid.UUID
    role: str


class WriteBackResponse(BaseModel):
    visit_id: uuid.UUID
    task_id: uuid.UUID
    version_no: int
    written: bool
    applied: list[AppliedBinding]
    unbound_person_refs: list[str]
    message: str


def _validate_bindings(
    db: Session, org_id: uuid.UUID, decisions: list[dict[str, Any]], incoming: dict[str, uuid.UUID]
) -> dict[str, str]:
    known = {d["person_ref"] for d in decisions}
    unknown = sorted(ref for ref in incoming if ref not in known)
    if unknown:
        raise HTTPException(
            status_code=422,
            detail={"code": "unknown_person_ref", "person_refs": unknown},
        )

    validated: dict[str, str] = {}
    for person_ref, contact_id in incoming.items():
        contact = db.scalar(
            select(Contact).where(
                Contact.id == contact_id,
                Contact.org_id == org_id,
                Contact.deleted_at.is_(None),
            )
        )
        if contact is None:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "invalid_contact_binding",
                    "person_ref": person_ref,
                    "contact_id": str(contact_id),
                },
            )
        validated[person_ref] = str(contact_id)
    return validated


def create_bound_version(
    db: Session,
    minute,
    decisions: list[dict[str, Any]],
    incoming: dict[str, uuid.UUID],
    actor: str | None,
) -> MinuteVersion:
    latest = require_latest_version(db, minute.id)
    merged: dict[str, str] = {
        str(ref): str(contact_id) for ref, contact_id in (latest.contact_bindings or {}).items()
    }
    merged.update(_validate_bindings(db, minute.org_id, decisions, incoming))

    version = MinuteVersion(
        minute_id=minute.id,
        org_id=minute.org_id,
        site_id=minute.site_id,
        created_by=actor,
        version_no=latest.version_no + 1,
        content=dict(latest.content or {}),
        contact_bindings=merged,
    )
    db.add(version)
    db.flush()
    return version


@router.post(
    "/visits/{visit_id}/minutes/{task_id}/contact-bindings",
    response_model=BindingsResponse,
)
def confirm_bindings(
    visit_id: uuid.UUID,
    task_id: uuid.UUID,
    payload: BindingsRequest,
    org_id: uuid.UUID = Depends(current_org),
    db: Session = Depends(get_db),
) -> BindingsResponse:
    minute = load_minute(db, org_id, visit_id, task_id)
    version = require_latest_version(db, minute.id)
    decisions = decisions_of(version)
    version = create_bound_version(db, minute, decisions, payload.bindings, actor=None)
    db.commit()
    return BindingsResponse(
        visit_id=visit_id,
        task_id=task_id,
        version_no=version.version_no,
        contact_bindings={str(k): str(v) for k, v in (version.contact_bindings or {}).items()},
    )


@router.get(
    "/visits/{visit_id}/minutes/{task_id}/review",
    response_model=ReviewResponse,
)
def review_page(
    visit_id: uuid.UUID,
    task_id: uuid.UUID,
    org_id: uuid.UUID = Depends(current_org),
    db: Session = Depends(get_db),
) -> ReviewResponse:
    minute = load_minute(db, org_id, visit_id, task_id)
    version = require_latest_version(db, minute.id)
    bindings = version.contact_bindings or {}
    decisions = decisions_of(version)
    rows: list[ReviewDecision] = []
    unbound: list[str] = []
    for decision in decisions:
        person_ref = decision["person_ref"]
        bound_contact = bindings.get(person_ref)
        if bound_contact:
            contact_id: uuid.UUID | None = uuid.UUID(str(bound_contact))
        else:
            contact_id = None
            unbound.append(person_ref)
        rows.append(
            ReviewDecision(
                person_ref=person_ref,
                title_hint=decision.get("title_hint"),
                contact_id=contact_id,
                bound=contact_id is not None,
            )
        )
    return ReviewResponse(
        visit_id=visit_id,
        task_id=task_id,
        version_no=version.version_no,
        decisions=rows,
        unbound_person_refs=unbound,
    )


@router.post(
    "/visits/{visit_id}/minutes/{task_id}/write-back",
    response_model=WriteBackResponse,
)
def write_back(
    visit_id: uuid.UUID,
    task_id: uuid.UUID,
    org_id: uuid.UUID = Depends(current_org),
    db: Session = Depends(get_db),
    crm: CrmPort = Depends(get_crm),
) -> WriteBackResponse:
    minute = load_minute(db, org_id, visit_id, task_id)
    visit = load_visit(db, org_id, visit_id)
    version = require_latest_version(db, minute.id)
    bindings: dict[str, str] = {
        str(ref): str(contact_id) for ref, contact_id in (version.contact_bindings or {}).items()
    }

    applied: list[AppliedBinding] = []
    unbound: list[str] = []
    for decision in decisions_of(version):
        person_ref = decision["person_ref"]
        contact_id = bindings.get(person_ref)
        if not contact_id:
            unbound.append(person_ref)
            continue
        role = (decision.get("title_hint") or "").strip() or "决策人"
        crm.update_lead_contact_role(
            org_id=org_id,
            lead_id=visit.lead_id,
            contact_id=uuid.UUID(contact_id),
            role=role,
        )
        applied.append(
            AppliedBinding(person_ref=person_ref, contact_id=uuid.UUID(contact_id), role=role)
        )

    if not applied:
        message = "没有已绑定的决策人，未写入任何 CRM 记录"
    else:
        message = "已按绑定写回 " + str(len(applied)) + " 个联系人角色，跳过 " + str(len(unbound)) + " 个未绑定决策人"

    return WriteBackResponse(
        visit_id=visit_id,
        task_id=task_id,
        version_no=version.version_no,
        written=bool(applied),
        applied=applied,
        unbound_person_refs=unbound,
        message=message,
    )
