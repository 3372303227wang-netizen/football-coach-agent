# 足球教练智能助教 Agent（英超版）· 分享包说明

这个压缩包是「足球教练智能助教 Agent（英超版）」的可运行版本，解压即可用，无需联网下载数据。

## 解压后启动

**Windows**：双击 `start.bat`。**macOS / Linux**：终端运行 `./start.sh`。

首次启动会自动创建 Python 虚拟环境并安装 `requirements.txt` 中的依赖（需要本机有 Python 3.12+ 和网络，仅首次）。启动后打开 <http://127.0.0.1:8000>。

> 不想装 Python 也可以：后端 API 与模型需要 Python 运行，无法纯静态打开；如果对方只是看效果，可以发 `docs/screenshots/` 里的六张截图或 `outputs/` 里的示例 PDF。

## 包内内容

- `backend/` FastAPI 服务与模型调用
- `frontend/` 已构建好的前端（`dist/`），无需再 `npm install`
- `data/` 英超数据（processed CSV + raw 原始数据）
- `models/` 训练好的模型
- `docs/screenshots/` 各页面截图（含手机版）
- `outputs/` 示例战术手册 PDF
- `scripts/` 数据下载/构建/训练与冒烟测试脚本
- `README.md`、`requirements.txt`、`DEPLOY.md`、`Dockerfile`、`docker-compose.yml`

## 部署到公网

包内自带 `Dockerfile` 与 `docker-compose.yml`，单端口部署（FastAPI 同时托管 API 和前端）：

```bash
docker build -t football-coach-agent .
docker run -d --name football-coach-agent -p 80:8000 --restart unless-stopped football-coach-agent
```

完整说明见 `DEPLOY.md`。

## 说明

- 数据截至 2026-12-21（英超 2026/27 赛季第 16 轮），为公开数据快照。
- 后端默认监听 `0.0.0.0:8000`，如需局域网内其他人访问，对方用 `http://<本机IP>:8000`。
- 模型与模拟结果仅作决策参考。
