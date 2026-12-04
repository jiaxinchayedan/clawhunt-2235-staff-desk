# -*- coding: utf-8 -*-
"""Acceptance criterion 3: non-staff callers get 403 on all three endpoints."""
from __future__ import annotations

from tests.conftest import ADMIN_HEADERS, MEMBER_HEADERS, STAFF_HEADERS, TODAY


def test_member_forbidden_on_all_three_endpoints(client, seed):
    event_id = seed["event_id"]
    responses = [
        client.get(
            "/api/mini/staff/events",
            params={"date": TODAY.isoformat()},
            headers=MEMBER_HEADERS,
        ),
        client.get(
            f"/api/mini/staff/events/{event_id}/attendees", headers=MEMBER_HEADERS
        ),
        client.post(
            f"/api/mini/staff/events/{event_id}/manual-checkins",
            json={"signup_id": str(seed["confirmed"][20]), "reason": "device_issue"},
            headers=MEMBER_HEADERS,
        ),
    ]
    for response in responses:
        assert response.status_code == 403
        assert response.json()["detail"]["error_code"] == "FORBIDDEN_ROLE"


def test_anonymous_is_401(client, seed):
    response = client.get(
        "/api/mini/staff/events", params={"date": TODAY.isoformat()}
    )
    assert response.status_code == 401


def test_site_admin_allowed(client, seed):
    response = client.get(
        "/api/mini/staff/events",
        params={"date": TODAY.isoformat()},
        headers=ADMIN_HEADERS,
    )
    assert response.status_code == 200
    response = client.get(
        f"/api/mini/staff/events/{seed['event_id']}/attendees", headers=ADMIN_HEADERS
    )
    assert response.status_code == 200


def test_staff_can_read_own_site(client, seed):
    response = client.get(
        f"/api/mini/staff/events/{seed['event_id']}/attendees", headers=STAFF_HEADERS
    )
    assert response.status_code == 200
