import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect


def test_alembic_upgrades_empty_sqlite_database(tmp_path: Path):
    database_path = tmp_path / "migration.db"
    url = f"sqlite:///{database_path}"
    environment = {**os.environ, "DATABASE_URL": url, "AUTO_IMPORT_LOCAL_CATALOG": "false"}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).parents[1],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    inspector = inspect(create_engine(url))
    expected = {
        "alembic_version",
        "users",
        "catalog_entries",
        "products",
        "inventory_transactions",
        "inventory_alerts",
        "catalog_imports",
        "push_subscriptions",
    }
    assert expected <= set(inspector.get_table_names())

    product_checks = {item["name"] for item in inspector.get_check_constraints("products")}
    assert "ck_products_quantity_nonnegative" in product_checks
    transaction_indexes = {
        item["name"]: item for item in inspector.get_indexes("inventory_transactions")
    }
    assert transaction_indexes["ix_inventory_transactions_client_scan_id"]["unique"] == 1


@pytest.mark.skipif(
    not os.getenv("TEST_POSTGRES_URL"),
    reason="需要通过 TEST_POSTGRES_URL 提供专用 PostgreSQL 测试库",
)
def test_postgresql_migrations():
    environment = {
        **os.environ,
        "DATABASE_URL": os.environ["TEST_POSTGRES_URL"],
        "AUTO_IMPORT_LOCAL_CATALOG": "false",
    }
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).parents[1],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
