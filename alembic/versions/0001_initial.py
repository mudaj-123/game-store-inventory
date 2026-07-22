"""创建首版库存业务表。"""

import sqlalchemy as sa

from alembic import op

revision = "0001"
down_revision = None

platform = sa.Enum("PS5", "PS4", "SWITCH", "SWITCH2", name="platform")
role = sa.Enum("ADMIN", "STAFF", name="role")
identification_status = sa.Enum(
    "CONFIRMED", "CATALOG_MATCHED", "PENDING", name="identificationstatus"
)


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(80), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", role, nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table(
        "catalog_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("barcode", sa.String(14), nullable=False),
        sa.Column("game_name", sa.String(255), nullable=False),
        sa.Column("normalized_name", sa.String(255), nullable=False),
        sa.Column("platform", platform, nullable=False),
        sa.Column("region", sa.String(20), nullable=False),
        sa.Column("edition", sa.String(100)),
        sa.Column("language", sa.String(100)),
        sa.Column("publisher", sa.String(150)),
        sa.Column("release_year", sa.Integer()),
        sa.Column("cover_filename", sa.String(255)),
        sa.Column("aliases", sa.Text()),
        sa.Column("source", sa.String(150)),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column("source_file", sa.String(500), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_catalog_entries_barcode", "catalog_entries", ["barcode"], unique=True)
    op.create_index("ix_catalog_entries_normalized_name", "catalog_entries", ["normalized_name"])

    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("barcode", sa.String(14), nullable=False),
        sa.Column("game_name", sa.String(255), nullable=False),
        sa.Column("normalized_name", sa.String(255), nullable=False),
        sa.Column("platform", platform, nullable=False),
        sa.Column("region", sa.String(20), nullable=False),
        sa.Column("edition", sa.String(100)),
        sa.Column("language", sa.String(100)),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("low_stock_threshold", sa.Integer(), nullable=False),
        sa.Column("overstock_threshold", sa.Integer()),
        sa.Column("cover_filename", sa.String(255)),
        sa.Column("identification_status", identification_status, nullable=False),
        sa.Column("metadata_source", sa.String(30), nullable=False),
        sa.Column("catalog_entry_id", sa.Integer(), sa.ForeignKey("catalog_entries.id")),
        sa.Column("manually_verified", sa.Boolean(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity >= 0", name="ck_products_quantity_nonnegative"),
    )
    op.create_index("ix_products_barcode", "products", ["barcode"], unique=True)
    op.create_index("ix_products_normalized_name", "products", ["normalized_name"])

    op.create_table(
        "inventory_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("client_scan_id", sa.String(36), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("barcode_snapshot", sa.String(14), nullable=False),
        sa.Column("game_name_snapshot", sa.String(255), nullable=False),
        sa.Column("platform_snapshot", sa.String(20), nullable=False),
        sa.Column("operation_type", sa.String(20), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("quantity_before", sa.Integer(), nullable=False),
        sa.Column("quantity_after", sa.Integer(), nullable=False),
        sa.Column("related_transaction_id", sa.Integer(), sa.ForeignKey("inventory_transactions.id")),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("device_id", sa.String(100)),
        sa.Column("note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("related_transaction_id"),
    )
    op.create_index(
        "ix_inventory_transactions_client_scan_id",
        "inventory_transactions",
        ["client_scan_id"],
        unique=True,
    )
    op.create_index("ix_inventory_transactions_product_id", "inventory_transactions", ["product_id"])
    op.create_index("ix_inventory_transactions_user_id", "inventory_transactions", ["user_id"])
    op.create_index("ix_inventory_transactions_created_at", "inventory_transactions", ["created_at"])

    op.create_table(
        "inventory_alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("alert_type", sa.String(30), nullable=False),
        sa.Column("transaction_id", sa.Integer(), sa.ForeignKey("inventory_transactions.id")),
        sa.Column("quantity_at_trigger", sa.Integer(), nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True)),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_inventory_alerts_product_id", "inventory_alerts", ["product_id"])

    op.create_table(
        "catalog_imports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("file_hash", sa.String(64), nullable=False),
        sa.Column("mode", sa.String(30), nullable=False),
        sa.Column("added", sa.Integer(), nullable=False),
        sa.Column("updated", sa.Integer(), nullable=False),
        sa.Column("skipped", sa.Integer(), nullable=False),
        sa.Column("conflicts", sa.Integer(), nullable=False),
        sa.Column("errors_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_catalog_imports_file_hash", "catalog_imports", ["file_hash"])


def downgrade():
    op.drop_table("catalog_imports")
    op.drop_table("inventory_alerts")
    op.drop_table("inventory_transactions")
    op.drop_table("products")
    op.drop_table("catalog_entries")
    op.drop_table("users")
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        identification_status.drop(bind, checkfirst=True)
        role.drop(bind, checkfirst=True)
        platform.drop(bind, checkfirst=True)
