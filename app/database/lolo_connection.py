"""Lazy connection for reading guide metadata, independent of topo_db."""
from contextlib import contextmanager
from functools import lru_cache
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import SQLAlchemyError


def load_config():
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def resolver_enabled():
    load_config()
    flag = os.getenv("LOLO_RESOLVER_ENABLED", "false").strip().lower()
    if flag not in ("true", "false"):
        raise ValueError("LOLO_RESOLVER_ENABLED must be true or false")
    return flag == "true"


@lru_cache(maxsize=1)
def lolo_engine():
    load_config()
    database = os.getenv("LOLO_DB_NAME", "lolo_app_db")
    if database != "lolo_app_db":
        raise ValueError("Expected LOLO_DB_NAME=lolo_app_db")
    if ("LOLO_DB_USER" in os.environ) != ("LOLO_DB_PASSWORD" in os.environ):
        raise ValueError("Set LOLO_DB_USER and LOLO_DB_PASSWORD together")

    def setting(key):
        value = os.getenv("LOLO_DB_" + key, os.getenv("DB_" + key))
        if not value:
            raise ValueError(f"Missing LOLO_DB_{key} or DB_{key}")
        return value

    url = URL.create("postgresql+psycopg", username=setting("USER"),
                     password=setting("PASSWORD"), host=setting("HOST"),
                     port=int(setting("PORT")), database=database,
                     query={"sslmode": setting("SSLMODE")})
    return create_engine(url, pool_pre_ping=True, hide_parameters=True,
                         connect_args={"connect_timeout": 10,
                                       "options": "-c default_transaction_read_only=on -c statement_timeout=15000"})


@contextmanager
def guide_connection():
    """The caller receives only a verified read-only transaction."""
    try:
        with lolo_engine().connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            db, mode = conn.execute(text(
                "SELECT current_database(), current_setting('transaction_read_only')"
            )).one()
            if db != "lolo_app_db" or mode != "on":
                raise ValueError("Expected a read-only transaction on lolo_app_db")
            yield conn
    except SQLAlchemyError as exc:
        code = getattr(getattr(exc, "orig", None), "sqlstate", None)
        raise ValueError(f"Lolo lookup failed ({code or type(exc).__name__}). Check connection and SELECT grants.") from None
