# 实体游戏库存管理系统

面向手机浏览器和 HID 键盘模式扫码枪的 FastAPI 库存系统。核心识别使用服务器本地 CSV 目录，
不依赖第三方条码服务；库存流水通过 UUID 幂等键、数据库事务和条件更新避免重复扣减或负库存。

## 目录

- `app/models`：数据库模型；`app/services`：目录和库存业务；`app/api`：HTTP API。
- `app/static`：无需构建工具的手机端页面及 PWA。
- `alembic`：数据库迁移；`tests`：pytest 测试；`data/catalog`：本地映射表和封面。
- `scripts`：运维脚本；`.vscode`：直接调试配置。

## SQLite 快速启动（Windows、macOS、Linux）

需要 Python 3.12。在 VS Code 终端执行：

```bash
uv venv --python 3.12
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
uv sync --python 3.12 --extra dev
cp .env.example .env
alembic upgrade head
inventory create-admin admin
uvicorn app.main:app --reload
```

访问 `http://127.0.0.1:8000`。VS Code 也可选择“FastAPI: 开发服务器”启动调试。

## 映射目录

编辑 `data/catalog/barcode_catalog.csv`，确保条码列为文本，然后运行：

```bash
inventory import-catalog --mode ADD_ONLY
```

管理员也可调用后台导入接口。支持 `ADD_ONLY`、`UPDATE_UNVERIFIED`、`FORCE` 三种模式。
人工创建的映射可从 `/api/admin/catalog/export-manual-additions` 导出。

## Docker Compose + PostgreSQL

生产前设置强随机 `SECRET_KEY` 和 `POSTGRES_PASSWORD`；PostgreSQL 驱动已经包含在项目依赖中：

```bash
docker compose up --build -d
docker compose exec app inventory create-admin admin
```

将域名经 Caddy、Nginx 等反向代理到 8000 端口并配置 HTTPS，同时设置
`SESSION_HTTPS_ONLY=true`。手机用 HTTPS 地址登录后可“添加到主屏幕”。扫码枪应切换到 Bluetooth
HID Keyboard 或 USB-C OTG 键盘模式，并把扫描后缀配置为 Enter（Tab 也受支持）。

断网时出库会被明确禁止；入库会保留原始 `client_scan_id` 到浏览器 IndexedDB，恢复网络后按顺序
提交，页面只显示“待同步”而不会假装服务器已经确认。配置 VAPID 密钥后，管理员设备可通过推送订阅
接口接收售罄和低库存通知；通知或 webhook 故障不会回滚已经提交的库存事务。

## 账号、目录和 API

首个管理员使用 `inventory create-admin` 创建，之后可通过 `/api/admin/users` 管理 STAFF 和 ADMIN
账号。管理 API 还提供目录重新导入、最近导入状态、冲突报告、人工映射导出、预警确认及库存健康
报表。交互式 API 文档位于 `/docs`。

## 备份与导出

```bash
inventory export-stock --output data/exports/inventory.csv
sh scripts/backup.sh
```

SQLite 可直接恢复备份数据库文件；PostgreSQL SQL 备份使用 `psql "$DATABASE_URL" < backup.sql`。
密钥、数据库和导出文件均不应提交到 Git。

## 测试

完整的代理恢复、Python 3.12、SQLite/PostgreSQL、应用启动、CI 和移动端截图流程见
[`docs/ENVIRONMENT_AND_VERIFICATION.md`](docs/ENVIRONMENT_AND_VERIFICATION.md)。

```bash
uv run pytest -ra
uv run ruff check .
```

SQLite 测试用于快速验证。正式并发验收应对 PostgreSQL 测试库同时提交两个出库请求，确认最后一件
商品只允许一个请求成功。
