# uv 环境与依赖来源核对

## 已确认的目标检出环境

2026-07-22 在目标工作目录执行：

```console
$ git rev-parse --show-toplevel
/workspace/game-store-inventory
$ git branch --show-current
work
$ git rev-parse HEAD
d285494f14daa7292e9abfefe020e63a4c8b8f7d
$ pwd
/workspace/game-store-inventory
```

这里记录的是本仓库中可验证的环境。先前日志的原始环境没有随任务提供，
因此不能声称它与上述检出相同；应在原环境运行
`scripts/capture_uv_diagnostics.sh` 后再比较四项身份信息。

## Python 和依赖类别

`.python-version` 和 `project.requires-python` 均限制到 Python 3.12。
`pyproject.toml` 使用标准的 `[project.optional-dependencies]` 定义 `dev`
**extra**，同步命令是：

```bash
uv sync --extra dev
```

本项目没有使用 `[dependency-groups]`。不要使用 `uv sync --group dev`，
也不要把未来新增的 dependency group 写成 extra。

## 锁文件与 itsdangerous

本检出最初不存在 `pyproject.toml` 或锁文件。添加项目声明后，代理拒绝了
PyPI CONNECT，请求未能生成 `uv.lock`；离线解析又缺少 `aiosqlite` 缓存。
为了避免伪造锁文件，本次没有提交 `uv.lock`。恢复索引访问后执行：

```bash
uv lock
uv tree --frozen --invert-package itsdangerous
```

只有 inverse tree 或 `uv.lock` 中的依赖边能够说明哪个直接依赖引入
`itsdangerous`。当前失败只说明解析器尝试下载该包，不能证明应将它直接加入
项目依赖，所以 `pyproject.toml` 没有据此添加它。

## 复现材料

脱敏后的实际失败、工具版本、Python 版本、索引主机名及代理 HTTP 状态见
`docs/uv-failure.log`。再次采集时运行：

```bash
scripts/capture_uv_diagnostics.sh
```

脚本只记录索引和代理主机名，不记录 URL 用户名、密码或 token。
