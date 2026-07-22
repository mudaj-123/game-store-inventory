from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    CatalogEntry,
    IdentificationStatus,
    InventoryAlert,
    InventoryTransaction,
    Product,
    User,
    utcnow,
)
from app.services.catalog_service import normalize_name, validate_barcode
from app.services.notification_service import send_alert_notifications


class BusinessError(Exception):
    def __init__(self, code: str, message: str):
        self.code, self.message = code, message


def transaction_result(tx: InventoryTransaction, replay: bool = False) -> dict:
    return {"success": True, "code": "OK", "message": "操作成功", "product": {"id": tx.product_id, "barcode": tx.barcode_snapshot, "game_name": tx.game_name_snapshot, "platform": tx.platform_snapshot}, "quantity_before": tx.quantity_before, "quantity_after": tx.quantity_after, "transaction_id": tx.id, "alerts_created": [], "idempotent_replay": replay}


def _create_alerts(db: Session, product: Product, before: int, tx: InventoryTransaction) -> list[str]:
    created = []
    if product.quantity == 0 and before > 0:
        kind, message = "SOLD_OUT", f"{product.game_name} 已售罄"
    elif 0 < product.quantity <= product.low_stock_threshold and before > product.low_stock_threshold:
        kind, message = "LOW_STOCK", f"{product.game_name} 库存偏低"
    elif product.overstock_threshold is not None and product.quantity >= product.overstock_threshold and before < product.overstock_threshold:
        kind, message = "OVERSTOCK", f"{product.game_name} 库存偏多"
    else:
        kind = None
    if kind:
        db.add(InventoryAlert(product_id=product.id, alert_type=kind, transaction_id=tx.id, quantity_at_trigger=product.quantity, message=message))
        created.append(kind)
    for alert in db.scalars(select(InventoryAlert).where(InventoryAlert.product_id == product.id, InventoryAlert.status == "OPEN")):
        resolved = (alert.alert_type == "SOLD_OUT" and product.quantity > 0) or (alert.alert_type == "LOW_STOCK" and product.quantity > product.low_stock_threshold)
        if resolved:
            alert.status, alert.resolved_at = "RESOLVED", utcnow()
    return created


def scan(db: Session, user: User, client_scan_id: UUID, barcode: str, operation: str, device_id: str | None = None) -> dict:
    barcode = validate_barcode(barcode)
    scan_id = str(client_scan_id)
    existing = db.scalar(select(InventoryTransaction).where(InventoryTransaction.client_scan_id == scan_id))
    if existing:
        return transaction_result(existing, True)
    product = db.scalar(select(Product).where(Product.barcode == barcode, Product.active.is_(True)).with_for_update())
    if not product:
        catalog = db.scalar(select(CatalogEntry).where(CatalogEntry.barcode == barcode))
        if operation == "OUT":
            raise BusinessError("UNKNOWN_BARCODE", "未知条码，请先入库登记")
        if not catalog:
            raise BusinessError("UNKNOWN_BARCODE_REQUIRES_INPUT", "请补录商品资料")
        if not catalog.verified:
            raise BusinessError("UNKNOWN_BARCODE_REQUIRES_INPUT", "目录记录尚未验证，请确认商品资料")
        product = Product(barcode=barcode, game_name=catalog.game_name, normalized_name=catalog.normalized_name, platform=catalog.platform, region=catalog.region, edition=catalog.edition, language=catalog.language, quantity=0, low_stock_threshold=get_settings().default_low_stock_threshold, overstock_threshold=get_settings().default_overstock_threshold, cover_filename=catalog.cover_filename, identification_status=IdentificationStatus.CATALOG_MATCHED, metadata_source="LOCAL_CATALOG", catalog_entry_id=catalog.id)
        db.add(product)
        db.flush()
    before = product.quantity
    delta = 1 if operation == "IN" else -1
    if delta < 0:
        result = db.execute(update(Product).where(Product.id == product.id, Product.quantity > 0).values(quantity=Product.quantity - 1))
        if result.rowcount != 1:
            raise BusinessError("OUT_OF_STOCK", "库存不足，无法出库")
        db.refresh(product)
    else:
        product.quantity += 1
        db.flush()
    tx = InventoryTransaction(client_scan_id=scan_id, product_id=product.id, barcode_snapshot=product.barcode, game_name_snapshot=product.game_name, platform_snapshot=product.platform.value, operation_type="IN" if delta > 0 else "SALE_OUT", quantity_delta=delta, quantity_before=before, quantity_after=product.quantity, user_id=user.id, device_id=device_id)
    db.add(tx)
    try:
        db.flush()
    except IntegrityError:
        # 两个相同幂等键并发到达时，唯一约束负责裁决；输掉竞争的事务整体回滚后重放首个结果。
        db.rollback()
        replay = db.scalar(
            select(InventoryTransaction).where(
                InventoryTransaction.client_scan_id == scan_id
            )
        )
        if replay:
            return transaction_result(replay, True)
        raise
    alerts = _create_alerts(db, product, before, tx)
    db.commit()
    for alert_type in alerts:
        send_alert_notifications(
            db,
            alert_type,
            f"{product.game_name} 当前库存 {product.quantity} 件",
        )
    result = transaction_result(tx)
    result["alerts_created"] = alerts
    return result


def create_unknown(db: Session, user: User, *, client_scan_id: UUID, barcode: str, game_name: str | None, platform, pending: bool, region: str, edition: str | None, low_stock_threshold: int | None, overstock_threshold: int | None, device_id: str | None) -> dict:
    barcode = validate_barcode(barcode)
    existing = db.scalar(select(InventoryTransaction).where(InventoryTransaction.client_scan_id == str(client_scan_id)))
    if existing:
        return transaction_result(existing, True)
    if db.scalar(select(Product).where(Product.barcode == barcode)):
        return scan(db, user, client_scan_id, barcode, "IN", device_id)
    if not pending and (not game_name or not platform):
        raise BusinessError("INVALID_PRODUCT", "游戏名称和平台为必填项")
    name = f"待识别商品-{barcode[-6:]}" if pending else game_name.strip()
    chosen_platform = platform or __import__("app.models", fromlist=["Platform"]).Platform.PS5
    product = Product(barcode=barcode, game_name=name, normalized_name=normalize_name(name), platform=chosen_platform, region=region, edition=edition, quantity=0, low_stock_threshold=low_stock_threshold if low_stock_threshold is not None else get_settings().default_low_stock_threshold, overstock_threshold=overstock_threshold if overstock_threshold is not None else get_settings().default_overstock_threshold, identification_status=IdentificationStatus.PENDING if pending else IdentificationStatus.CONFIRMED, metadata_source="MANUAL", manually_verified=not pending)
    db.add(product)
    db.flush()
    return scan(db, user, client_scan_id, barcode, "IN", device_id)


def reverse(db: Session, user: User, tx: InventoryTransaction) -> dict:
    if tx.operation_type == "REVERSAL" or db.scalar(select(InventoryTransaction).where(InventoryTransaction.related_transaction_id == tx.id)):
        raise BusinessError("ALREADY_REVERSED", "该流水已经撤销")
    product = db.get(Product, tx.product_id, with_for_update=True)
    delta = -tx.quantity_delta
    if product.quantity + delta < 0:
        raise BusinessError("REVERSAL_NEGATIVE_STOCK", "撤销会导致库存为负")
    before = product.quantity
    product.quantity += delta
    reversal = InventoryTransaction(client_scan_id=str(uuid4()), product_id=product.id, barcode_snapshot=product.barcode, game_name_snapshot=product.game_name, platform_snapshot=product.platform.value, operation_type="REVERSAL", quantity_delta=delta, quantity_before=before, quantity_after=product.quantity, related_transaction_id=tx.id, user_id=user.id, note=f"撤销流水 #{tx.id}")
    db.add(reversal)
    db.commit()
    return transaction_result(reversal)


def undo_last(db: Session, user: User) -> dict:
    """STAFF 只能撤销自己在配置窗口内的最后一笔业务流水。"""
    tx = db.scalar(
        select(InventoryTransaction)
        .where(
            InventoryTransaction.user_id == user.id,
            InventoryTransaction.operation_type.in_(["IN", "SALE_OUT"]),
        )
        .order_by(InventoryTransaction.created_at.desc())
    )
    if not tx:
        raise BusinessError("NOTHING_TO_UNDO", "没有可撤销流水")
    cutoff = utcnow() - timedelta(minutes=get_settings().undo_window_minutes)
    created_at = tx.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=cutoff.tzinfo)
    if created_at < cutoff:
        raise BusinessError("UNDO_WINDOW_EXPIRED", "该操作已超过允许撤销时间")
    return reverse(db, user, tx)
