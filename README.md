# game-store-inventory

## 企业网络中的 Python 依赖

在企业网络中安装或锁定 Python 依赖前，请向企业网络或制品库管理员索取受支持的 **PyPI-compatible HTTPS simple index** 地址、认证方式和企业根 CA。内部镜像必须同时代理包元数据以及 wheel/sdist 文件，不能只代理 `pypi.org/simple` 页面。

### 配置内部索引

优先由 CI/CD 平台或运行环境注入 `UV_DEFAULT_INDEX`。用户名、密码、访问令牌和包含这些信息的索引 URL 不得写入仓库、镜像、构建日志或示例配置；本仓库不保存索引地址或认证信息。

如果团队必须使用仓库级配置，请先由管理员确认当前 uv 版本支持的配置格式，再在项目根目录的 `pyproject.toml` 中声明索引。提交前必须检查 URL 已脱敏且不包含凭据。认证信息仍应由 CI/CD 的秘密管理功能或运行环境提供。

### 安装企业根 CA

不要通过禁用 TLS 验证来绕过证书错误。应将管理员提供的企业根 CA 安装到操作系统或容器的可信证书存储：

- Debian/Ubuntu 或基于它们的容器：将 CA 文件复制到 `/usr/local/share/ca-certificates/`，然后运行 `update-ca-certificates`。
- RHEL/Fedora/CentOS：将 CA 文件复制到 `/etc/pki/ca-trust/source/anchors/`，然后运行 `update-ca-trust`。
- Windows：使用“管理计算机证书”将 CA 导入“受信任的根证书颁发机构”，或按企业设备管理策略部署。
- macOS：使用“钥匙串访问”将 CA 导入“系统”钥匙串并设为受信任，或按企业设备管理策略部署。

容器需要在构建阶段安装 CA，并在安装后更新容器自身的可信证书存储；仅在宿主机安装通常不会自动使容器信任该 CA。不要使用 `--insecure`、关闭证书校验或类似参数。

### 验证

确认运行环境已安全配置 `UV_DEFAULT_INDEX` 和所需认证，且以下输出不会泄露秘密后，按顺序执行：

```bash
uv pip install --dry-run itsdangerous==2.2.0
uv lock --python 3.12
uv sync --python 3.12 --extra dev
```

如果 dry-run 能读取元数据、而 lock 或 sync 下载 wheel/sdist 时失败，请让制品库管理员检查文件下载端点、上游代理范围和访问权限。不要改用明文 HTTP 或禁用 TLS 验证。
