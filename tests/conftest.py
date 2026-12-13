"""Test harness against a real PostgreSQL 16 database.

Connection settings come from SAI_DATABASE_URL only; no credential is ever
written into the repository. The suite owns the configured schema and drops
it on exit, so it never touches other tenants' objects.

The database is shared and remote, so a session advisory lock serialises
concurrent local runs and every DDL statement carries lock_timeout.
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, text
from sqlalchemy.orm import Session, sessionmaker

from sai.crm_port import get_crm
from sai.db import get_db
from sai.main import create_app
from sai.models import (
    Base,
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
from sai.schema import DB_SCHEMA
from tests.stubs.crm_contacts import RecordingCrm


def _uid(label: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, "demo/2601/" + label)


ORG = _uid("org-a")
OTHER_ORG = _uid("org-b")
E1 = _uid("enterprise-jia")
E2 = _uid("enterprise-yi")
E9 = _uid("enterprise-other-org")
L1 = _uid("lead-1")
L2 = _uid("lead-2")
V1 = _uid("visit-1")
V2 = _uid("visit-2")
M1 = _uid("minute-1")
M2 = _uid("minute-2")
C_ZHANG = _uid("contact-zhang")
C_ZHANG_DELETED = _uid("contact-zhang-deleted")
C_ZHANG_OTHER = _uid("contact-zhang-other-org")
C_LI = _uid("contact-li")
C_WANG = _uid("contact-wang")
C_LIU = _uid("contact-liu")
C_SUN = _uid("contact-sun")

DECISIONS = [
    {"person_ref": "p1", "token": "决策人甲", "title_hint": "采购总监"},
    {"person_ref": "p2", "token": "决策人乙", "title_hint": "采购总监"},
    {"person_ref": "p3", "token": "决策人丙", "title_hint": "行政总监"},
    {"person_ref": "p4", "token": "决策人丁", "title_hint": "财务经理"},
    {"person_ref": "p5", "token": "决策人戊", "title_hint": "采购总监"},
    {"person_ref": "p6", "token": "决策人己", "title_hint": "招商经理"},
]

MASKS = [
    ("p1", "决策人甲", "张建国", ["张总"]),
    ("p2", "决策人乙", "赵磊", ["赵经理"]),
    ("p3", "决策人丙", "王芳", ["王经理"]),
    ("p4", "决策人丁", "陈静", ["陈会计"]),
    ("p5", "决策人戊", "张建国", ["王经理"]),
    ("p6", "决策人己", "周涛", ["周经理"]),
]

# One advisory lock per schema serialises concurrent local runs. The shared
# database is also used by other agents, so DDL also carries lock_timeout:
# a stuck lock fails loudly instead of hanging forever.
ADVISORY_LOCK = (2601, 2601)

CONNECT_ARGS = {
    "application_name": "sai2601-tests",
    "connect_timeout": 30,
    "options": "-c synchronous_commit=off -c statement_timeout=120000 -c lock_timeout=30000",
}


@pytest.fixture(scope="session")
def engine():
    url = os.environ.get("SAI_DATABASE_URL")
    if not url:
        pytest.skip("SAI_DATABASE_URL is not set; point it at the PostgreSQL 16 test database")
    eng = create_engine(url, future=True, pool_pre_ping=True, pool_size=8, max_overflow=8, connect_args=CONNECT_ARGS)
    lock_conn = eng.connect()
    lock_conn.execute(text("SELECT pg_advisory_lock(:a, :b)"), {"a": ADVISORY_LOCK[0], "b": ADVISORY_LOCK[1]})
    lock_conn.commit()
    try:
        with eng.begin() as conn:
            conn.execute(text('DROP SCHEMA IF EXISTS "' + DB_SCHEMA + '" CASCADE'))
            conn.execute(text('CREATE SCHEMA "' + DB_SCHEMA + '"'))
        Base.metadata.create_all(eng)
        yield eng
    finally:
        try:
            with eng.begin() as conn:
                conn.execute(text('DROP SCHEMA IF EXISTS "' + DB_SCHEMA + '" CASCADE'))
        finally:
            lock_conn.execute(text("SELECT pg_advisory_unlock(:a, :b)"), {"a": ADVISORY_LOCK[0], "b": ADVISORY_LOCK[1]})
            lock_conn.close()
            eng.dispose()


@pytest.fixture()
def session_factory(engine):
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    table_list = ", ".join(
        '"' + DB_SCHEMA + '"."' + table.name + '"'
        for table in reversed(Base.metadata.sorted_tables)
    )
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE " + table_list + " RESTART IDENTITY CASCADE"))
    return factory


def _seed(session: Session) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    session.execute(
        insert(Enterprise.__table__),
        [
            {"id": E1, "org_id": ORG, "name": "示例企业甲"},
            {"id": E2, "org_id": ORG, "name": "示例企业乙"},
            {"id": E9, "org_id": OTHER_ORG, "name": "外部企业"},
        ],
    )
    session.execute(
        insert(Contact.__table__),
        [
            {"id": C_ZHANG, "org_id": ORG, "enterprise_id": E1, "name": "张建国",
             "title": "采购总监", "phone": "13800000001", "aliases": ["张总"], "deleted_at": None},
            {"id": C_ZHANG_DELETED, "org_id": ORG, "enterprise_id": E1, "deleted_at": now,
             "name": "张建国", "title": "采购总监", "phone": "13800000002", "aliases": ["张总"]},
            {"id": C_ZHANG_OTHER, "org_id": OTHER_ORG, "enterprise_id": E9, "name": "张建国",
             "title": "采购总监", "phone": "13800000003", "aliases": ["张总"], "deleted_at": None},
            {"id": C_LI, "org_id": ORG, "enterprise_id": E2, "name": "李海燕",
             "title": "采购总监", "phone": "13800000004", "aliases": ["李经理"], "deleted_at": None},
            {"id": C_WANG, "org_id": ORG, "enterprise_id": E2, "name": "王芳",
             "title": "行政经理", "phone": "13800000005", "aliases": ["王经理"], "deleted_at": None},
            {"id": C_LIU, "org_id": ORG, "enterprise_id": None, "name": "刘洋",
             "title": "招商经理", "phone": "13800000006", "aliases": ["刘总"], "deleted_at": None},
            {"id": C_SUN, "org_id": ORG, "enterprise_id": None, "name": "孙敏",
             "title": "运营经理", "phone": "13800000007", "aliases": ["孙主管"], "deleted_at": None},
        ],
    )
    session.execute(
        insert(Lead.__table__),
        [
            {"id": L1, "org_id": ORG, "enterprise_id": E1, "owner_name": "业务员 A"},
            {"id": L2, "org_id": ORG, "enterprise_id": E2, "owner_name": "业务员 B"},
        ],
    )
    session.execute(
        insert(LeadEnterprise.__table__),
        [{"lead_id": L1, "enterprise_id": E2, "org_id": ORG}],
    )
    session.execute(
        insert(LeadContactRole.__table__),
        [{"lead_id": L1, "contact_id": C_LIU, "org_id": ORG, "role": "招商对接"}],
    )
    session.execute(
        insert(Visit.__table__),
        [
            {"id": V1, "org_id": ORG, "lead_id": L1},
            {"id": V2, "org_id": ORG, "lead_id": L2},
        ],
    )
    session.execute(
        insert(Minute.__table__),
        [
            {"id": M1, "org_id": ORG, "visit_id": V1, "title": "首次拜访纪要"},
            {"id": M2, "org_id": ORG, "visit_id": V2, "title": "二次拜访纪要"},
        ],
    )
    session.execute(
        insert(MinuteVersion.__table__),
        [
            {"minute_id": M1, "org_id": ORG, "version_no": 1,
             "content": {"decisions": DECISIONS, "summary": "客户关注交付周期与报价"},
             "contact_bindings": {}},
            {"minute_id": M2, "org_id": ORG, "version_no": 1,
             "content": {"decisions": [{"person_ref": "q1", "token": "决策人己", "title_hint": "采购总监"}]},
             "contact_bindings": {}},
        ],
    )
    session.execute(
        insert(MaskPersonMap.__table__),
        [
            {"org_id": ORG, "visit_id": V1, "person_ref": person_ref, "token": token,
             "real_name": real_name, "aliases": aliases}
            for person_ref, token, real_name, aliases in MASKS
        ],
    )
    session.commit()
    return {
        "org": ORG, "other_org": OTHER_ORG, "e1": E1, "e2": E2, "lead": L1,
        "visit": V1, "visit2": V2, "minute": M1, "minute2": M2,
        "zhang": C_ZHANG, "zhang_deleted": C_ZHANG_DELETED, "zhang_other": C_ZHANG_OTHER,
        "li": C_LI, "wang": C_WANG, "liu": C_LIU, "sun": C_SUN,
    }


@pytest.fixture()
def seeded(session_factory) -> dict[str, Any]:
    session = session_factory()
    try:
        return _seed(session)
    finally:
        session.close()


@pytest.fixture()
def crm() -> RecordingCrm:
    return RecordingCrm()


@pytest.fixture()
def fake_llm():
    from tests.stubs.fake_llm import FakeLLM

    return FakeLLM()


@pytest.fixture()
def client(session_factory, crm, fake_llm) -> Iterator[TestClient]:
    app = create_app()
    from sai.llm import get_llm

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_crm] = lambda: crm
    app.dependency_overrides[get_llm] = lambda: fake_llm
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def headers(seeded):
    return {"X-Org-Id": str(seeded["org"])}


@pytest.fixture()
def db(session_factory) -> Iterator[Session]:
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


__all__ = ["ORG", "OTHER_ORG", "DECISIONS", "MASKS"]
