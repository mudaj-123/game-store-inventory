import csv
import json
from datetime import datetime
from io import StringIO

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth import admin_user, authenticate, current_user, hash_password
from app.config import get_settings
from app.database import get_db
from app.models import (
    CatalogImport,
    InventoryAlert,
    InventoryTransaction,
    Product,
    PushSubscription,
    Role,
    User,
    utcnow,
)
from app.schemas import (
    LoginInput,
    ProductUpdate,
    PushSubscriptionInput,
    ResolveUnknownInput,
    ScanInput,
    UserCreate,
)
from app.services.catalog_service import HEADERS, import_catalog, normalize_name
from app.services.inventory_service import (
    BusinessError,
    create_unknown,
    reverse,
    scan,
)
from app.services.inventory_service import (
    undo_last as undo_last_transaction,
)

router = APIRouter(prefix="/api")


def handle_business(call):
    try:
        return call()
    except BusinessError as exc:
        raise HTTPException(409, detail={"code": exc.code, "message": exc.message}) from exc


@router.get("/settings/public")
def public_settings():
    settings = get_settings()
    return {
        "allow_offline_out": settings.allow_offline_out,
        "vapid_public_key": settings.vapid_public_key,
    }


@router.post("/auth/login")
def login(data: LoginInput, request: Request, db: Session = Depends(get_db)):
    user = authenticate(db, data.username, data.password)
    if not user:
        raise HTTPException(401, "用户名或密码错误")
    request.session.clear()
    request.session["user_id"] = user.id
    return {"id": user.id, "username": user.username, "role": user.role}


@router.post("/auth/logout", status_code=204)
def logout(request: Request):
    request.session.clear()


@router.get("/auth/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "username": user.username, "role": user.role}


@router.post("/scans")
def perform_scan(data: ScanInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return handle_business(lambda: scan(db, user, data.client_scan_id, data.barcode, data.operation, data.device_id))


@router.post("/scans/resolve-unknown")
def resolve_unknown(data: ResolveUnknownInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return handle_business(lambda: create_unknown(db, user, **data.model_dump()))


@router.post("/transactions/undo-last")
def undo_last(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return handle_business(lambda: undo_last_transaction(db, user))


@router.post("/transactions/{transaction_id}/reverse")
def reverse_transaction(transaction_id: int, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    tx = db.get(InventoryTransaction, transaction_id)
    if not tx:
        raise HTTPException(404, "流水不存在")
    return handle_business(lambda: reverse(db, user, tx))


@router.get("/transactions")
def transactions(page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100), user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(InventoryTransaction).order_by(InventoryTransaction.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    items = db.scalars(query).all()
    return {"items": [{"id": x.id, "barcode": x.barcode_snapshot, "game_name": x.game_name_snapshot, "operation": x.operation_type, "delta": x.quantity_delta, "quantity_after": x.quantity_after, "created_at": x.created_at} for x in items], "page": page}


@router.get("/products")
def products(q: str = "", sort: str = "updated_at", direction: str = "desc", page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100), user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Product).where(Product.active.is_(True))
    if q:
        term = f"%{q.strip()}%"
        query = query.where(or_(Product.game_name.ilike(term), Product.barcode.ilike(term)))
    columns = {"quantity": Product.quantity, "game_name": Product.game_name, "updated_at": Product.updated_at}
    column = columns.get(sort, Product.updated_at)
    query = query.order_by(column.asc() if direction == "asc" else column.desc())
    items = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [{"id": p.id, "barcode": p.barcode, "game_name": p.game_name, "platform": p.platform, "region": p.region, "edition": p.edition, "quantity": p.quantity, "status": "SOLD_OUT" if p.quantity == 0 else "LOW_STOCK" if p.quantity <= p.low_stock_threshold else "NORMAL"} for p in items], "page": page}


@router.patch("/products/{product_id}")
def update_product(product_id: int, data: ProductUpdate, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "商品不存在")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(product, key, value)
    if data.game_name:
        product.normalized_name = normalize_name(data.game_name)
    product.manually_verified = True
    db.commit()
    return {"id": product.id, "updated": True}


@router.get("/alerts")
def alerts(status: str = "OPEN", user: User = Depends(admin_user), db: Session = Depends(get_db)):
    items = db.scalars(select(InventoryAlert).where(InventoryAlert.status == status).order_by(InventoryAlert.created_at.desc())).all()
    return {"items": [{"id": x.id, "type": x.alert_type, "message": x.message, "status": x.status, "created_at": x.created_at} for x in items]}


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge(alert_id: int, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    alert = db.get(InventoryAlert, alert_id)
    if not alert:
        raise HTTPException(404, "预警不存在")
    alert.status, alert.acknowledged_at = "ACKNOWLEDGED", utcnow()
    db.commit()
    return {"success": True}


@router.get("/reports/stock-health")
def stock_health(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    return {"total_products": db.scalar(select(func.count(Product.id))) or 0, "total_units": db.scalar(select(func.sum(Product.quantity))) or 0, "sold_out": db.scalar(select(func.count(Product.id)).where(Product.quantity == 0)) or 0, "pending": db.scalar(select(func.count(Product.id)).where(Product.identification_status == "PENDING")) or 0}


@router.get("/reports/sales")
def sales(start: datetime | None = None, end: datetime | None = None, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    query = select(func.coalesce(func.sum(-InventoryTransaction.quantity_delta), 0)).where(InventoryTransaction.operation_type == "SALE_OUT")
    if start:
        query = query.where(InventoryTransaction.created_at >= start)
    if end:
        query = query.where(InventoryTransaction.created_at < end)
    return {"total_out": db.scalar(query)}


@router.post("/admin/catalog/import")
def catalog_import(mode: str = "ADD_ONLY", user: User = Depends(admin_user), db: Session = Depends(get_db)):
    if mode not in {"ADD_ONLY", "UPDATE_UNVERIFIED", "FORCE"}:
        raise HTTPException(422, "无效导入模式")
    path = get_settings().local_catalog_path
    if not path.exists():
        raise HTTPException(404, "本地映射文件不存在")
    return import_catalog(db, path, mode)


@router.get("/admin/catalog/import-status")
def catalog_import_status(
    user: User = Depends(admin_user), db: Session = Depends(get_db)
):
    item = db.scalar(select(CatalogImport).order_by(CatalogImport.created_at.desc()))
    if not item:
        return {"last_import": None}
    return {
        "last_import": {
            "id": item.id,
            "mode": item.mode,
            "file_hash": item.file_hash,
            "added": item.added,
            "updated": item.updated,
            "skipped": item.skipped,
            "conflicts": item.conflicts,
            "errors": json.loads(item.errors_json),
            "created_at": item.created_at,
        }
    }


@router.get("/admin/catalog/conflicts")
def catalog_conflicts(
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    user: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    imports = db.scalars(
        select(CatalogImport)
        .where(CatalogImport.conflicts > 0)
        .order_by(CatalogImport.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [
            {
                "import_id": item.id,
                "created_at": item.created_at,
                "conflicts": item.conflicts,
                "errors": [
                    error
                    for error in json.loads(item.errors_json)
                    if "重复" in error.get("error", "")
                ],
            }
            for item in imports
        ],
        "page": page,
    }


@router.get("/admin/users")
def list_users(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    return {
        "items": [
            {"id": item.id, "username": item.username, "role": item.role, "active": item.active}
            for item in db.scalars(select(User).order_by(User.username))
        ]
    }


@router.post("/admin/users", status_code=201)
def create_user(
    data: UserCreate,
    user: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    if db.scalar(select(User).where(User.username == data.username)):
        raise HTTPException(409, "用户名已经存在")
    created = User(
        username=data.username,
        password_hash=hash_password(data.password),
        role=Role(data.role),
    )
    db.add(created)
    db.commit()
    return {"id": created.id, "username": created.username, "role": created.role}


@router.patch("/admin/users/{user_id}")
def set_user_active(
    user_id: int,
    active: bool,
    user: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "账号不存在")
    if target.id == user.id and not active:
        raise HTTPException(409, "不能停用当前登录账号")
    target.active = active
    db.commit()
    return {"success": True}


@router.post("/push/subscribe", status_code=201)
def subscribe_push(
    data: PushSubscriptionInput,
    user: User = Depends(admin_user),
    db: Session = Depends(get_db),
):
    subscription = db.scalar(
        select(PushSubscription).where(PushSubscription.endpoint == data.endpoint)
    )
    if subscription is None:
        subscription = PushSubscription(
            user_id=user.id,
            endpoint=data.endpoint,
            p256dh=data.keys.p256dh,
            auth=data.keys.auth,
        )
        db.add(subscription)
    else:
        subscription.user_id = user.id
        subscription.p256dh = data.keys.p256dh
        subscription.auth = data.keys.auth
    db.commit()
    return {"success": True}


@router.delete("/push/subscribe", status_code=204)
def unsubscribe_push(
    endpoint: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    subscription = db.scalar(
        select(PushSubscription).where(
            PushSubscription.endpoint == endpoint,
            PushSubscription.user_id == user.id,
        )
    )
    if subscription:
        db.delete(subscription)
        db.commit()


@router.get("/admin/catalog/export-manual-additions")
def export_manual(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=HEADERS)
    writer.writeheader()
    for p in db.scalars(select(Product).where(Product.metadata_source == "MANUAL")):
        writer.writerow({"barcode": p.barcode, "game_name": p.game_name, "platform": p.platform.value, "region": p.region, "edition": p.edition or "", "language": p.language or "", "publisher": "", "release_year": "", "cover_filename": p.cover_filename or "", "aliases": "", "source": "manual", "verified": str(p.manually_verified).lower(), "notes": ""})
    return StreamingResponse(iter([output.getvalue().encode("utf-8-sig")]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=manual_catalog_additions.csv"})
