# -*- coding: utf-8 -*-
"""Staff check-in console endpoints.

① GET  /api/mini/staff/events                      今天有哪些活动
② GET  /api/mini/staff/events/{id}/attendees      签到名单（分页/筛选/搜索）
③ POST /api/mini/staff/events/{id}/manual-checkins 手动补签
"""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_session, get_now, require_staff
from app.iam.base import Viewer
from app.schemas.staff import (
    AttendeePage,
    EventListResponse,
    ManualCheckinRequest,
    ManualCheckinResponse,
)
from app.services.attendees import get_visible_event, list_attendees, list_events
from app.services.manual import create_manual_checkin

router = APIRouter(prefix="/api/mini/staff")


@router.get("/events", response_model=EventListResponse)
def get_events(
    day: date = Query(..., alias="date"),
    db: Session = Depends(db_session),
    viewer: Viewer = Depends(require_staff),
) -> EventListResponse:
    return EventListResponse(**list_events(db, viewer, day))


@router.get("/events/{event_id}/attendees", response_model=AttendeePage)
def get_attendees(
    event_id: uuid.UUID,
    status_filter: str = Query("all", alias="status"),
    q: str | None = Query(None),
    cursor: str | None = Query(None),
    db: Session = Depends(db_session),
    viewer: Viewer = Depends(require_staff),
) -> AttendeePage:
    data = list_attendees(
        db, viewer, event_id, status_filter=status_filter, q=q, cursor=cursor
    )
    return AttendeePage(**data)


@router.post(
    "/events/{event_id}/manual-checkins", response_model=ManualCheckinResponse
)
def post_manual_checkin(
    event_id: uuid.UUID,
    payload: ManualCheckinRequest,
    db: Session = Depends(db_session),
    viewer: Viewer = Depends(require_staff),
    now=Depends(get_now),
) -> ManualCheckinResponse:
    event = get_visible_event(db, viewer, event_id)
    result = create_manual_checkin(db, viewer, event, payload, now)
    return ManualCheckinResponse(**result)
