import argparse
import csv
import getpass
from pathlib import Path

from sqlalchemy import select

from app.auth import hash_password
from app.config import get_settings
from app.database import SessionLocal
from app.models import Product, Role, User
from app.services.catalog_service import import_catalog


def main() -> None:
    parser = argparse.ArgumentParser(description="库存系统管理命令")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin")
    admin.add_argument("username")
    admin.add_argument("--password")
    catalog = sub.add_parser("import-catalog")
    catalog.add_argument("--path", type=Path, default=get_settings().local_catalog_path)
    catalog.add_argument("--mode", choices=["ADD_ONLY", "UPDATE_UNVERIFIED", "FORCE"], default="ADD_ONLY")
    export = sub.add_parser("export-stock")
    export.add_argument("--output", type=Path, default=Path("data/exports/inventory.csv"))
    args = parser.parse_args()
    with SessionLocal() as db:
        if args.command == "create-admin":
            if db.scalar(select(User).where(User.username == args.username)):
                parser.error("用户名已存在")
            password = args.password or getpass.getpass("管理员密码：")
            if len(password) < 8:
                parser.error("密码至少需要 8 个字符")
            db.add(User(username=args.username, password_hash=hash_password(password), role=Role.ADMIN))
            db.commit()
            print("管理员创建成功")
        elif args.command == "import-catalog":
            print(import_catalog(db, args.path, args.mode))
        else:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["barcode", "game_name", "platform", "region", "edition", "quantity"])
                for p in db.scalars(select(Product).order_by(Product.game_name)):
                    writer.writerow([p.barcode, p.game_name, p.platform.value, p.region, p.edition or "", p.quantity])
            print(args.output)


if __name__ == "__main__":
    main()

