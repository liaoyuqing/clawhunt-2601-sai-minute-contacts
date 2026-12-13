"""ORM models for the minute review slice.

Every business table carries id (UUID), org_id, site_id, created_at, created_by,
updated_at and deleted_at as required by the platform-wide convention.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import DateTime, ForeignKey, Integer, MetaData, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sai.schema import DB_SCHEMA


class Base(DeclarativeBase):
    metadata = MetaData(schema=DB_SCHEMA)


class TimestampMixin:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Enterprise(Base, TimestampMixin):
    __tablename__ = "enterprises"

    name: Mapped[str] = mapped_column(String(200), nullable=False)


class Contact(Base, TimestampMixin):
    """CRM contact replica. The CRM core is owned by S2-CRM; this slice stores
    the projection needed for deterministic matching and role write-back."""

    __tablename__ = "contacts"

    enterprise_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("enterprises.id"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    email: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    aliases: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)


class Lead(Base, TimestampMixin):
    __tablename__ = "leads"

    enterprise_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("enterprises.id"), nullable=True, index=True
    )
    owner_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")


class LeadEnterprise(Base):
    __tablename__ = "lead_enterprises"

    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id"), primary_key=True
    )
    enterprise_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("enterprises.id"), primary_key=True
    )
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)


class LeadContactRole(Base):
    __tablename__ = "lead_contact_roles"

    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id"), primary_key=True
    )
    contact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contacts.id"), primary_key=True
    )
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(120), nullable=False, default="")


class Visit(Base, TimestampMixin):
    __tablename__ = "visits"

    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id"), nullable=False, index=True
    )


class Minute(Base, TimestampMixin):
    """A meeting-minute task; the public API names its id task_id."""

    __tablename__ = "minutes"

    visit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("visits.id"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="")


class MinuteVersion(Base, TimestampMixin):
    """Immutable minute snapshots. Writes always append a new version row."""

    __tablename__ = "minute_versions"
    __table_args__ = (UniqueConstraint("minute_id", "version_no", name="uq_minute_version_no"),)

    minute_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("minutes.id"), nullable=False, index=True
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    contact_bindings: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class MaskPersonMap(Base, TimestampMixin):
    """Service-side de-identification map: masked token to real name and aliases.

    This table never leaves the server: API responses only expose matched
    contact fields, never the raw restore map.
    """

    __tablename__ = "mask_person_map"
    __table_args__ = (UniqueConstraint("visit_id", "person_ref", name="uq_mask_visit_person"),)

    visit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("visits.id"), nullable=False, index=True
    )
    person_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    token: Mapped[str] = mapped_column(String(128), nullable=False)
    real_name: Mapped[str] = mapped_column(String(120), nullable=False)
    aliases: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
