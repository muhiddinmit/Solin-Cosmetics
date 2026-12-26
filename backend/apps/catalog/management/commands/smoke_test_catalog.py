"""Live PostgreSQL smoke verification for Phase 4 Catalog & Product Detail endpoints."""
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from rest_framework.test import APIClient


class Command(BaseCommand):
    help = "Executes live catalog filter, PostgreSQL FTS, JSONB, sort, and detail probes."

    def handle(self, *args, **options):
        client = APIClient()
        probes = [
            "/api/v1/catalog/filters-metadata/",
            "/api/v1/catalog/products/?category=face-care&skin_type=DRY,SENSITIVE&in_stock=true&sort=price_asc",
            "/api/v1/catalog/products/?hair_type=DAMAGED&benefit=damaged-hair-repair",
            "/api/v1/catalog/products/?ingredient=centella-asiatica&on_sale=true&sort=best_selling",
            "/api/v1/catalog/products/?q=barrier%20ceramide%20cream&sort=most_popular",
            "/api/v1/catalog/products/centella-ceramide-barrier-recovery-cream/",
        ]
        self.stdout.write(f"Database vendor: {connection.vendor}")
        for url in probes:
            res = client.get(url, HTTP_HOST="localhost")
            if res.status_code != 200:
                raise CommandError(f"Probe failed ({res.status_code}) on {url}: {res.data}")
            summary = (
                f"count={res.data.get('count')}"
                if "count" in res.data
                else f"keys={list(res.data.keys())}"
            )
            self.stdout.write(self.style.SUCCESS(f"  [200 OK] {url} -> {summary}"))
