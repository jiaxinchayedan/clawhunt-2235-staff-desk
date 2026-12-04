# -*- coding: utf-8 -*-
"""Shared fixtures.

Tests run against a real PostgreSQL 16 database (TEST_DATABASE_URL, default
`demo2235_test`). The schema is created by running the Alembic migration, so
the tests also prove that the migration matches the models. Each test starts
from empty tables.
"""
from __future__ import annotations

import os
import uuid
from datetime import date, datetime, timedelta, timezone

os.environ.setdefault(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://postgres@127.0.0.1:5432/demo2235_test",
)
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ.setdefault("APP_ENV", "test")

import psycopg  # noqa: E402
import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.api.deps import get_now  # noqa: E402
from app.iam.stub import ORG_ID, SITE_A, SITE_B, USER_ADMIN  # noqa: E402
from app.main import app  # noqa: E402
from app.models.event import Event, EventCheckin, EventSignup  # noqa: E402

TEST_DATABASE_URL = os.environ["TEST_DATABASE_URL"]
ADMIN_URL = os.getenv("TEST_ADMIN_URL", "postgresql://postgres@127.0.0.1:5432/postgres")

# Frozen "now": 2026-05-20 17:55 China time (09:55 UTC).
NOW = datetime(2026, 5, 20, 9, 55, 0, tzinfo=timezone.utc)
TODAY = date(2026, 5, 20)
STAFF_HEADERS = {"Authorization": "Bearer demo-staff-token"}
ADMIN_HEADERS = {"Authorization": "Bearer demo-admin-token"}
MEMBER_HEADERS = {"Authorization": "Bearer demo-member-token"}
SITE_B_HEADERS = {"Authorization": "Bearer demo-site-b-staff-token"}


def _ensure_database() -> None:
    target = make_url(TEST_DATABASE_URL)
    if "test" not in (target.database or "").lower():
        raise RuntimeError(f"refusing to use non-test database {target.database!r}")
    admin = make_url(ADMIN_URL)
    with psycopg.connect(
        host=admin.host,
        port=admin.port or 5432,
        user=admin.username,
        password=admin.password,
        dbname=admin.database,
        autocommit=True,
    ) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (target.database,)
        ).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{target.database}"')


@pytest.fixture(scope="session")
def engine():
    _ensure_database()
    cfg = Config(str(os.path.join(os.path.dirname(os.path.dirname(__file__)), "alembic.ini")))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.upgrade(cfg, "head")
    eng = create_engine(TEST_DATABASE_URL, pool_pre_ping=True, future=True)
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def clean_tables(engine):
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE audit_logs, event_checkins, event_signups, "
                "events RESTART IDENTITY CASCADE"
            )
        )
    yield


@pytest.fixture(autouse=True)
def frozen_clock():
    app.dependency_overrides[get_now] = lambda: NOW
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def create_event(
    engine,
    *,
    title: str = "春季资源对接会",
    site_id: uuid.UUID = SITE_A,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    status: str = "published",
) -> uuid.UUID:
    with Session(engine) as session:
        event = Event(
            org_id=ORG_ID,
            site_id=site_id,
            created_by=USER_ADMIN,
            title=title,
            start_at=start_at or (NOW + timedelta(hours=1)),
            end_at=end_at or (NOW + timedelta(hours=3)),
            status=status,
        )
        session.add(event)
        session.commit()
        return event.id


def create_signup(
    engine,
    event_id: uuid.UUID,
    *,
    index: int,
    status: str = "confirmed",
    name: str | None = None,
    company: str | None = None,
    checked_in: bool = False,
    method: str = "qr",
) -> uuid.UUID:
    with Session(engine) as session:
        signup = EventSignup(
            org_id=ORG_ID,
            site_id=SITE_A,
            created_by=USER_ADMIN,
            event_id=event_id,
            user_id=uuid.uuid4(),
            status=status,
            attendee_name=name or f"会员{index:02d}",
            company_name=company or f"虚构企业{index:02d}",
            ticket_no=f"TI20260520{index:06d}",
            created_at=NOW + timedelta(seconds=index),
        )
        session.add(signup)
        session.flush()
        if checked_in:
            session.add(
                EventCheckin(
                    org_id=ORG_ID,
                    site_id=SITE_A,
                    created_by=USER_ADMIN,
                    event_id=event_id,
                    signup_id=signup.id,
                    method=method,
                    operator_id=USER_ADMIN,
                    operator_name="员工小周",
                    reason="device_issue" if method == "manual" else None,
                    checked_in_at=NOW + timedelta(minutes=5),
                )
            )
        session.commit()
        return signup.id


@pytest.fixture
def seed(engine) -> dict:
    event_id = create_event(engine)
    confirmed: list[uuid.UUID] = []
    for index in range(1, 36):
        confirmed.append(
            create_signup(
                engine,
                event_id,
                index=index,
                company="蓝海测试企业" if index == 5 else None,
                checked_in=index <= 12,
                method="manual" if index % 4 == 0 else "qr",
            )
        )
    waitlisted = create_signup(engine, event_id, index=90, status="waitlisted")
    pending = create_signup(engine, event_id, index=91, status="pending_review")
    return {
        "event_id": event_id,
        "confirmed": confirmed,
        "waitlisted": waitlisted,
        "pending": pending,
    }
