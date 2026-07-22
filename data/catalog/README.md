# 本地条码映射表

`barcode_catalog.csv` 使用 UTF-8（也兼容 BOM），条码列必须设置为文本以保留前导零。必填列为
`barcode`、`game_name`、`platform`；其余列含义见项目根目录的 `PROJECT_SPEC.md`。

示例记录均为明显的假数据，不代表真实商品。请直接替换或扩充文件，然后执行：

```bash
inventory import-catalog --mode ADD_ONLY
```

平台最终会标准化为 `PS5`、`PS4`、`SWITCH`、`SWITCH2`。多个别名用 `|` 分隔，封面只填写
文件名并把图片放入 `covers/`。不要在多人扫码时直接修改 CSV；导入后以数据库为准。

