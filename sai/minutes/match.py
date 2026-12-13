"""Match minute decision persons to CRM contacts with the three-level rule.

The endpoint is deliberately model-free: it restores the masked appellation
from the service-side map, gathers candidates from the lead and its linked
enterprises, then applies name+title, unique title and alias in that order.
No module in this import chain talks to a model provider.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from sai.db import get_db
from sai.deps import current_org
from sai.minutes.context import (
    collect_candidates,
    decisions_of,
    load_minute,
    load_visit,
    require_latest_version,
    resolve_mask,
)
from sai.minutes.rules import match_person

router = APIRouter(prefix="/api/sai", tags=["minutes"])


class MatchRequest(BaseModel):
    person_refs: list[str] | None = None


class CandidateOut(BaseModel):
    contact_id: uuid.UUID
    name: str
    title: str
    enterprise_id: uuid.UUID | None
    enterprise_name: str | None


class MatchItemOut(BaseModel):
    person_ref: str
    restored_name: str | None
    restored_aliases: list[str]
    match_status: str
    matched_rule: str | None
    candidates: list[CandidateOut]


class MatchResponse(BaseModel):
    visit_id: uuid.UUID
    task_id: uuid.UUID
    items: list[MatchItemOut]


@router.post(
    "/visits/{visit_id}/minutes/{task_id}/match-contacts",
    response_model=MatchResponse,
)
def match_contacts(
    visit_id: uuid.UUID,
    task_id: uuid.UUID,
    payload: MatchRequest | None = None,
    org_id: uuid.UUID = Depends(current_org),
    db: Session = Depends(get_db),
) -> MatchResponse:
    minute = load_minute(db, org_id, visit_id, task_id)
    visit = load_visit(db, org_id, visit_id)
    version = require_latest_version(db, minute.id)
    decisions = decisions_of(version)

    requested = payload.person_refs if payload else None
    if requested:
        known = {d["person_ref"] for d in decisions}
        unknown = [ref for ref in requested if ref not in known]
        if unknown:
            raise HTTPException(
                status_code=422,
                detail={"code": "unknown_person_ref", "person_refs": unknown},
            )
        decisions = [d for d in decisions if d["person_ref"] in set(requested)]

    candidates = collect_candidates(db, org_id, visit.lead_id)
    items: list[MatchItemOut] = []
    for decision in decisions:
        person_ref = decision["person_ref"]
        mask = resolve_mask(db, org_id, visit_id, person_ref, decision.get("token"))
        restored_name = mask.real_name if mask else None
        restored_aliases = list(mask.aliases or []) if mask else []
        result = match_person(
            restored_name,
            decision.get("title_hint"),
            restored_aliases,
            candidates,
        )
        items.append(
            MatchItemOut(
                person_ref=person_ref,
                restored_name=restored_name,
                restored_aliases=restored_aliases,
                match_status=result.status,
                matched_rule=result.rule,
                candidates=[
                    CandidateOut(
                        contact_id=c.contact_id,
                        name=c.name,
                        title=c.title,
                        enterprise_id=c.enterprise_id,
                        enterprise_name=c.enterprise_name,
                    )
                    for c in result.candidates
                ],
            )
        )

    return MatchResponse(visit_id=visit_id, task_id=task_id, items=items)
