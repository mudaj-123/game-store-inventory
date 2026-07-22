from uuid import uuid4

from app.database import SessionLocal
from app.models import IdentificationStatus, Platform, Product
from app.services.catalog_service import normalize_name


def product(quantity=0):
    with SessionLocal() as db:
        item = Product(barcode="0012345678905", game_name="测试游戏", normalized_name=normalize_name("测试游戏"), platform=Platform.PS5, quantity=quantity, low_stock_threshold=1, overstock_threshold=10, identification_status=IdentificationStatus.CONFIRMED, metadata_source="MANUAL", manually_verified=True)
        db.add(item)
        db.commit()


def scan(client, operation, scan_id=None):
    return client.post("/api/scans", json={"client_scan_id": str(scan_id or uuid4()), "barcode": "0012345678905", "operation": operation})


def test_known_product_in_and_out(client):
    product()
    assert scan(client, "IN").json()["quantity_after"] == 1
    assert scan(client, "OUT").json()["quantity_after"] == 0


def test_zero_stock_cannot_go_negative(client):
    product()
    response = scan(client, "OUT")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "OUT_OF_STOCK"


def test_idempotent_scan(client):
    product()
    scan_id = uuid4()
    assert scan(client, "IN", scan_id).json()["quantity_after"] == 1
    replay = scan(client, "IN", scan_id).json()
    assert replay["quantity_after"] == 1
    assert replay["idempotent_replay"] is True


def test_unknown_out_is_rejected(client):
    response = client.post("/api/scans", json={"client_scan_id": str(uuid4()), "barcode": "0000000012345", "operation": "OUT"})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "UNKNOWN_BARCODE"


def test_manual_unknown_keeps_leading_zero(client):
    response = client.post("/api/scans/resolve-unknown", json={"client_scan_id": str(uuid4()), "barcode": "0000000012345", "operation": "IN", "game_name": "手工游戏", "platform": "PS4", "pending": False})
    assert response.status_code == 200
    assert response.json()["product"]["barcode"] == "0000000012345"


def test_different_scan_ids_count_same_barcode(client):
    product()
    assert scan(client, "IN").json()["quantity_after"] == 1
    assert scan(client, "IN").json()["quantity_after"] == 2


def test_undo_creates_reversal_without_deleting_original(client):
    product()
    original = scan(client, "IN").json()
    undone = client.post("/api/transactions/undo-last")
    assert undone.status_code == 200
    assert undone.json()["quantity_after"] == 0
    history = client.get("/api/transactions").json()["items"]
    assert {item["id"] for item in history} >= {
        original["transaction_id"],
        undone.json()["transaction_id"],
    }


def test_same_transaction_cannot_be_reversed_twice(client):
    product(1)
    original = scan(client, "OUT").json()
    path = f"/api/transactions/{original['transaction_id']}/reverse"
    assert client.post(path).status_code == 200
    response = client.post(path)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "ALREADY_REVERSED"
