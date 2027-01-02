"""
Enterprise PostgreSQL / Neon Serverless Database Configuration Builder.

Key capabilities:
1. Single source of truth via `DATABASE_URL` (PostgreSQL primary engine).
2. Strict production enforcement: SQLite or missing `DATABASE_URL` raises `ImproperlyConfigured`.
3. Neon Serverless optimizations for Django 5.2 + psycopg v3:
   - `CONN_HEALTH_CHECKS = True` + `connect_timeout` to recover transparently from Neon scale-to-zero wakeups.
   - Automatic detection of Neon PgBouncer `-pooler` endpoints: disables server-side cursors and sets
     `prepare_threshold = None` to prevent `DuplicatePreparedStatement` errors in transaction pooling mode.
   - Preserves `sslmode=require` and Neon's `channel_binding=require` libpq parameters cleanly.
4. Cross-project safety guard (`EXPECTED_DB_NAME`): prevents accidental connection or migration against
   another project's Neon database (e.g., an unrelated project database).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

POSTGRES_ENGINES = {
    "django.db.backends.postgresql",
    "django.db.backends.postgresql_psycopg2",
}
POSTGRES_SCHEMES = {"postgres", "postgresql", "pgsql"}


def _clean_env_value(raw: str | None) -> str:
    if raw is None:
        return ""
    cleaned = raw.strip()
    if cleaned.lower().startswith("psql "):
        cleaned = cleaned[5:].strip()
    while len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {"'", '"'}:
        cleaned = cleaned[1:-1].strip()
    return cleaned


def _parse_bool(value: str | None, default: bool) -> bool:
    cleaned = _clean_env_value(value)
    if cleaned == "":
        return default
    return cleaned.lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int) -> int:
    cleaned = _clean_env_value(value)
    if cleaned == "":
        return default
    return int(cleaned)


def build_database_config(
    *,
    backend_dir: Path,
    database_url: str | None = None,
    require_postgres: bool = False,
    allow_dev_sqlite_fallback: bool = False,
    expected_db_name: str | None = None,
) -> dict[str, Any]:
    """
    Constructs a Django `DATABASES['default']` dictionary tuned for Neon PostgreSQL.
    """
    raw_url = _clean_env_value(
        database_url if database_url is not None else os.getenv("DATABASE_URL", "")
    )

    if not raw_url:
        if require_postgres or not allow_dev_sqlite_fallback:
            raise ImproperlyConfigured(
                "DATABASE_URL is not configured. Provide your Solin Cosmetics Neon PostgreSQL "
                "connection string in Render Environment Variables / `.env` "
                "(e.g. postgresql://user:pass@ep-....neon.tech/cosmetics_db?sslmode=require)."
            )
        return {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": backend_dir / "db_dev.sqlite3",
        }

    parsed_url = urlparse(raw_url)
    scheme = (parsed_url.scheme or "").lower()

    if require_postgres and scheme not in POSTGRES_SCHEMES:
        raise ImproperlyConfigured(
            f"SQLite and non-PostgreSQL engines ('{scheme}') are prohibited in production. "
            "Configure a valid Neon PostgreSQL DATABASE_URL starting with postgresql://."
        )

    ssl_require = _parse_bool(os.getenv("DB_SSL_REQUIRE"), default=True)
    hostname = (parsed_url.hostname or "").lower()
    is_neon_pooler = "-pooler." in hostname or _parse_bool(
        os.getenv("DB_USE_PGBOUNCER"), default=False
    )

    # For PgBouncer transaction poolers (-pooler), force CONN_MAX_AGE=0 (unless DB_POOLER_CONN_MAX_AGE is set)
    # because Neon PgBouncer manages server pooling; for direct compute, default to 600s.
    if is_neon_pooler:
        conn_max_age = _parse_int(os.getenv("DB_POOLER_CONN_MAX_AGE"), default=0)
    else:
        conn_max_age = _parse_int(os.getenv("DB_CONN_MAX_AGE"), default=600)
    connect_timeout = _parse_int(os.getenv("DB_CONNECT_TIMEOUT"), default=15)

    db_config = dj_database_url.parse(
        raw_url,
        conn_max_age=conn_max_age,
        conn_health_checks=True,
        ssl_require=ssl_require if scheme in POSTGRES_SCHEMES else False,
    )

    if db_config.get("ENGINE") in POSTGRES_ENGINES:
        db_config["ENGINE"] = "django.db.backends.postgresql"
        db_name = str(db_config.get("NAME") or "").strip()

        # Cross-project database isolation guard
        resolved_expected = _clean_env_value(
            expected_db_name
            if expected_db_name is not None
            else os.getenv("EXPECTED_DB_NAME", "")
        )
        if resolved_expected and db_name != resolved_expected:
            raise ImproperlyConfigured(
                f"Database isolation guard blocked connection: DATABASE_URL points to database "
                f"'{db_name}', which does not match EXPECTED_DB_NAME='{resolved_expected}'."
            )

        # Explicitly guard against accidental Fragrance House DB reuse
        lowered_target = f"{hostname}/{db_name}".lower()
        if "fragrance" in lowered_target:
            raise ImproperlyConfigured(
                "Safety block: DATABASE_URL appears to reference a 'fragrance' database/host. "
                "Please use a separate Neon project and database dedicated to Solin Cosmetics."
            )

        options: dict[str, Any] = dict(db_config.get("OPTIONS") or {})
        query_params = parse_qs(parsed_url.query)

        if "sslmode" in query_params and query_params["sslmode"]:
            options["sslmode"] = query_params["sslmode"][0]
        elif ssl_require:
            options.setdefault("sslmode", "require")

        if "channel_binding" in query_params and query_params["channel_binding"]:
            options["channel_binding"] = query_params["channel_binding"][0]

        options.setdefault("connect_timeout", connect_timeout)
        options.setdefault("application_name", "solin_cosmetics_marketplace")

        if is_neon_pooler:
            db_config["DISABLE_SERVER_SIDE_CURSORS"] = True
            # Disable psycopg3 automatic server-side prepared statements on PgBouncer transaction poolers
            options["prepare_threshold"] = None

        db_config["OPTIONS"] = options
        db_config["CONN_HEALTH_CHECKS"] = True
        db_config["ATOMIC_REQUESTS"] = False

    return db_config


def mask_database_info(db_settings: dict[str, Any]) -> dict[str, Any]:
    """Returns non-sensitive diagnostic metadata about the configured database."""
    engine = db_settings.get("ENGINE", "")
    host = str(db_settings.get("HOST") or "")
    name = str(db_settings.get("NAME") or "")
    options = db_settings.get("OPTIONS") or {}
    is_postgres = engine == "django.db.backends.postgresql"
    return {
        "engine": engine,
        "is_postgresql": is_postgres,
        "is_neon_cloud": "neon.tech" in host.lower(),
        "is_pgbouncer_pooler": "-pooler." in host.lower()
        or bool(db_settings.get("DISABLE_SERVER_SIDE_CURSORS")),
        "host": host or "local",
        "database_name": Path(name).name if not is_postgres and name else name,
        "port": str(db_settings.get("PORT") or ("5432" if is_postgres else "")),
        "sslmode": options.get("sslmode", "disabled" if not is_postgres else "prefer"),
        "conn_max_age": db_settings.get("CONN_MAX_AGE", 0),
        "conn_health_checks": db_settings.get("CONN_HEALTH_CHECKS", False),
    }
