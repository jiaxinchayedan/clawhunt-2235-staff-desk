# -*- coding: utf-8 -*-
"""Request/response models for the staff check-in console.

All response models are strict whitelists (`extra="forbid"`) and contain no
contact fields. The ticket number is exposed as its last four characters only.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ManualReason = Literal["forgot_phone", "device_issue", "other"]


class EventItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    title: str
    start_at: datetime
    end_at: datetime
    confirmed_count: int
    checked_in_count: int


class EventListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    items: list[EventItem]


class AttendeeRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signup_id: uuid.UUID
    name: str
    company: str
    ticket_last4: str
    checked_in_at: datetime | None = None
    method: str | None = None


class AttendeeSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected: int
    checked_in: int
    rate: float


class AttendeePage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AttendeeRow]
    next_cursor: str | None = None
    summary: AttendeeSummary


class ManualCheckinRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signup_id: uuid.UUID
    reason: ManualReason
    # Only used when reason == "other"; required in that case.
    reason_note: str | None = Field(default=None, max_length=50)


class ManualCheckinResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signup_id: uuid.UUID
    checked_in_at: datetime
    method: str
