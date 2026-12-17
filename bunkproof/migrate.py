"""Optional startup migration for Supabase.

When a direct Postgres connection URL is provided (DATABASE_URL or
SUPABASE_DB_URL), run supabase/migrate.sql against it. This creates any
missing tables and adds any missing columns, so deploying on Render is
enough to set up the database.

This module is optional: if psycopg2 is not installed or no URL is given,
nothing happens and the app still starts.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)


def _connection_url() -> str:
    return (
        os.environ.get("DATABASE_URL", "").strip()
        or os.environ.get("SUPABASE_DB_URL", "").strip()
    )


def _sql_path() -> Path:
    # bunkproof/migrate.py -> project root -> supabase/migrate.sql
    return Path(__file__).resolve().parent.parent / "supabase" / "migrate.sql"


def run_migration() -> bool:
    url = _connection_url()
    if not url:
        logger.info("No DATABASE_URL/SUPABASE_DB_URL set; skipping auto-migration.")
        return False
    try:
        import psycopg2  # type: ignore
    except ImportError:
        logger.warning("psycopg2 is not installed; cannot auto-migrate.")
        return False

    path = _sql_path()
    if not path.exists():
        logger.warning("Migration SQL not found at %s; skipping.", path)
        return False

    sql = path.read_text(encoding="utf-8")
    # Supabase requires SSL.
    if "sslmode=" not in url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"

    try:
        conn = psycopg2.connect(url)
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.close()
        logger.info("Auto-migration completed successfully.")
        return True
    except Exception as exc:  # noqa: BLE001
        logger.exception("Auto-migration failed: %s", exc)
        return False
