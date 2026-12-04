# -*- coding: utf-8 -*-
"""Today's events endpoint and cross-site isolation."""
from __future__ import annotations

from app.iam.stub import SITE_B
from tests.conftest import SITE_B_HEADERS, STAFF_HEADERS, TODAY, create_event


def test_today_events_with_counts(client, seed):
    response = client.get(
        "/api/mini/staff/events", params={"date": TODAY.isoformat()}, headers=STAFF_HEADERS
    )
    assert response.status_code == 200
    data = response.json()
    assert data["date"] == TODAY.isoformat()
    assert len(data["items"]) == 1
    item = data["items"][0]
    assert item["title"] == "春季资源对接会"
    assert item["confirmed_count"] == 35
    assert item["checked_in_count"] == 12


def test_empty_day_returns_empty_list(client, seed):
    response = client.get(
        "/api/mini/staff/events", params={"date": "2026-05-21"}, headers=STAFF_HEADERS
    )
    assert response.status_code == 200
    assert response.json()["items"] == []


def test_other_site_event_is_hidden(client, engine, seed):
    site_b_event = create_event(engine, title="B站活动", site_id=SITE_B)
    response = client.get(
        f"/api/mini/staff/events/{site_b_event}/attendees", headers=STAFF_HEADERS
    )
    assert response.status_code == 404

    # The other-site staff member cannot see site A's event either.
    response = client.get(
        f"/api/mini/staff/events/{seed['event_id']}/attendees", headers=SITE_B_HEADERS
    )
    assert response.status_code == 404
