"""Optional MongoDB / MongoDB Atlas client, health check, and CRUD repository with SQLite fallback."""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Any
from app.database.config import settings

_mongo_client = None


def get_mongo_client():
    """Return a PyMongo MongoClient if MONGODB_URI is configured, else None."""
    global _mongo_client
    uri = (settings.MONGODB_URI or "").strip()
    if not uri:
        return None
    if _mongo_client is None:
        from pymongo import MongoClient  # type: ignore

        _mongo_client = MongoClient(uri, serverSelectionTimeoutMS=3000, connectTimeoutMS=3000)
    return _mongo_client


def get_mongo_db():
    client = get_mongo_client()
    if client is None:
        return None
    return client[settings.MONGODB_DB_NAME]


def get_mongo_status() -> dict[str, Any]:
    """Actually ping MongoDB when MONGODB_URI is configured; never claim connected without ping."""
    uri = (settings.MONGODB_URI or "").strip()
    if not uri:
        return {
            "configured": False,
            "connected": False,
            "database": settings.MONGODB_DB_NAME,
            "active_backend": "sqlite_fallback",
            "note": "MONGODB_URI is not set. Using local SQLite database as fallback.",
        }
    try:
        client = get_mongo_client()
        client.admin.command("ping")
        return {
            "configured": True,
            "connected": True,
            "database": settings.MONGODB_DB_NAME,
            "active_backend": "mongodb",
            "note": "Connected to MongoDB and ping succeeded.",
        }
    except Exception as exc:
        return {
            "configured": True,
            "connected": False,
            "database": settings.MONGODB_DB_NAME,
            "active_backend": "sqlite_fallback",
            "error": str(exc),
            "note": "MongoDB unreachable; falling back to SQLite.",
        }


class MongoRepository:
    """Clean CRUD wrapper for RetailSight collections (users, products, inventory, shelves, inspections, tasks, alerts)."""

    COLLECTIONS = ("users", "stores", "shelves", "products", "inventory", "inspections", "tasks", "alerts")

    def __init__(self, db=None):
        self.db = db if db is not None else get_mongo_db()

    @property
    def is_available(self) -> bool:
        return self.db is not None

    def ensure_indexes(self) -> None:
        if self.db is None:
            return
        self.db.users.create_index("email", unique=True)
        self.db.products.create_index("sku", unique=True)
        self.db.stores.create_index("code", unique=True)
        self.db.shelves.create_index([("store_id", 1), ("code", 1)], unique=True)
        self.db.inventory.create_index([("store_id", 1), ("shelf_id", 1), ("product_id", 1)], unique=True)
        for col in self.COLLECTIONS:
            self.db[col].create_index("id", unique=True, sparse=True)

    def upsert_by_id(self, collection: str, doc: dict[str, Any]) -> dict[str, Any]:
        if self.db is None:
            raise RuntimeError("MongoDB is not configured or connected.")
        payload = {**doc, "updated_at": datetime.now(timezone.utc)}
        if "id" in payload and payload["id"] is not None:
            self.db[collection].update_one({"id": payload["id"]}, {"$set": payload}, upsert=True)
        else:
            self.db[collection].insert_one(payload)
        return payload

    def find_all(self, collection: str, query: dict[str, Any] | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if self.db is None:
            return []
        cursor = self.db[collection].find(query or {}, {"_id": 0}).limit(limit)
        return list(cursor)

    def find_one(self, collection: str, query: dict[str, Any]) -> dict[str, Any] | None:
        if self.db is None:
            return None
        return self.db[collection].find_one(query, {"_id": 0})

    def delete_by_id(self, collection: str, record_id: int) -> int:
        if self.db is None:
            return 0
        res = self.db[collection].delete_one({"id": record_id})
        return res.deleted_count
