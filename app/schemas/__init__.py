from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models import Platform


class LoginInput(BaseModel):
    username: str
    password: str


class ScanInput(BaseModel):
    client_scan_id: UUID
    barcode: str
    operation: Literal["IN", "OUT"]
    device_id: str | None = None


class ResolveUnknownInput(ScanInput):
    operation: Literal["IN"] = "IN"
    game_name: str | None = Field(None, max_length=255)
    platform: Platform | None = None
    region: str = "UNKNOWN"
    edition: str | None = None
    pending: bool = False
    low_stock_threshold: int | None = Field(None, ge=0)
    overstock_threshold: int | None = Field(None, ge=0)


class ProductUpdate(BaseModel):
    game_name: str | None = None
    platform: Platform | None = None
    region: str | None = None
    edition: str | None = None
    low_stock_threshold: int | None = Field(None, ge=0)
    overstock_threshold: int | None = Field(None, ge=0)
    active: bool | None = None
    model_config = ConfigDict(extra="forbid")


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    role: Literal["ADMIN", "STAFF"] = "STAFF"


class PushKeys(BaseModel):
    p256dh: str
    auth: str


class PushSubscriptionInput(BaseModel):
    endpoint: str
    keys: PushKeys
