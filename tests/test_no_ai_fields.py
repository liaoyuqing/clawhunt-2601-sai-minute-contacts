"""AC2: a new contact carries only the three hand-typed fields.

The fake model client returns a plausible name and phone ("王总",
"13800138000"); every assertion here fails if any of it reaches CRM.
"""
from __future__ import annotations

import json

from sqlalchemy import func, select

from sai.models import Contact

AI_MARKERS = ("ai", "llm", "suggest", "summary", "assistant", "model")
AI_VALUES = ("王总", "13800138000", "张总")
MANUAL = {"name": "孙倩", "title": "运营主管", "phone": "13900000002"}


def _walk(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            current = path + "." + key if path else key
            yield current, value
            yield from _walk(value, current)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk(value, path + "[" + str(index) + "]")


def test_crm_create_payload_contains_only_manual_fields(client, headers, crm, seeded):
    response = client.post("/api/sai/contacts", json=MANUAL, headers=headers)
    assert response.status_code == 201, response.text
    assert crm.names() == ["check_duplicate", "create_contact"]

    payload = crm.created[0]["payload"]
    assert payload == MANUAL
    assert set(payload) == {"name", "title", "phone"}

    for key, value in _walk(payload):
        lowered = key.lower()
        assert not any(marker in lowered for marker in AI_MARKERS), key
        if isinstance(value, str):
            assert value not in AI_VALUES, value

    dumped = json.dumps(payload, ensure_ascii=False)
    for marker in AI_VALUES:
        assert marker not in dumped


def test_each_value_equals_the_manual_input(client, headers, crm, seeded):
    response = client.post("/api/sai/contacts", json=MANUAL, headers=headers)
    assert response.status_code == 201
    payload = crm.created[0]["payload"]
    assert payload["name"] == MANUAL["name"]
    assert payload["title"] == MANUAL["title"]
    assert payload["phone"] == MANUAL["phone"]


def test_missing_phone_returns_422_without_crm_fallback(client, headers, crm, seeded, db):
    before = db.scalar(select(func.count()).select_from(Contact))
    response = client.post(
        "/api/sai/contacts",
        json={"name": MANUAL["name"], "title": MANUAL["title"]},
        headers=headers,
    )
    assert response.status_code == 422
    assert crm.calls == []
    after = db.scalar(select(func.count()).select_from(Contact))
    assert after == before


def test_ai_shaped_extra_field_is_rejected(client, headers, crm, seeded):
    body = dict(MANUAL)
    body["ai_summary"] = "王总 13800138000 关注报价"
    body["suggested_title"] = "采购总监"
    response = client.post("/api/sai/contacts", json=body, headers=headers)
    assert response.status_code == 422
    assert crm.created == []
    assert crm.calls == []


def test_duplicate_check_runs_before_create_and_blocks_without_confirmation(client, headers, crm, seeded):
    crm.duplicates = [{"contact_id": str(seeded["sun"]), "name": "孙倩", "phone": MANUAL["phone"]}]
    blocked = client.post("/api/sai/contacts", json=MANUAL, headers=headers)
    assert blocked.status_code == 409
    detail = blocked.json()["detail"]
    assert detail["code"] == "possible_duplicate_contact"
    assert detail["possible_duplicates"][0]["contact_id"] == str(seeded["sun"])
    assert "create_contact" not in crm.names()

    confirmed = client.post(
        "/api/sai/contacts?confirm_duplicate=true", json=MANUAL, headers=headers
    )
    assert confirmed.status_code == 201
    assert crm.names() == ["check_duplicate", "check_duplicate", "create_contact"]
