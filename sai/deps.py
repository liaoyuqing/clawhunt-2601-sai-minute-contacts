"""Request-scoped tenant dependency.

A production deployment resolves the organisation from the verified JWT. This
slice reads the X-Org-Id header so it can run behind the platform gateway and
in tests without inventing an auth service.
"""
from __future__ import annotations

import uuid

from fastapi import Header, HTTPException


def current_org(x_org_id: str | None = Header(default=None, alias="X-Org-Id")) -> uuid.UUID:
    if not x_org_id:
        raise HTTPException(status_code=401, detail="missing X-Org-Id")
    try:
        return uuid.UUID(x_org_id)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="invalid X-Org-Id") from exc
