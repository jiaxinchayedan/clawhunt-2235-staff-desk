# -*- coding: utf-8 -*-
"""Manual check-in for members who forgot their phone or hit a device issue."""
from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.iam.base import Viewer
from app.models.event import Event, EventCheckin, EventSignup
from app.schemas.staff import ManualCheckinRequest
from app.services.audit import record_audit


def _audit(viewer: Viewer, event_id: uuid.UUID, code: str, detail: dict) -> None:
    assert viewer.user_id is not None and viewer.org_id is not None
    record_audit(
        actor_id=viewer.user_id,
        org_id=viewer.org_id,
        site_id=viewer.site_id,
        event_id=event_id,
        action="staff.manual_checkin",
        result_code=code,
        detail=detail,
    )


def create_manual_checkin(
    db: Session,
    viewer: Viewer,
    event: Event,
    payload: ManualCheckinRequest,
    now: datetime,
) -> dict:
    assert viewer.user_id is not None and viewer.org_id is not None

    if payload.reason == "other" and not (payload.reason_note or "").strip():
        raise HTTPException(
            status_code=422,
            detail={
                "error_code": "REASON_NOTE_REQUIRED",
                "field": "reason_note",
                "message": "reason=other 时必须填写不超过 50 字的说明",
            },
        )

    signup = db.execute(
        select(EventSignup).where(
            EventSignup.id == payload.signup_id,
            EventSignup.event_id == event.id,
            EventSignup.status == "confirmed",
            EventSignup.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if signup is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error_code": "SIGNUP_NOT_FOUND",
                "message": "该活动下没有可补签的确认报名",
            },
        )

    reason_text = payload.reason
    if payload.reason == "other" and payload.reason_note:
        reason_text = f"other: {payload.reason_note.strip()}"

    stmt = (
        pg_insert(EventCheckin)
        .values(
            id=uuid.uuid4(),
            org_id=viewer.org_id,
            site_id=viewer.site_id,
            created_by=viewer.user_id,
            event_id=event.id,
            signup_id=signup.id,
            method="manual",
            operator_id=viewer.user_id,
            operator_name=viewer.display_name,
            reason=reason_text[:160],
            checked_in_at=now,
        )
        .on_conflict_do_nothing(
            index_elements=["signup_id"],
            index_where=EventCheckin.deleted_at.is_(None),
        )
        .returning(EventCheckin.id)
    )
    inserted_id = db.execute(stmt).scalar_one_or_none()
    if inserted_id is None:
        db.rollback()
        _audit(viewer, event.id, "duplicate", {"signup_id": str(signup.id)})
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error_code": "ALREADY_CHECKED_IN",
                "message": "该会员已签到，不能重复补签",
            },
        )
    db.commit()

    _audit(
        viewer,
        event.id,
        "ok",
        {"signup_id": str(signup.id), "reason": payload.reason},
    )
    return {
        "signup_id": signup.id,
        "checked_in_at": now,
        "method": "manual",
    }
