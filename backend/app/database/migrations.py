"""Safe, non-destructive SQLite schema migrations for newly added columns."""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Engine


def apply_safe_migrations(engine: Engine) -> None:
    """Add missing columns safely via ALTER TABLE without altering or deleting existing records."""
    if not str(engine.url).startswith("sqlite"):
        return

    desired_columns: dict[str, list[tuple[str, str]]] = {
        "users": [
            ("token_version", "INTEGER NOT NULL DEFAULT 0"),
        ],
        "real_cctv_cameras": [
            ("section", "VARCHAR(80) DEFAULT ''"),
            ("rack", "VARCHAR(60) DEFAULT ''"),
            ("aisle", "VARCHAR(60) DEFAULT ''"),
        ],
        "real_cctv_events": [
            ("section", "VARCHAR(80) DEFAULT ''"),
            ("rack", "VARCHAR(60) DEFAULT ''"),
            ("aisle", "VARCHAR(60) DEFAULT ''"),
            ("product_category", "VARCHAR(80) DEFAULT ''"),
            ("brand", "VARCHAR(100) DEFAULT ''"),
            ("arrangement_change_score", "FLOAT DEFAULT 0.0"),
        ],
    }

    with engine.begin() as conn:
        for table, cols in desired_columns.items():
            existing_rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
            if not existing_rows:
                continue
            existing = {r[1] for r in existing_rows}
            for col_name, col_def in cols:
                if col_name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}"))
