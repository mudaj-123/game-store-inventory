# game-store-inventory

实体游戏库存管理系统（开发中）。

## Python 开发环境

项目固定使用 Python 3.12，开发依赖定义为 `dev` extra：

```bash
uv python install 3.12
uv sync --extra dev
```

`dev` 不是 dependency group，因此不要使用 `uv sync --group dev`。
环境来源、锁文件状态、依赖来源核对方法和脱敏失败记录见
[`docs/uv-reproducibility.md`](docs/uv-reproducibility.md)。
