"""AC3: unbound decision persons are skipped and listed in stable order."""
from __future__ import annotations


def _bind(client, headers, seeded, mapping):
    return client.post(
        "/api/sai/visits/" + str(seeded["visit"]) + "/minutes/" + str(seeded["minute"]) + "/contact-bindings",
        json={"bindings": mapping},
        headers=headers,
    )


def _write_back(client, headers, seeded):
    return client.post(
        "/api/sai/visits/" + str(seeded["visit"]) + "/minutes/" + str(seeded["minute"]) + "/write-back",
        headers=headers,
    )


def test_partial_binding_writes_only_bound_and_lists_unbound(client, headers, crm, seeded):
    bound = _bind(client, headers, seeded, {"p1": str(seeded["zhang"])})
    assert bound.status_code == 200

    response = _write_back(client, headers, seeded)
    assert response.status_code == 200
    body = response.json()
    assert body["written"] is True
    assert [item["person_ref"] for item in body["applied"]] == ["p1"]
    assert body["applied"][0]["role"] == "采购总监"
    assert body["unbound_person_refs"] == ["p2", "p3", "p4", "p5", "p6"]

    assert crm.names() == ["update_lead_contact_role"]
    assert crm.calls[0][1]["contact_id"] == seeded["zhang"]


def test_unbound_person_refs_match_the_review_preview_in_order(client, headers, crm, seeded):
    _bind(client, headers, seeded, {"p1": str(seeded["zhang"])})
    preview = client.get(
        "/api/sai/visits/" + str(seeded["visit"]) + "/minutes/" + str(seeded["minute"]) + "/review",
        headers=headers,
    )
    assert preview.status_code == 200
    preview_unbound = preview.json()["unbound_person_refs"]

    written = _write_back(client, headers, seeded).json()["unbound_person_refs"]
    assert written == preview_unbound == ["p2", "p3", "p4", "p5", "p6"]


def test_all_unbound_returns_200_and_writes_nothing(client, headers, crm, seeded):
    response = _write_back(client, headers, seeded)
    assert response.status_code == 200
    body = response.json()
    assert body["written"] is False
    assert body["applied"] == []
    assert body["unbound_person_refs"] == ["p1", "p2", "p3", "p4", "p5", "p6"]
    assert "未写入" in body["message"]
    assert crm.calls == []
