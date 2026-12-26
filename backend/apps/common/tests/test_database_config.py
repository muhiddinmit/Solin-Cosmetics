"""
Automated tests for Neon PostgreSQL DATABASE_URL configuration architecture,
PgBouncer pooler optimizations, production SQLite prohibition, and cross-project isolation guards.
"""
from __future__ import annotations

import io
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError

from config.database import build_database_config, mask_database_info


class TestNeonPostgreSQLConfigurationArchitecture:
    def test_neon_direct_postgresql_url_configuration(self, tmp_path: Path):
        neon_direct_url = (
            "postgresql://solin_owner:StrongSecret123@ep-solin-beauty-102938.ap-northeast-2.aws.neon.tech"
            "/solin_cosmetics?sslmode=require"
        )
        cfg = build_database_config(
            backend_dir=tmp_path,
            database_url=neon_direct_url,
            require_postgres=True,
            allow_dev_sqlite_fallback=False,
            expected_db_name="solin_cosmetics",
        )
        assert cfg["ENGINE"] == "django.db.backends.postgresql"
        assert cfg["NAME"] == "solin_cosmetics"
        assert cfg["HOST"] == "ep-solin-beauty-102938.ap-northeast-2.aws.neon.tech"
        assert cfg["CONN_HEALTH_CHECKS"] is True
        assert cfg["CONN_MAX_AGE"] == 600
        assert cfg["OPTIONS"]["sslmode"] == "require"
        assert cfg["OPTIONS"]["connect_timeout"] == 15
        assert cfg["OPTIONS"]["application_name"] == "solin_cosmetics_marketplace"
        assert not cfg.get("DISABLE_SERVER_SIDE_CURSORS", False)

        masked = mask_database_info(cfg)
        assert masked["is_postgresql"] is True
        assert masked["is_neon_cloud"] is True
        assert masked["is_pgbouncer_pooler"] is False
        assert "StrongSecret123" not in str(masked)

    def test_neon_pooler_url_disables_prepared_statements_and_preserves_channel_binding(
        self, tmp_path: Path
    ):
        neon_pooler_url = (
            "postgresql://solin_owner:StrongSecret123@"
            "ep-solin-beauty-102938-pooler.ap-northeast-2.aws.neon.tech"
            "/solin_cosmetics?sslmode=require&channel_binding=require"
        )
        cfg = build_database_config(
            backend_dir=tmp_path,
            database_url=neon_pooler_url,
            require_postgres=True,
        )
        assert cfg["ENGINE"] == "django.db.backends.postgresql"
        assert cfg["DISABLE_SERVER_SIDE_CURSORS"] is True
        assert cfg["CONN_MAX_AGE"] == 0
        assert cfg["OPTIONS"]["prepare_threshold"] is None
        assert cfg["OPTIONS"]["sslmode"] == "require"
        assert cfg["OPTIONS"]["channel_binding"] == "require"

    def test_production_strictly_rejects_missing_url_and_sqlite(self, tmp_path: Path):
        with pytest.raises(ImproperlyConfigured, match="DATABASE_URL is not configured"):
            build_database_config(
                backend_dir=tmp_path,
                database_url="",
                require_postgres=True,
                allow_dev_sqlite_fallback=False,
            )

        with pytest.raises(ImproperlyConfigured, match="prohibited in production"):
            build_database_config(
                backend_dir=tmp_path,
                database_url="sqlite:///local_file.sqlite3",
                require_postgres=True,
                allow_dev_sqlite_fallback=False,
            )

    def test_cross_project_isolation_blocks_fragrance_house_or_mismatched_db(
        self, tmp_path: Path
    ):
        # Blocks accidental reuse of Fragrance House database/host
        fragrance_url = (
            "postgresql://owner:secret@ep-calm-meadow-999999.aws.neon.tech/fragrance_house?sslmode=require"
        )
        with pytest.raises(ImproperlyConfigured, match="Safety block"):
            build_database_config(
                backend_dir=tmp_path,
                database_url=fragrance_url,
                require_postgres=True,
            )

        # Blocks mismatched EXPECTED_DB_NAME
        wrong_db_url = (
            "postgresql://owner:secret@ep-new-project-111111.aws.neon.tech/wrong_db?sslmode=require"
        )
        with pytest.raises(ImproperlyConfigured, match="Database isolation guard"):
            build_database_config(
                backend_dir=tmp_path,
                database_url=wrong_db_url,
                require_postgres=True,
                expected_db_name="solin_cosmetics",
            )


@pytest.mark.django_db
class TestVerifyDatabaseCommand:
    def test_verify_database_command_outputs_diagnostics_and_enforces_require_postgres_flag(self):
        out = io.StringIO()
        call_command("verify_database", stdout=out)
        rendered = out.getvalue()
        assert "Solin Cosmetics Database Configuration" in rendered
        assert "Pending Migrations : 0" in rendered

        with pytest.raises(CommandError, match="NOT PostgreSQL"):
            call_command("verify_database", "--require-postgres", stdout=io.StringIO())
