"""Safe, non-destructive schema migrations for SQLite and PostgreSQL."""
from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def apply_safe_migrations(engine: Engine) -> None:
    """Add missing columns safely via ALTER TABLE without altering or deleting existing records."""
    dialect = engine.dialect.name
    if dialect not in ("sqlite", "postgresql"):
        return

    dt_col = "TIMESTAMP WITH TIME ZONE" if dialect == "postgresql" else "DATETIME"
    desired_columns: dict[str, list[tuple[str, str]]] = {
        "users": [
            ("token_version", "INTEGER NOT NULL DEFAULT 0"),
            ("last_login_at", dt_col),
            ("last_seen_at", dt_col),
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

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    with engine.begin() as conn:
        for table, cols in desired_columns.items():
            if table not in existing_tables:
                continue
            existing = {col["name"] for col in inspector.get_columns(table)}
            for col_name, col_def in cols:
                if col_name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}"))
