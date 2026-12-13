"""AC1: matched / ambiguous / not_found from the three deterministic rules."""
from __future__ import annotations

from tests.conftest import ORG


def _match(client, headers, data, refs=None):
    body = {} if refs is None else {"person_refs": refs}
    return client.post(
        "/api/sai/visits/" + str(data["visit"]) + "/minutes/" + str(data["minute"]) + "/match-contacts",
        json=body,
        headers=headers,
    )


def _items(response) -> dict[str, dict]:
    assert response.status_code == 200, response.text
    return {item["person_ref"]: item for item in response.json()["items"]}


def test_name_and_title_unique_returns_matched(client, headers, seeded):
    items = _items(_match(client, headers, seeded))
    item = items["p1"]
    assert item["match_status"] == "matched"
    assert item["matched_rule"] == "name_title"
    assert [c["contact_id"] for c in item["candidates"]] == [str(seeded["zhang"])]
    assert item["candidates"][0]["title"] == "采购总监"
    assert item["candidates"][0]["enterprise_name"] == "示例企业甲"


def test_unique_title_without_name_returns_matched(client, headers, seeded):
    """Level 2: the restored name is absent from CRM but the title is unique."""
    items = _items(_match(client, headers, seeded))
    item = items["p6"]
    assert item["match_status"] == "matched"
    assert item["matched_rule"] == "title_unique"
    assert [c["contact_id"] for c in item["candidates"]] == [str(seeded["liu"])]
    assert item["candidates"][0]["title"] == "招商经理"


def test_two_contacts_sharing_title_return_ambiguous_with_all_candidates(client, headers, seeded):
    items = _items(_match(client, headers, seeded))
    item = items["p2"]
    assert item["match_status"] == "ambiguous"
    assert item["matched_rule"] == "title_unique"
    assert len(item["candidates"]) == 2
    assert {c["name"] for c in item["candidates"]} == {"张建国", "李海燕"}
    assert {c["title"] for c in item["candidates"]} == {"采购总监"}
    assert {c["enterprise_name"] for c in item["candidates"]} == {"示例企业甲", "示例企业乙"}


def test_alias_rule_matches_when_name_and_title_miss(client, headers, seeded):
    items = _items(_match(client, headers, seeded))
    item = items["p3"]
    assert item["match_status"] == "matched"
    assert item["matched_rule"] == "alias"
    assert [c["contact_id"] for c in item["candidates"]] == [str(seeded["wang"])]


def test_no_rule_hit_returns_not_found(client, headers, seeded):
    items = _items(_match(client, headers, seeded))
    item = items["p4"]
    assert item["match_status"] == "not_found"
    assert item["matched_rule"] is None
    assert item["candidates"] == []


def test_rule_priority_short_circuits_alias_match(client, headers, seeded):
    """p5 also owns an alias that would hit 王芳; level 1 must decide alone."""
    items = _items(_match(client, headers, seeded))
    item = items["p5"]
    assert item["match_status"] == "matched"
    assert item["matched_rule"] == "name_title"
    assert [c["contact_id"] for c in item["candidates"]] == [str(seeded["zhang"])]
    assert str(seeded["wang"]) not in [c["contact_id"] for c in item["candidates"]]


def test_soft_deleted_and_foreign_org_contacts_never_become_candidates(client, headers, seeded):
    items = _items(_match(client, headers, seeded))
    candidate_ids = {c["contact_id"] for item in items.values() for c in item["candidates"]}
    assert str(seeded["zhang_deleted"]) not in candidate_ids
    assert str(seeded["zhang_other"]) not in candidate_ids
    assert len(items["p1"]["candidates"]) == 1


def test_unknown_person_ref_is_rejected_with_422(client, headers, seeded):
    response = _match(client, headers, seeded, refs=["p1", "p99"])
    assert response.status_code == 422
    assert response.json()["detail"]["person_refs"] == ["p99"]


def test_task_from_another_visit_returns_404(client, headers, seeded):
    response = client.post(
        "/api/sai/visits/" + str(seeded["visit"]) + "/minutes/" + str(seeded["minute2"]) + "/match-contacts",
        json={},
        headers=headers,
    )
    assert response.status_code == 404


def test_missing_tenant_header_is_401(client, seeded):
    response = client.post(
        "/api/sai/visits/" + str(seeded["visit"]) + "/minutes/" + str(seeded["minute"]) + "/match-contacts",
        json={},
    )
    assert response.status_code == 401
