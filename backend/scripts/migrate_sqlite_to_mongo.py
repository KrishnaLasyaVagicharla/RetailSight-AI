"""Non-destructive, idempotent SQLite -> MongoDB migration script.

Reads `backend/retailsight.db` in READ-ONLY mode, preserves all integer IDs and
relationships, and performs idempotent upserts into MongoDB so re-running
never creates duplicates and never modifies SQLite.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database.config import settings  # noqa: E402
from app.database.mongo import MongoRepository, get_mongo_client, get_mongo_db  # noqa: E402

TABLE_TO_COLLECTION = [
    ("users", "users", "email"),
    ("stores", "stores", "code"),
    ("shelves", "shelves", "id"),
    ("products", "products", "sku"),
    ("inventory", "inventory", "id"),
    ("shelf_inspections", "inspections", "id"),
    ("employee_tasks", "tasks", "id"),
    ("alerts", "alerts", "id"),
]


def _normalize_row(row: sqlite3.Row) -> dict:
    doc = dict(row)
    doc["migrated_from"] = "sqlite"
    doc["migrated_at"] = datetime.now(timezone.utc)
    return doc


def migrate_sqlite_to_mongo(sqlite_path: Path, mongo_db=None) -> dict[str, int]:
    if not sqlite_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {sqlite_path}")

    if mongo_db is None:
        client = get_mongo_client()
        if client is None:
            raise RuntimeError("MONGODB_URI is not configured. Set MONGODB_URI in .env before running migration.")
        client.admin.command("ping")
        mongo_db = get_mongo_db()

    repo = MongoRepository(mongo_db)
    repo.ensure_indexes()

    # Open SQLite in strict read-only URI mode so existing data can never be altered
    ro_uri = f"file:{sqlite_path.resolve().as_posix()}?mode=ro"
    con = sqlite3.connect(ro_uri, uri=True)
    con.row_factory = sqlite3.Row

    counts: dict[str, int] = {}
    try:
        for table_name, col_name, unique_key in TABLE_TO_COLLECTION:
            rows = con.execute(f"SELECT * FROM {table_name}").fetchall()
            migrated = 0
            for row in rows:
                doc = _normalize_row(row)
                filter_query = {unique_key: doc[unique_key]} if unique_key in doc else {"id": doc["id"]}
                mongo_db[col_name].update_one(filter_query, {"$set": doc}, upsert=True)
                migrated += 1
            counts[col_name] = migrated
    finally:
        con.close()

    return counts


def main():
    parser = argparse.ArgumentParser(description="Safely migrate RetailSight AI SQLite data to MongoDB.")
    parser.add_argument(
        "--sqlite-path",
        default=str(BACKEND_DIR / "retailsight.db"),
        help="Path to source SQLite database (opened read-only).",
    )
    args = parser.parse_args()

    print(f"Source SQLite (read-only): {args.sqlite_path}")
    print(f"Target MongoDB DB: {settings.MONGODB_DB_NAME}")
    summary = migrate_sqlite_to_mongo(Path(args.sqlite_path))
    print("Migration completed (idempotent upserts):")
    for col, n in summary.items():
        print(f"  - {col}: {n} document(s) synced")


if __name__ == "__main__":
    main()
