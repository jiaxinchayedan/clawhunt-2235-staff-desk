# -*- coding: utf-8 -*-
"""FastAPI entry point for the staff check-in console."""
from __future__ import annotations

from fastapi import FastAPI

import app.models.event  # noqa: F401 - register tables on Base.metadata
from app.api.mini import staff_events

app = FastAPI(title="会员空间 · 员工签到台接口", version="1.0.0")
app.include_router(staff_events.router)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}
