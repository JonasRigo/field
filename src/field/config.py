import os, sqlite3
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    threads: Literal[2, 4, 6] = 6
    idle: int = Field(default=180, ge=30, le=1800)
    auto: bool = True


root = Path("/work")
state = root / "state"


def settings():
    path = state / "settings.json"
    return (
        Settings.model_validate_json(path.read_bytes()) if path.exists() else Settings()
    )


def connect():
    os.umask(0o077)
    state.mkdir(exist_ok=True)
    db = sqlite3.connect(state / "field.db")
    db.execute("PRAGMA secure_delete=ON")
    db.executescript(
        """
    CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY, kind TEXT, record TEXT, active INTEGER);
    CREATE TABLE IF NOT EXISTS locators(id TEXT PRIMARY KEY, record TEXT);
    CREATE TABLE IF NOT EXISTS manuals(id TEXT PRIMARY KEY, record TEXT, reviewed INTEGER);
    CREATE VIRTUAL TABLE IF NOT EXISTS sections USING fts5(id UNINDEXED,title,body);
    """
    )
    return db


def active(db, kind):
    from .schemas import Asset

    row = db.execute(
        "SELECT record FROM assets WHERE kind=? AND active=1", (kind,)
    ).fetchone()
    return Asset.model_validate_json(row[0]) if row else None
