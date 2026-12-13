"""Shared loaders for the minute review endpoints.

Everything here is deterministic database access: no model client, no HTTP
egress. It is imported by the matching module, so it may never import one.
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from sai.minutes.rules import Candidate
from sai.models import (
    Contact,
    Enterprise,
    Lead,
    LeadContactRole,
    LeadEnterprise,
    MaskPersonMap,
    Minute,
    MinuteVersion,
    Visit,
)


def load_minute(db: Session, org_id: uuid.UUID, visit_id: uuid.UUID, task_id: uuid.UUID) -> Minute:
    """Resolve the minute only when it belongs to this visit AND this org.

    A task id from another visit must never resolve, even inside the same org:
    otherwise a crafted path could read or write a foreign visit.
    """
    minute = db.scalar(
        select(Minute).where(
            Minute.id == task_id,
            Minute.visit_id == visit_id,
            Minute.org_id == org_id,
            Minute.deleted_at.is_(None),
        )
    )
    if minute is None:
        raise HTTPException(status_code=404, detail="minute task not found for this visit")
    return minute


def load_visit(db: Session, org_id: uuid.UUID, visit_id: uuid.UUID) -> Visit:
    visit = db.scalar(
        select(Visit).where(
            Visit.id == visit_id,
            Visit.org_id == org_id,
            Visit.deleted_at.is_(None),
        )
    )
    if visit is None:
        raise HTTPException(status_code=404, detail="visit not found")
    return visit


def latest_version(db: Session, minute_id: uuid.UUID) -> MinuteVersion | None:
    return db.scalar(
        select(MinuteVersion)
        .where(MinuteVersion.minute_id == minute_id, MinuteVersion.deleted_at.is_(None))
        .order_by(MinuteVersion.version_no.desc())
        .limit(1)
    )


def require_latest_version(db: Session, minute_id: uuid.UUID) -> MinuteVersion:
    version = latest_version(db, minute_id)
    if version is None:
        raise HTTPException(status_code=404, detail="minute has no version")
    return version


def decisions_of(version: MinuteVersion) -> list[dict[str, Any]]:
    content = version.content or {}
    decisions = content.get("decisions") or []
    return [d for d in decisions if isinstance(d, dict) and d.get("person_ref")]


def collect_candidates(db: Session, org_id: uuid.UUID, lead_id: uuid.UUID) -> list[Candidate]:
    """Contacts of the lead plus contacts of its linked enterprises.

    Scope is intentionally closed: same org, not soft-deleted, and either
    attached to the lead or belonging to one of its enterprises. Any contact
    outside that scope never appears as a candidate, so a cross-tenant name
    collision cannot leak another org's contact.
    """
    lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.org_id == org_id))
    if lead is None:
        return []

    enterprise_ids: set[uuid.UUID] = set()
    if lead.enterprise_id is not None:
        enterprise_ids.add(lead.enterprise_id)
    enterprise_ids.update(
        db.scalars(
            select(LeadEnterprise.enterprise_id).where(
                LeadEnterprise.lead_id == lead_id, LeadEnterprise.org_id == org_id
            )
        ).all()
    )
    role_contact_ids: set[uuid.UUID] = set(
        db.scalars(
            select(LeadContactRole.contact_id).where(
                LeadContactRole.lead_id == lead_id, LeadContactRole.org_id == org_id
            )
        ).all()
    )

    conditions = []
    if role_contact_ids:
        conditions.append(Contact.id.in_(role_contact_ids))
    if enterprise_ids:
        conditions.append(Contact.enterprise_id.in_(enterprise_ids))
    if not conditions:
        return []

    rows = db.execute(
        select(Contact, Enterprise.name)
        .outerjoin(Enterprise, Contact.enterprise_id == Enterprise.id)
        .where(
            Contact.org_id == org_id,
            Contact.deleted_at.is_(None),
            or_(*conditions),
        )
        .order_by(Contact.created_at.asc())
    ).all()

    return [
        Candidate(
            contact_id=contact.id,
            name=contact.name,
            title=contact.title,
            enterprise_id=contact.enterprise_id,
            enterprise_name=enterprise_name,
            aliases=tuple(contact.aliases or ()),
        )
        for contact, enterprise_name in rows
    ]


def resolve_mask(
    db: Session, org_id: uuid.UUID, visit_id: uuid.UUID, person_ref: str, token: str | None
) -> MaskPersonMap | None:
    return db.scalar(
        select(MaskPersonMap).where(
            MaskPersonMap.org_id == org_id,
            MaskPersonMap.visit_id == visit_id,
            MaskPersonMap.person_ref == person_ref,
            MaskPersonMap.deleted_at.is_(None),
        )
    )
