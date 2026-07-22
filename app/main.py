from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.api import router
from app.config import get_settings
from app.database import SessionLocal
from app.services.catalog_service import import_catalog


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.app_env == "production" and settings.secret_key in {
        "development-only-change-me",
        "please-change-this-in-production",
        "change-this-secret",
    }:
        raise RuntimeError("生产环境必须配置强随机 SECRET_KEY")
    if settings.auto_import_local_catalog and settings.local_catalog_path.exists():
        with SessionLocal() as db:
            import_catalog(db, settings.local_catalog_path, settings.catalog_import_mode)
    yield


settings = get_settings()
app = FastAPI(title="实体游戏库存管理系统", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, https_only=settings.session_https_only, same_site="lax")
app.include_router(router)
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.middleware("http")
async def same_origin_protection(request: Request, call_next):
    """Cookie 认证的写操作检查 Origin，阻止基础跨站请求伪造。"""
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "跨站请求已拒绝"}, status_code=403)
    return await call_next(request)


@app.get("/", include_in_schema=False)
def index():
    return FileResponse("app/static/index.html")


@app.get("/health")
def health():
    return {"status": "ok"}
