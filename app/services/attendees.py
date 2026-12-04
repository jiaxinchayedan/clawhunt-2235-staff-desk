# -*- coding: utf-8 -*-
"""Staff console queries: today's events and the paginated attendee list."""
from __future__ import annotations

import base64
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select, tuple_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.iam.base import Viewer
from app.models.event import Event, EventCheckin, EventSignup

STATUS_VALUES = ("all", "checked_in", "not_checked_in")


def site_day_bounds(day: date) -> tuple[datetime, datetime]:
    """Return the [00:00, 24:00) UTC bounds of a calendar day at the site."""
    tz = ZoneInfo(settings.site_timezone)
    try:
        start = datetime.combine(day, time.min, tzinfo=tz).astimezone(timezone.utc)
        return start, start + timedelta(days=1)
    except (OverflowError, ValueError) as exc:
        raise HTTPException(
            status_code=422,
            detail={"error_code": "INVALID_DATE", "message": "日期超出可处理范围"},
        ) from exc


def get_visible_event(db: Session, viewer: Viewer, event_id: uuid.UUID) -> Event:
    event = db.execute(
        select(Event).where(
            Event.id == event_id,
            Event.site_id == viewer.site_id,
            Event.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "EVENT_NOT_FOUND", "message": "活动不存在"},
        )
    return event


def list_events(db: Session, viewer: Viewer, day: date) -> dict:
    start, end = site_day_bounds(day)
    events = db.execute(
        select(Event)
        .where(
            Event.site_id == viewer.site_id,
            Event.deleted_at.is_(None),
            Event.start_at < end,
            Event.end_at > start,
        )
        .order_by(Event.start_at.asc(), Event.id.asc())
    ).scalars().all()
    if not events:
        return {"date": day, "items": []}

    ids = [event.id for event in events]
    confirmed = dict(
        db.execute(
            select(EventSignup.event_id, func.count())
            .where(
                EventSignup.event_id.in_(ids),
                EventSignup.status == "confirmed",
                EventSignup.deleted_at.is_(None),
            )
            .group_by(EventSignup.event_id)
        ).all()
    )
    # Same join and filters as the attendee summary, so the "checked in"
    # number is identical on the event card and on the attendee list.
    checked = dict(
        db.execute(
            select(EventCheckin.event_id, func.count(func.distinct(EventCheckin.signup_id)))
            .join(EventSignup, EventSignup.id == EventCheckin.signup_id)
            .where(
                EventCheckin.event_id.in_(ids),
                EventCheckin.deleted_at.is_(None),
                EventSignup.status == "confirmed",
                EventSignup.deleted_at.is_(None),
            )
            .group_by(EventCheckin.event_id)
        ).all()
    )
    return {
        "date": day,
        "items": [
            {
                "id": event.id,
                "title": event.title,
                "start_at": event.start_at,
                "end_at": event.end_at,
                "confirmed_count": int(confirmed.get(event.id, 0)),
                "checked_in_count": int(checked.get(event.id, 0)),
            }
            for event in events
        ],
    }


def encode_cursor(created_at: datetime, signup_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{signup_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        raw_time, raw_id = raw.split("|", 1)
        return datetime.fromisoformat(raw_time), uuid.UUID(raw_id)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(
            status_code=422,
            detail={"error_code": "INVALID_CURSOR", "message": "分页游标无效"},
        ) from exc


def _summary(db: Session, event_id: uuid.UUID) -> dict:
    expected = db.execute(
        select(func.count())
        .select_from(EventSignup)
        .where(
            EventSignup.event_id == event_id,
            EventSignup.status == "confirmed",
            EventSignup.deleted_at.is_(None),
        )
    ).scalar_one()
    checked_in = db.execute(
        select(func.count(func.distinct(EventCheckin.signup_id)))
        .select_from(EventCheckin)
        .join(EventSignup, EventSignup.id == EventCheckin.signup_id)
        .where(
            EventCheckin.event_id == event_id,
            EventCheckin.deleted_at.is_(None),
            EventSignup.status == "confirmed",
            EventSignup.deleted_at.is_(None),
        )
    ).scalar_one()
    if expected:
        rate = float(
            (Decimal(checked_in) * 100 / Decimal(expected)).quantize(
                Decimal("0.1"), rounding=ROUND_HALF_UP
            )
        )
    else:
        rate = 0.0
    return {"expected": int(expected), "checked_in": int(checked_in), "rate": rate}


def list_attendees(
    db: Session,
    viewer: Viewer,
    event_id: uuid.UUID,
    *,
    status_filter: str,
    q: str | None,
    cursor: str | None,
) -> dict:
    if status_filter not in STATUS_VALUES:
        raise HTTPException(
            status_code=422,
            detail={
                "error_code": "INVALID_STATUS",
                "message": "status 只能是 all / checked_in / not_checked_in",
            },
        )
    if q is not None and "\x00" in q:
        raise HTTPException(
            status_code=422,
            detail={"error_code": "INVALID_QUERY", "message": "q 含非法字符"},
        )
    if q is not None and len(q) > settings.max_query_length:
        raise HTTPException(
            status_code=422,
            detail={
                "error_code": "QUERY_TOO_LONG",
                "message": f"q 最长 {settings.max_query_length} 个字符",
            },
        )

    event = get_visible_event(db, viewer, event_id)

    stmt = (
        select(
            EventSignup.id,
            EventSignup.attendee_name,
            EventSignup.company_name,
            EventSignup.ticket_no,
            EventSignup.created_at,
            EventCheckin.checked_in_at,
            EventCheckin.method,
        )
        .outerjoin(
            EventCheckin,
            and_(
                EventCheckin.signup_id == EventSignup.id,
                EventCheckin.event_id == event.id,
                EventCheckin.deleted_at.is_(None),
            ),
        )
        .where(
            EventSignup.event_id == event.id,
            EventSignup.status == "confirmed",
            EventSignup.deleted_at.is_(None),
        )
    )
    if status_filter == "checked_in":
        stmt = stmt.where(EventCheckin.id.is_not(None))
    elif status_filter == "not_checked_in":
        stmt = stmt.where(EventCheckin.id.is_(None))

    if q:
        # Treat % and _ as literal characters so a search term cannot turn
        # into a wildcard that silently returns the whole page.
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{escaped}%"
        stmt = stmt.where(
            or_(
                EventSignup.attendee_name.ilike(like, escape="\\"),
                EventSignup.company_name.ilike(like, escape="\\"),
                func.right(EventSignup.ticket_no, 4).ilike(like, escape="\\"),
            )
        )

    if cursor:
        cursor_time, cursor_id = decode_cursor(cursor)
        stmt = stmt.where(
            tuple_(EventSignup.created_at, EventSignup.id)
            > tuple_(cursor_time, cursor_id)
        )

    stmt = stmt.order_by(
        EventSignup.created_at.asc(), EventSignup.id.asc()
    ).limit(settings.page_size + 1)
    rows = db.execute(stmt).all()

    has_more = len(rows) > settings.page_size
    rows = rows[: settings.page_size]
    next_cursor = (
        encode_cursor(rows[-1].created_at, rows[-1].id) if has_more and rows else None
    )

    items = [
        {
            "signup_id": row.id,
            "name": row.attendee_name,
            "company": row.company_name,
            "ticket_last4": row.ticket_no[-4:],
            "checked_in_at": row.checked_in_at,
            "method": row.method,
        }
        for row in rows
    ]
    return {
        "items": items,
        "next_cursor": next_cursor,
        "summary": _summary(db, event.id),
    }
