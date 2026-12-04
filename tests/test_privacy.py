# -*- coding: utf-8 -*-
"""Acceptance criterion 4: attendee responses never contain contact keys."""
from __future__ import annotations

from tests.conftest import STAFF_HEADERS

FORBIDDEN = {"phone", "mobile", "email", "wechat", "weixin"}


def _walk_keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _walk_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_keys(item)


def test_attendees_response_has_no_contact_keys(client, seed):
    response = client.get(
        f"/api/mini/staff/events/{seed['event_id']}/attendees",
        params={"status": "all"},
        headers=STAFF_HEADERS,
    )
    assert response.status_code == 200
    keys = {key.lower() for key in _walk_keys(response.json())}
    assert keys & FORBIDDEN == set()


def test_manual_checkin_response_has_no_contact_keys(client, seed):
    response = client.post(
        f"/api/mini/staff/events/{seed['event_id']}/manual-checkins",
        json={"signup_id": str(seed["confirmed"][20]), "reason": "forgot_phone"},
        headers=STAFF_HEADERS,
    )
    assert response.status_code == 200
    keys = {key.lower() for key in _walk_keys(response.json())}
    assert keys & FORBIDDEN == set()


def test_list_events_response_has_no_contact_keys(client, seed):
    response = client.get(
        "/api/mini/staff/events",
        params={"date": "2026-05-20"},
        headers=STAFF_HEADERS,
    )
    assert response.status_code == 200
    keys = {key.lower() for key in _walk_keys(response.json())}
    assert keys & FORBIDDEN == set()
