# 环境恢复、测试与移动端验收

本文档用于处理“依赖无法安装 → pytest 无法运行 → 应用与截图无法验收”这一整条阻塞链。没有真实
命令输出时，不得把检查记录为通过。

## 1. Python 和包索引

项目统一使用 Python 3.12。推荐使用组织允许访问的 PyPI 镜像；镜像凭据只能放在环境变量或 CI
Secret 中，不能写入仓库。

```bash
export UV_DEFAULT_INDEX=https://python-mirror.example/simple  # 按实际镜像修改
uv pip install --dry-run itsdangerous==2.2.0
uv python install 3.12
rm -rf .venv
uv venv --python 3.12
uv sync --python 3.12 --extra dev
uv run python --version
```

若必须使用企业代理，应由管理员允许 `pypi.org` 和 `files.pythonhosted.org` 的 HTTPS CONNECT，并
安装企业 CA。不要删除 `itsdangerous`、关闭 TLS 校验或使用 `--trusted-host` 掩盖代理问题。

首次在网络正常的环境中执行 `uv lock --python 3.12` 并提交 `uv.lock`；此后使用：

```bash
uv sync --frozen --python 3.12 --extra dev
```

## 2. SQLite 快速检查

测试数据库创建在系统临时目录，不会污染仓库。执行顺序如下：

```bash
uv run ruff check .
uv run python -m compileall -q app tests alembic
node --check app/static/app.js
node --check app/static/service-worker.js
uv run pytest -ra -m "not postgres and not e2e"
```

测试套件会在空 SQLite 数据库执行 `alembic upgrade head`，并检查业务表、库存非负约束及扫码幂等
唯一索引。应用测试之外，不应把 `Base.metadata.create_all()` 当作迁移替代品。

## 3. PostgreSQL 迁移和并发验证

SQLite 不模拟 PostgreSQL 行锁。使用专用测试库，严禁连接正式数据库：

```bash
export TEST_POSTGRES_URL='postgresql+psycopg://inventory_test:password@host:5432/inventory_test'
uv run pytest -ra -m postgres
```

也可以运行：

```bash
export POSTGRES_PASSWORD='随机测试密码'
export SECRET_KEY='随机测试密钥'
docker compose up --build -d
docker compose ps
docker compose logs --no-color app
docker compose exec app alembic current
```

正式验收需要两个独立连接同时出库最后一件商品：只能一个成功，另一个必须返回库存不足，最终库存
为零且只有一笔成功销售流水。

## 4. 本地启动

```bash
cp .env.example .env
uv run alembic upgrade head
uv run inventory create-admin admin
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

另开终端验证：

```bash
curl --fail --show-error http://127.0.0.1:8000/health
curl --fail --show-error http://127.0.0.1:8000/
```

健康检查必须返回 `{"status":"ok"}`。生产环境必须提供强随机 `SECRET_KEY`，通过 HTTPS 反向代理
访问，并设置 `SESSION_HTTPS_ONLY=true`。

## 5. Playwright 移动端验收

```bash
uv sync --extra dev --extra e2e
uv run playwright install chromium
export E2E_BASE_URL=http://127.0.0.1:8000
uv run pytest -ra -m e2e
```

测试使用 320×800 和 390×844 viewport，截图写入 `test-results/`。截图必须来自真实运行的应用，不能
直接渲染静态 HTML 冒充验收。CI 会上传该目录作为 artifact。

人工验收还应覆盖 Enter/Tab 结束符、切回前台恢复焦点、相同条码连续扫描、未知商品补录、离线入库
待同步、恢复网络后只同步一次，以及离线出库拒绝。

## 6. CI

`.github/workflows/ci.yml` 包含：

1. Python 3.12 + SQLite 静态检查和测试；
2. PostgreSQL 16 迁移测试；
3. Chromium 移动端启动、截图和 artifact。

内部镜像地址和凭据通过 CI Secret 注入。生成锁文件后，应把 CI 中的 `uv sync` 改为
`uv sync --frozen`。

## 7. 结果记录

| 检查项 | 命令 | 结果 | 环境/日期 |
|---|---|---|---|
| Python 版本 | `uv run python --version` | 待执行 | |
| 依赖同步 | `uv sync --extra dev` | 待执行 | |
| Ruff | `uv run ruff check .` | 待执行 | |
| SQLite 测试 | `uv run pytest -m "not postgres and not e2e"` | 待执行 | |
| PostgreSQL | `uv run pytest -m postgres` | 待执行 | |
| 健康检查 | `curl .../health` | 待执行 | |
| 移动端 E2E | `uv run pytest -m e2e` | 待执行 | |

