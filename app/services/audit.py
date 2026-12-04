# -*- coding: utf-8 -*-
"""Audit trail writer.

Audit rows are written in their own transaction so a rejected manual check-in
still leaves a record. Every write is attributed to the acting staff member.
"""
from __future__ import annotations

import uuid

from sqlalchemy.exc import SQLAlchemyError

from app.db.session import SessionLocal
from app.models.event import AuditLog


def record_audit(
    *,
    actor_id: uuid.UUID,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    event_id: uuid.UUID | None,
    action: str,
    result_code: str,
    detail: dict | None = None,
) -> None:
    session = SessionLocal()
    try:
        session.add(
            AuditLog(
                org_id=org_id,
                site_id=site_id,
                created_by=actor_id,
                actor_id=actor_id,
                event_id=event_id,
                action=action,
                result_code=result_code,
                detail=detail or {},
            )
        )
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise
    finally:
        session.close()
