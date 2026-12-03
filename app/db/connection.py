import os
import psycopg2
import psycopg2.extras
from urllib.parse import quote_plus


def get_connection():
    """PostgreSQL connection.

    In the cloud, set DATABASE_URL (e.g. the Neon connection string).
    Locally, the DB_* variables from .env are used instead.
    """
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return psycopg2.connect(url, connect_timeout=10)
    return psycopg2.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ.get("DB_NAME", "law_db"),
        user=os.environ.get("DB_USER", "postgres"),
        password=os.environ.get("DB_PASSWORD", ""),
        connect_timeout=10,
    )


_mongo_client = None


def _mongo_uri():
    uri = os.environ.get("MONGO_URI", "").strip()
    if uri:
        return uri  # e.g. mongodb+srv://user:pass@cluster0.xxxx.mongodb.net/
    if not os.environ.get("MONGO_HOST"):
        return None  # MongoDB not configured -> chat history disabled
    host = os.environ["MONGO_HOST"]
    port = int(os.environ.get("MONGO_PORT", "27017"))
    user = quote_plus(os.environ.get("MONGO_USER", "mongo"))
    password = quote_plus(os.environ.get("MONGO_PASSWORD", ""))
    return f"mongodb://{user}:{password}@{host}:{port}/"


def get_mongo_db():
    global _mongo_client
    try:
        from pymongo import MongoClient
        if _mongo_client is None:
            uri = _mongo_uri()
            if uri is None:
                return None
            _mongo_client = MongoClient(uri, serverSelectionTimeoutMS=3000)
        db_name = os.environ.get("MONGO_DB", "law_chat")
        return _mongo_client[db_name]
    except Exception as e:
        print(f"[MongoDB] Connection failed: {e}")
        return None
