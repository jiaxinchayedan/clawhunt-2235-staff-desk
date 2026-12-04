# -*- coding: utf-8 -*-
"""Acceptance criterion 1: pagination, three status filters and q search."""
from __future__ import annotations

from tests.conftest import STAFF_HEADERS, TODAY


def _attendees(client, event_id, **params):
    response = client.get(
        f"/api/mini/staff/events/{event_id}/attendees",
        params=params,
        headers=STAFF_HEADERS,
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_pagination_is_stable_and_complete(client, seed):
    page1 = _attendees(client, seed["event_id"])
    assert len(page1["items"]) == 30
    assert page1["next_cursor"]

    page2 = _attendees(client, seed["event_id"], cursor=page1["next_cursor"])
    assert len(page2["items"]) == 5
    assert page2["next_cursor"] is None

    ids1 = {item["signup_id"] for item in page1["items"]}
    ids2 = {item["signup_id"] for item in page2["items"]}
    assert len(ids1 | ids2) == 35
    assert ids1 & ids2 == set()


def test_three_status_filters(client, seed):
    all_page = _attendees(client, seed["event_id"], status="all")
    checked = _attendees(client, seed["event_id"], status="checked_in")
    not_checked = _attendees(client, seed["event_id"], status="not_checked_in")

    assert len(all_page["items"]) == 30
    assert all_page["summary"] == {"expected": 35, "checked_in": 12, "rate": 34.3}
    assert len(checked["items"]) == 12
    assert all(item["checked_in_at"] is not None for item in checked["items"])
    assert len(not_checked["items"]) == 23
    assert all(item["checked_in_at"] is None for item in not_checked["items"])


def test_search_by_name(client, seed):
    data = _attendees(client, seed["event_id"], q="会员17")
    assert len(data["items"]) == 1
    assert data["items"][0]["name"] == "会员17"


def test_search_by_company(client, seed):
    data = _attendees(client, seed["event_id"], q="蓝海")
    assert len(data["items"]) == 1
    assert data["items"][0]["name"] == "会员05"


def test_search_by_ticket_last4(client, seed):
    data = _attendees(client, seed["event_id"], q="0017")
    assert len(data["items"]) == 1
    assert data["items"][0]["ticket_last4"] == "0017"


def test_full_ticket_number_does_not_match(client, seed):
    data = _attendees(client, seed["event_id"], q="TI20260520000017")
    assert data["items"] == []


def test_q_longer_than_50_is_422(client, seed):
    response = client.get(
        f"/api/mini/staff/events/{seed['event_id']}/attendees",
        params={"q": "x" * 51},
        headers=STAFF_HEADERS,
    )
    assert response.status_code == 422
    assert response.json()["detail"]["error_code"] == "QUERY_TOO_LONG"


def test_invalid_status_is_422(client, seed):
    response = client.get(
        f"/api/mini/staff/events/{seed['event_id']}/attendees",
        params={"status": "cancelled"},
        headers=STAFF_HEADERS,
    )
    assert response.status_code == 422
    assert response.json()["detail"]["error_code"] == "INVALID_STATUS"


def test_invalid_cursor_is_422(client, seed):
    response = client.get(
        f"/api/mini/staff/events/{seed['event_id']}/attendees",
        params={"cursor": "not-a-cursor"},
        headers=STAFF_HEADERS,
    )
    assert response.status_code == 422
    assert response.json()["detail"]["error_code"] == "INVALID_CURSOR"


def test_only_confirmed_signups_are_listed(client, seed):
    data = _attendees(client, seed["event_id"], status="all")
    ids = {item["signup_id"] for item in data["items"]}
    assert str(seed["waitlisted"]) not in ids
    assert str(seed["pending"]) not in ids
    # The summary counts only confirmed signups.
    assert data["summary"]["expected"] == 35
