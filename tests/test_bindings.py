"""AC5: bindings live on a new minute version and update lead roles."""
from __future__ import annotations

import uuid

from sqlalchemy import select

from sai.models import MinuteVersion


def _url(seeded, suffix):
    return (
        "/api/sai/visits/" + str(seeded["visit"]) + "/minutes/"
        + str(seeded["minute"]) + suffix
    )


def _bind(client, headers, seeded, mapping):
    return client.post(_url(seeded, "/contact-bindings"), json={"bindings": mapping}, headers=headers)


def _versions(session_factory, minute_id):
    with session_factory() as session:
        return list(
            session.scalars(
                select(MinuteVersion)
                .where(MinuteVersion.minute_id == minute_id)
                .order_by(MinuteVersion.version_no.asc())
            )
        )


def test_confirmation_writes_a_new_version_and_leaves_the_old_one_intact(
    client, headers, seeded, session_factory
):
    before = _versions(session_factory, seeded["minute"])
    assert [v.version_no for v in before] == [1]
    assert before[0].contact_bindings == {}

    response = _bind(client, headers, seeded, {"p1": str(seeded["zhang"])})
    assert response.status_code == 200
    assert response.json()["version_no"] == 2

    after = _versions(session_factory, seeded["minute"])
    assert [v.version_no for v in after] == [1, 2]
    assert after[0].contact_bindings == {}
    assert after[1].contact_bindings == {"p1": str(seeded["zhang"])}


def test_repeated_confirmation_overwrites_instead_of_appending(client, headers, seeded, session_factory):
    _bind(client, headers, seeded, {"p1": str(seeded["zhang"])})
    second = _bind(client, headers, seeded, {"p1": str(seeded["li"])})
    assert second.status_code == 200
    assert second.json()["version_no"] == 3

    latest = _versions(session_factory, seeded["minute"])[-1]
    assert list(latest.contact_bindings.keys()) == ["p1"]
    assert latest.contact_bindings["p1"] == str(seeded["li"])


def test_unknown_person_ref_is_rejected_before_any_version_write(client, headers, seeded, session_factory):
    response = _bind(client, headers, seeded, {"p99": str(seeded["zhang"])})
    assert response.status_code == 422
    assert [v.version_no for v in _versions(session_factory, seeded["minute"])] == [1]


def test_binding_to_a_foreign_org_contact_is_rejected(client, headers, seeded, session_factory):
    response = _bind(client, headers, seeded, {"p1": str(seeded["zhang_other"])})
    assert response.status_code == 422
    assert [v.version_no for v in _versions(session_factory, seeded["minute"])] == [1]


def test_write_back_updates_the_lead_role_from_the_binding(client, headers, crm, seeded):
    _bind(client, headers, seeded, {"p1": str(seeded["zhang"])})
    response = client.post(_url(seeded, "/write-back"), headers=headers)
    assert response.status_code == 200
    assert response.json()["applied"][0]["role"] == "采购总监"
    _, args = crm.calls[0]
    assert args["lead_id"] == seeded["lead"]
    assert args["contact_id"] == seeded["zhang"]
    assert args["role"] == "采购总监"


def test_every_endpoint_rejects_a_task_from_another_visit(client, headers, seeded):
    foreign = ("/api/sai/visits/" + str(seeded["visit"]) + "/minutes/"
               + str(seeded["minute2"]))
    probes = [
        ("post", foreign + "/match-contacts", {}),
        ("post", foreign + "/contact-bindings", {"bindings": {}}),
        ("get", foreign + "/review", None),
        ("post", foreign + "/write-back", None),
    ]
    for method, path, body in probes:
        response = client.request(method, path, json=body, headers=headers)
        assert response.status_code == 404, (method, path, response.text)

