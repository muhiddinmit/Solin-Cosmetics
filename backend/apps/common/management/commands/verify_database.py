"""
Diagnostic & verification command for Solin Cosmetics Neon PostgreSQL connection.
Usage:
    python backend/manage.py verify_database
    python backend/manage.py verify_database --require-postgres
"""
from __future__ import annotations

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from config.database import mask_database_info


class Command(BaseCommand):
    help = "Verifies database connectivity, Neon PostgreSQL parameters, SSL, and migration status."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--require-postgres",
            action="store_true",
            help="Fail with non-zero exit code if the active database is not PostgreSQL.",
        )

    def handle(self, *args, **options) -> None:
        info = mask_database_info(settings.DATABASES["default"])
        self.stdout.write("=== Solin Cosmetics Database Configuration ===")
        self.stdout.write(f"  Engine             : {info['engine']}")
        self.stdout.write(f"  Host               : {info['host']}")
        self.stdout.write(f"  Database Name      : {info['database_name']}")
        self.stdout.write(f"  Neon Cloud         : {info['is_neon_cloud']}")
        self.stdout.write(f"  PgBouncer Pooler   : {info['is_pgbouncer_pooler']}")
        self.stdout.write(f"  SSL Mode           : {info['sslmode']}")
        self.stdout.write(f"  Conn Max Age (s)   : {info['conn_max_age']}")
        self.stdout.write(f"  Conn Health Checks : {info['conn_health_checks']}")

        if options["require_postgres"] and not info["is_postgresql"]:
            raise CommandError(
                "Active database is NOT PostgreSQL. Set DATABASE_URL in `.env` to your "
                "dedicated Solin Cosmetics Neon PostgreSQL connection string."
            )

        if not info["is_postgresql"]:
            self.stdout.write(
                self.style.WARNING(
                    "  Notice: DATABASE_URL is currently empty; running on local dev fallback. "
                    "Add your dedicated Solin Cosmetics Neon PostgreSQL DATABASE_URL in `.env`."
                )
            )

        with connection.cursor() as cursor:
            if connection.vendor == "postgresql":
                cursor.execute("SELECT version(), current_database(), current_user;")
                pg_version, current_db, current_user = cursor.fetchone()
                self.stdout.write(f"  PostgreSQL Server  : {pg_version.split(',')[0]}")
                self.stdout.write(f"  Connected DB/Role  : {current_db} (as {current_user})")
            else:
                cursor.execute("SELECT 1;")
                cursor.fetchone()

        executor = MigrationExecutor(connection)
        targets = executor.loader.graph.leaf_nodes()
        plan = executor.migration_plan(targets)
        applied_count = len(executor.loader.applied_migrations)

        self.stdout.write(f"  Applied Migrations : {applied_count}")
        if plan:
            self.stdout.write(
                self.style.WARNING(
                    f"  Pending Migrations : {len(plan)} (run `python backend/manage.py migrate`)"
                )
            )
        else:
            self.stdout.write(self.style.SUCCESS("  Pending Migrations : 0 (schema up to date)"))
