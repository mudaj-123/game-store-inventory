import os
import threading
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth import hash_password
from app.database import Base
from app.models import IdentificationStatus, InventoryTransaction, Platform, Product, Role, User
from app.services.inventory_service import BusinessError, scan

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        not os.getenv("TEST_POSTGRES_URL"),
        reason="需要通过 TEST_POSTGRES_URL 提供专用 PostgreSQL 测试库",
    ),
]


def test_two_requests_competing_for_last_unit():
    engine = create_engine(os.environ["TEST_POSTGRES_URL"], pool_size=4)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        user = User(
            username="concurrent-admin",
            password_hash=hash_password("password123"),
            role=Role.ADMIN,
        )
        product = Product(
            barcode="0000000012345",
            game_name="并发测试假游戏",
            normalized_name="并发测试假游戏",
            platform=Platform.PS5,
            quantity=1,
            low_stock_threshold=0,
            overstock_threshold=10,
            identification_status=IdentificationStatus.CONFIRMED,
            metadata_source="MANUAL",
            manually_verified=True,
        )
        db.add_all([user, product])
        db.commit()
        user_id = user.id
        product_id = product.id

    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    lock = threading.Lock()

    def sell_last_unit():
        with factory() as db:
            user = db.get(User, user_id)
            barrier.wait(timeout=10)
            try:
                scan(db, user, uuid4(), "0000000012345", "OUT")
                outcome = "OK"
            except BusinessError as exc:
                db.rollback()
                outcome = exc.code
            with lock:
                outcomes.append(outcome)

    threads = [threading.Thread(target=sell_last_unit) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
        assert not thread.is_alive()

    assert sorted(outcomes) == ["OK", "OUT_OF_STOCK"]
    with factory() as db:
        assert db.get(Product, product_id).quantity == 0
        sales = db.scalars(
            select(InventoryTransaction).where(
                InventoryTransaction.product_id == product_id,
                InventoryTransaction.operation_type == "SALE_OUT",
            )
        ).all()
        assert len(sales) == 1

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_concurrent_duplicate_scan_id_only_changes_stock_once():
    engine = create_engine(os.environ["TEST_POSTGRES_URL"], pool_size=4)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        user = User(
            username="idempotent-admin",
            password_hash=hash_password("password123"),
            role=Role.ADMIN,
        )
        product = Product(
            barcode="0000000098765",
            game_name="幂等测试假游戏",
            normalized_name="幂等测试假游戏",
            platform=Platform.PS4,
            quantity=0,
            low_stock_threshold=0,
            overstock_threshold=10,
            identification_status=IdentificationStatus.CONFIRMED,
            metadata_source="MANUAL",
            manually_verified=True,
        )
        db.add_all([user, product])
        db.commit()
        user_id, product_id = user.id, product.id

    barrier = threading.Barrier(2)
    shared_scan_id = uuid4()
    results: list[dict] = []

    def receive_duplicate():
        with factory() as db:
            barrier.wait(timeout=10)
            result = scan(
                db,
                db.get(User, user_id),
                shared_scan_id,
                "0000000098765",
                "IN",
            )
            with lock:
                results.append(result)

    lock = threading.Lock()
    threads = [threading.Thread(target=receive_duplicate) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
        assert not thread.is_alive()

    assert len(results) == 2
    assert sorted(result["idempotent_replay"] for result in results) == [False, True]
    with factory() as db:
        assert db.get(Product, product_id).quantity == 1
        assert db.scalar(
            select(InventoryTransaction).where(
                InventoryTransaction.client_scan_id == str(shared_scan_id)
            )
        )

    Base.metadata.drop_all(engine)
    engine.dispose()
