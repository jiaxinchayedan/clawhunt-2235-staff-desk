# -*- coding: utf-8 -*-
"""Acceptance criterion 2: manual check-in validation, 409 and audit."""
from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.event import AuditLog, EventCheckin
from tests.conftest import STAFF_HEADERS


def _post(client, event_id, payload):
    return client.post(
        f"/api/mini/staff/events/{event_id}/manual-checkins",
        json=payload,
        headers=STAFF_HEADERS,
    )


def _audit_count(engine, code=None) -> int:
    with Session(engine) as session:
        stmt = select(func.count()).select_from(AuditLog)
        if code:
            stmt = stmt.where(AuditLog.result_code == code)
        return session.execute(stmt).scalar_one()


def test_missing_reason_is_422(client, seed):
    response = _post(client, seed["event_id"], {"signup_id": str(seed["confirmed"][20])})
    assert response.status_code == 422


def test_invalid_reason_is_422(client, seed):
    response = _post(
        client,
        seed["event_id"],
        {"signup_id": str(seed["confirmed"][20]), "reason": "because"},
    )
    assert response.status_code == 422


def test_other_reason_requires_note(client, seed):
    response = _post(
        client,
        seed["event_id"],
        {"signup_id": str(seed["confirmed"][20]), "reason": "other"},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["error_code"] == "REASON_NOTE_REQUIRED"


def test_other_reason_note_over_50_is_422(client, seed):
    response = _post(
        client,
        seed["event_id"],
        {
            "signup_id": str(seed["confirmed"][20]),
            "reason": "other",
            "reason_note": "x" * 51,
        },
    )
    assert response.status_code == 422


def test_successful_manual_checkin_writes_audit(client, engine, seed):
    signup_id = seed["confirmed"][20]
    response = _post(
        client,
        seed["event_id"],
        {"signup_id": str(signup_id), "reason": "device_issue"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["signup_id"] == str(signup_id)
    assert body["method"] == "manual"

    with Session(engine) as session:
        row = session.execute(
            select(EventCheckin).where(EventCheckin.signup_id == signup_id)
        ).scalars().one()
        assert row.method == "manual"
        assert row.operator_id is not None
    assert _audit_count(engine, "ok") == 1


def test_duplicate_manual_checkin_is_409(client, engine, seed):
    signup_id = seed["confirmed"][0]  # already checked in by the fixture
    response = _post(
        client,
        seed["event_id"],
        {"signup_id": str(signup_id), "reason": "forgot_phone"},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["error_code"] == "ALREADY_CHECKED_IN"
    assert _audit_count(engine, "duplicate") == 1

    with Session(engine) as session:
        count = session.execute(
            select(func.count())
            .select_from(EventCheckin)
            .where(EventCheckin.signup_id == signup_id)
        ).scalar_one()
    assert count == 1


def test_waitlisted_signup_is_404(client, seed):
    response = _post(
        client,
        seed["event_id"],
        {"signup_id": str(seed["waitlisted"]), "reason": "device_issue"},
    )
    assert response.status_code == 404
    assert response.json()["detail"]["error_code"] == "SIGNUP_NOT_FOUND"


def test_unknown_signup_is_404(client, seed):
    response = _post(
        client,
        seed["event_id"],
        {"signup_id": str(uuid.uuid4()), "reason": "device_issue"},
    )
    assert response.status_code == 404


def test_manual_checkin_raises_checked_in_count(client, seed):
    _post(
        client,
        seed["event_id"],
        {"signup_id": str(seed["confirmed"][20]), "reason": "device_issue"},
    )
    response = client.get(
        f"/api/mini/staff/events/{seed['event_id']}/attendees",
        params={"status": "checked_in"},
        headers=STAFF_HEADERS,
    )
    assert response.status_code == 200
    assert len(response.json()["items"]) == 13
