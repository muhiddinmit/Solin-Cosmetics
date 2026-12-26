"""
Enables PostgreSQL extensions (pg_trgm) when migrating on Neon PostgreSQL / PostgreSQL.
No-ops safely on non-PostgreSQL test runners.
"""
from django.db import migrations


def enable_postgres_extensions(apps, schema_editor) -> None:
    if schema_editor.connection.vendor != "postgresql":
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")


def noop_reverse(apps, schema_editor) -> None:
    return


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(enable_postgres_extensions, reverse_code=noop_reverse),
    ]
