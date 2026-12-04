# -*- coding: utf-8 -*-
"""Runtime configuration loaded exclusively from environment variables.

Secrets and database URLs must never be committed to the repository. See
`.env.example` for the supported variable names.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    app_env: str
    site_timezone: str
    page_size: int
    max_query_length: int


def load_settings() -> Settings:
    return Settings(
        database_url=os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://postgres@127.0.0.1:5432/demo2235",
        ),
        app_env=os.getenv("APP_ENV", "local"),
        # The site timezone decides what "today" means for the staff console.
        site_timezone=os.getenv("SITE_TIMEZONE", "Asia/Shanghai"),
        page_size=int(os.getenv("ATTENDEES_PAGE_SIZE", "30")),
        max_query_length=int(os.getenv("ATTENDEES_MAX_QUERY_LENGTH", "50")),
    )


settings = load_settings()
