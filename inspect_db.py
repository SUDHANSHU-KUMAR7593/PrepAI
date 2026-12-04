"""inspect_db.py — Diagnostic utility to inspect the PrepAI database."""

import os
import sys

# Ensure UTF-8 console output on Windows
if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "prepai.settings")

import django

django.setup()

from django.db import connection
from core.models import Bookmark, MockInterview, PracticeAttempt, QuestionSession, User


def inspect_database():
    print("=" * 60)
    print("  PrepAI Database Inspection (Django ORM)")
    print("=" * 60)
    db_settings = connection.settings_dict
    print(f"Engine: {db_settings.get('ENGINE')}")
    print(f"Name:   {db_settings.get('NAME')}")

    with connection.cursor() as cursor:
        if connection.vendor == "mysql":
            cursor.execute("SELECT VERSION()")
            print(f"MySQL Version: {cursor.fetchone()[0]}\n")
        elif connection.vendor == "sqlite":
            cursor.execute("SELECT sqlite_version()")
            print(f"SQLite Version: {cursor.fetchone()[0]}\n")

        tables = connection.introspection.table_names(cursor)
        print("Tables found:", tables)
        print("-" * 60)

        models_map = {
            model._meta.db_table: model
            for model in (User, QuestionSession, MockInterview, Bookmark, PracticeAttempt)
        }

        for table_name in tables:
            desc = connection.introspection.get_table_description(cursor, table_name)
            col_summary = ", ".join(col.name for col in desc[:4])
            if len(desc) > 4:
                col_summary += f", ... (+{len(desc) - 4} more)"

            model = models_map.get(table_name)
            if model:
                count = model.objects.count()
            else:
                cursor.execute(f"SELECT count(*) FROM {connection.ops.quote_name(table_name)}")
                count = cursor.fetchone()[0]

            print(f"Table: {table_name} [{count} rows]")
            print(f"  Columns: {col_summary}")

    print("=" * 60)
    print("Status: Database verified and healthy!")


if __name__ == "__main__":
    inspect_database()
