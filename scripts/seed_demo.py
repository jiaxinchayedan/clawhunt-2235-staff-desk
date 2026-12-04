# -*- coding: utf-8 -*-
"""Create a fictional demo day: one event, 35 confirmed signups, 12 check-ins.

Usage: python scripts/seed_demo.py
Requires DATABASE_URL and a migrated database.
"""
from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.iam.stub import ORG_ID, SITE_A, USER_ADMIN  # noqa: E402
from app.models.event import Event, EventCheckin, EventSignup  # noqa: E402


def main() -> int:
    tz = ZoneInfo(settings.site_timezone)
    now = datetime.now(timezone.utc)
    start_at = now + timedelta(hours=1)
    end_at = now + timedelta(hours=3)

    with Session(engine) as session:
        event = Event(
            org_id=ORG_ID,
            site_id=SITE_A,
            created_by=USER_ADMIN,
            title="演示活动 · 虚构资源对接会",
            start_at=start_at,
            end_at=end_at,
            status="published",
        )
        session.add(event)
        session.flush()

        for index in range(1, 36):
            signup = EventSignup(
                org_id=ORG_ID,
                site_id=SITE_A,
                created_by=USER_ADMIN,
                event_id=event.id,
                user_id=uuid.uuid4(),
                status="confirmed",
                attendee_name=f"演示会员{index:02d}",
                company_name=f"虚构企业{index:02d}",
                ticket_no=f"TI{now:%Y%m%d}{index:06d}",
                created_at=now + timedelta(seconds=index),
            )
            session.add(signup)
            session.flush()
            if index <= 12:
                session.add(
                    EventCheckin(
                        org_id=ORG_ID,
                        site_id=SITE_A,
                        created_by=USER_ADMIN,
                        event_id=event.id,
                        signup_id=signup.id,
                        method="manual" if index % 4 == 0 else "qr",
                        operator_id=USER_ADMIN,
                        operator_name="员工小周",
                        reason="device_issue" if index % 4 == 0 else None,
                        checked_in_at=now,
                    )
                )

        for index, status in ((90, "waitlisted"), (91, "pending_review")):
            session.add(
                EventSignup(
                    org_id=ORG_ID,
                    site_id=SITE_A,
                    created_by=USER_ADMIN,
                    event_id=event.id,
                    user_id=uuid.uuid4(),
                    status=status,
                    attendee_name=f"演示候补{index}",
                    company_name="虚构企业",
                    ticket_no=f"TI{now:%Y%m%d}{index:06d}",
                    created_at=now + timedelta(seconds=index),
                )
            )
        session.commit()

    print(f"event_id={event.id}")
    print(f"date={start_at.astimezone(tz).date().isoformat()}")
    print("checked_in=12 confirmed=35")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
