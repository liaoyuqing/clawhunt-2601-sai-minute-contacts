"""Runtime configuration read from environment variables only."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    db_schema: str


def get_settings() -> Settings:
    return Settings(
        database_url=os.environ.get("SAI_DATABASE_URL", ""),
        db_schema=os.environ.get("SAI_DB_SCHEMA", "sai_2601"),
    )
