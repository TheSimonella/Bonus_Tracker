"""
Bank Bonus Tracker — configuration.

SQLite by default; data lives in `instance/bonus_tracker.db`.
Single-user local app — no secret rotation worries, but still don't commit
the .env file if you make one.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(exist_ok=True)


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-not-for-prod-change-me")

    # SQLite — single file at ./instance/bonus_tracker.db
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{INSTANCE_DIR / 'bonus_tracker.db'}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # User defaults — change these
    DEFAULT_STATE = "MI"
