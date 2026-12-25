# 公网部署指南（Docker / 云服务器）

项目已经内置「单端口」部署能力：FastAPI 同时提供 API 和构建好的前端（`frontend/dist`），
所以公网只需要跑一个容器 / 一个进程，不需要 Nginx 反向代理或单独的静态站点。

## 方式一：Docker（推荐，任何有 Docker 的服务器 / 平台）

```bash
# 在项目根目录执行
docker build -t football-coach-agent .
docker run -d --name football-coach-agent -p 80:8000 --restart unless-stopped football-coach-agent
```

打开 `http://<服务器公网IP>/` 即可。容器内服务监听 `0.0.0.0:8000`，映射到宿主机 80 端口。

- 如果服务器是阿里云 / 腾讯云 / AWS 等，需要在控制台「安全组」放行对应端口（80 / 443）。
- 想挂 HTTPS：在前面加一层 Caddy 或 Nginx 反代到 `127.0.0.1:8000`，或用平台自带的域名与证书。

## 方式二：直接运行（有 Python 3.12+ 的服务器）

```bash
cd football-coach-agent
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cd backend
../.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

建议用 systemd 或 supervisor 托管进程，并让它在开机时自动启动。

## 方式三：PaaS 平台

- **Render / Railway / Fly.io**：连接代码仓库，或直接上传项目；构建命令用 Dockerfile 即可。
- **Hugging Face Spaces（Docker）**：新建 Space 选 Docker SDK，把项目文件推上去，端口设 8000。
- **Zeabur / Sealos / 阿里云函数计算**：同样按 Docker 方式部署，端口 8000。

> 这些平台大多需要你自己的账号登录，我这边无法代你注册或登录；把项目推到仓库后按平台引导操作即可。

## 环境变量

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `PORT` | `8000` | 监听端口（Dockerfile 与启动命令都用 8000） |
| `HOST` | `0.0.0.0` | 监听地址 |

## 注意事项

- 数据是截至 2026-12-21 的公开快照（英超 2026/27 赛季第 16 轮），不是实时流。
- `outputs/` 里生成的战术手册 PDF 会保存在容器内；容器重建后丢失，需要持久化可挂载卷。
- 偏好设置（`/api/prefs`）存在进程内存里，多实例 / 重启后会重置，单实例部署无影响。
- 当前 CORS 为 `*`、无鉴权，属于公开演示定位；如需限制访问，请在 `backend/app/main.py` 里加鉴权或限制来源。
