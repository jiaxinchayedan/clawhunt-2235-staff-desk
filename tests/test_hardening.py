# -*- coding: utf-8 -*-
"""Regression tests for the v2 hardening pass (independent review findings)."""
from __future__ import annotations

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.event import EventSignup
from tests.conftest import STAFF_HEADERS, TODAY, create_event, create_signup


def test_date_out_of_range_is_422_not_500(client, seed):
    response = client.get(
        "/api/mini/staff/events", params={"date": "0001-01-01"}, headers=STAFF_HEADERS
    )
    assert response.status_code == 422
    assert response.json()["detail"]["error_code"] == "INVALID_DATE"


def test_nul_in_q_is_422_not_500(client, seed):
    response = client.get(
        f"/api/mini/staff/events/{seed['event_id']}/attendees",
        params={"q": "a\x00b"},
        headers=STAFF_HEADERS,
    )
    assert response.status_code == 422
    assert response.json()["detail"]["error_code"] == "INVALID_QUERY"


def test_percent_and_underscore_are_literal(client, seed):
    for term in ("%", "_", "%%"):
        response = client.get(
            f"/api/mini/staff/events/{seed['event_id']}/attendees",
            params={"q": term},
            headers=STAFF_HEADERS,
        )
        assert response.status_code == 200, response.text
        assert response.json()["items"] == []


def test_checked_in_count_matches_summary_after_status_change(client, engine):
    event_id = create_event(engine, title="口径一致性活动")
    first = create_signup(engine, event_id, index=1, checked_in=True)
    create_signup(engine, event_id, index=2, checked_in=True)

    with Session(engine) as session:
        session.execute(
            update(EventSignup)
            .where(EventSignup.id == first)
            .values(status="waitlisted")
        )
        session.commit()

    events = client.get(
        "/api/mini/staff/events", params={"date": TODAY.isoformat()}, headers=STAFF_HEADERS
    ).json()["items"]
    card = next(item for item in events if item["id"] == str(event_id))
    page = client.get(
        f"/api/mini/staff/events/{event_id}/attendees", headers=STAFF_HEADERS
    ).json()

    assert card["confirmed_count"] == 1
    assert card["checked_in_count"] == 1
    assert page["summary"]["checked_in"] == 1
    assert card["checked_in_count"] == page["summary"]["checked_in"]
