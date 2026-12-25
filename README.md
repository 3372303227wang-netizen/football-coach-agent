# 足球教练智能助教 Agent（英超版）

> 面向英超教练组的数据分析 + 决策辅助系统：从赛季总览、对手情报、引援筛选，到首发排阵、赛前模拟、临场 MCTS 推演，最后输出可下载的战术手册 PDF。

## 功能总览

| 模块 | 页面 | 能做什么 |
| --- | --- | --- |
| 总览 Dashboard | `/` 总览 | 赛季战绩、积分榜、近期 xG 走势、近 5 场热力图、潜力新星、下一轮全部赛程预测 |
| 对手分析 Scouting | 对手分析 | 选择任意英超球队：近 5 场战绩、xG 对比、风格雷达 vs 联赛均值、10 项攻防指标、弱点识别与针对性战术建议 |
| 引援辅助 Recruitment | 引援辅助 | 按位置缺口诊断阵容需求，按位置/预算/年龄/战术风格筛选，给出最佳适配候选、能力雷达、候选排行与球员档案（历史积分、近 5 场明细） |
| 排兵布阵 Lineup | 排兵布阵 | 6 种阵型（4-3-3 等）自动选人，球场可拖拽交换位置或点击选人，实时计算七维阵容评分、位置合规度与伤病/停赛提示 |
| 比赛模拟 Simulation | 比赛模拟 | 蒙特卡洛 10,000 次赛前模拟（1X2、比分网格、大小球、双方进球、期望积分），Elo/近况实力对比，XGBoost 结果模型交叉验证；MCTS 临场战术推演（分钟 + 比分差 → 推荐调整与各动作期望积分） |
| 战术手册 Reports | 战术手册 | 一键生成 PDF：对手画像、推荐首发、比赛预测、关键球员与临场建议；历史手册可回看/下载 |

左侧可切换「我的球队」（默认 Arsenal）与「战术风格」（传控 / 防守反击 / 高位逼抢 / 均衡），会作用于引援、排阵与报告。

## 快速开始

环境要求：Python 3.12+、Node.js 18+（仅重新构建前端时需要）。

```powershell
cd football-coach-agent

# 1) 后端依赖（建议使用虚拟环境）
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2) 前端构建（已内置 dist，可直接跳过）
cd frontend
npm install
npm run build
cd ..

# 3) 启动（同时托管 API 与前端页面）
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 <http://127.0.0.1:8000> 即可使用；接口文档在 <http://127.0.0.1:8000/docs>。

> 也可以直接双击项目根目录的 `start.bat`（Windows）或运行 `./start.sh`（macOS/Linux），首次会自动创建虚拟环境并安装依赖。

> 若只改前端，重新 `npm run build` 后刷新页面即可；若改后端，重启 uvicorn。

## 目录结构

```
football-coach-agent/
├─ backend/app/
│  ├─ main.py              FastAPI 路由（20+ 个 REST 接口）+ 静态前端托管
│  ├─ data_store.py        数据加载、缓存、球队/赛程工具函数
│  ├─ report.py            ReportLab 生成战术手册 PDF
│  └─ services/
│     ├─ features.py       位置映射、特征工程
│     ├─ rating.py         Elo、滚动近况、比赛特征
│     ├─ players.py        球员画像、雷达、适配度、性价比、引援候选
│     ├─ potential.py      潜力模型推理与评分
│     ├─ lineup.py         阵型定义、自动选人、阵容评分、替补
│     ├─ opponent.py       对手分析、风格雷达、弱点识别、战术建议
│     └─ simulation.py     泊松期望进球、蒙特卡洛、XGBoost 交叉验证、MCTS
├─ frontend/               React 18 + Vite，自绘 SVG 图表（无第三方图表库）
│  └─ src/pages/           Dashboard / Scout / Recruit / Lineup / Simulation / Reports
├─ data/
│  ├─ raw/                 Football-Data 历史赛季 CSV、FPL bootstrap/fixtures、球员历史 JSON
│  └─ processed/           matches.csv / players.csv / player_history.csv / player_seasons.csv / teams.csv / team_style.csv
├─ models/                 训练好的模型与元数据（泊松、XGBoost 赛果/潜力）
├─ scripts/                download_data.py / build_data.py / train_models.py
├─ outputs/                生成的战术手册 PDF
└─ requirements.txt
```

## 数据说明

- **联赛**：英格兰足球超级联赛（Premier League）。
- **比赛数据**：Football-Data.co.uk 六个赛季的 E0 CSV（2021/22–2026/27），含比分、半场、射门、射正、角球、犯规、红黄牌、xG 与各家赔率；处理后得到 2,060 场、2026/27 赛季已赛 16 轮共 160 场。
- **球员数据**：FPL（Fantasy Premier League）bootstrap 与球员历史，当前 686 名球员，含身价、积分、进球、助攻、xG/xA、出场时间、伤停状态等。
- **赛程**：FPL fixtures 全量 380 场，其中 220 场未赛（含第 17 轮起），用于「下一轮赛程预测」。
- **当前数据截止**：2026-12-21（2026/27 赛季第 16 轮）。
- **自动更新**：`.github/workflows/update-data.yml` 每周二 12:00（北京时间，UTC 04:00）自动重新下载数据、重建特征、重训模型、导出 `data.json`、构建静态站并部署到 GitHub Pages，同时把刷新后的数据提交回仓库；也可以在 Actions 页面手动点 **Run workflow** 触发。

## 模型与方法

1. **期望进球（泊松回归）**：基于 Elo、近况（近 5 场积分/进失球/xG）、主客场等特征预测主客队 xG，再用独立泊松 + Dixon-Coles 低比分修正做 10,000 次蒙特卡洛，得到 1X2、正确比分、大小球、双方进球与期望积分。
2. **赛果交叉验证**：XGBoost 多分类模型给出 1X2 概率，与泊松模拟并列展示。
3. **潜力预测**：XGBoost 回归模型输出 0–100 潜力分，结合球员雷达六维（进攻威胁、终结效率、组织创造、防守贡献、出勤稳定、成长潜力）用于引援和排阵。
4. **阵容评分**：七维（进攻、终结、防守、组织、出勤、潜力、风格契合）加权，校验阵型位置合规（11/11）并给出教练提示（伤病/停赛/位置错配）。
5. **临场 MCTS**：状态为（分钟、比分差、剩余 xG 压力），动作包括加快节奏、换上防守球员、高位逼抢、保持阵型、全线压上、低位防守；用真实 xG 作为先验，输出每个动作的期望积分与访问次数。
6. **战术手册 PDF**：汇总对手画像/弱点、推荐首发与阵型评分、赛前预测、关键球员与临场建议。

## 主要 API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/meta` | 球队列表、阵型、风格、数据截止信息 |
| GET | `/api/dashboard?team=Arsenal` | 赛季总览数据 |
| GET | `/api/scout/{team}` | 对手分析 |
| GET | `/api/players/{id}` | 球员档案 |
| GET | `/api/recruit?team=&position=&budget=&max_age=&style=` | 引援候选与阵容需求 |
| POST | `/api/lineup/auto` | 自动生成首发与评分 |
| POST | `/api/lineup/evaluate` | 评估自定义首发 |
| POST | `/api/simulate` | 赛前蒙特卡洛模拟 |
| POST | `/api/tactical` | MCTS 临场战术推演 |
| GET | `/api/fixtures/predictions` | 下一轮全部比赛预测 |
| POST | `/api/report` | 生成战术手册 PDF |
| GET | `/api/reports`、`/api/report/{name}` | 历史手册列表与下载 |

请求/响应字段可在 `/docs` 查看完整 schema。

## 验证

- 接口冒烟：`powershell -ExecutionPolicy Bypass -File scripts/smoke.ps1`（需先启动后端），覆盖全部 17 个接口与前端首页。
- 页面截图：`docs/screenshots/` 下有六个页面的实机截图（总览、对手分析、引援辅助、排兵布阵、比赛模拟、战术手册），由 `.e2e/shot.js`（playwright-core）自动生成。
- 示例战术手册：`outputs/` 下保留了一份 `Arsenal vs Man City` 的 PDF 报告。

## 公网部署

项目是单端口应用（FastAPI 同时托管 API 与 `frontend/dist`），公网部署只需要一个进程 / 容器：

```bash
docker build -t football-coach-agent .
docker run -d --name football-coach-agent -p 80:8000 --restart unless-stopped football-coach-agent
```

打开 `http://<服务器公网IP>/`。也可以 `docker compose up -d --build`。完整说明（云服务器、PaaS、环境变量、注意事项）见 [DEPLOY.md](DEPLOY.md)。

## GitHub Pages 纯静态部署（无需服务器）

GitHub Pages 只能托管静态文件，因此项目提供了**纯前端版本**：所有计算（对手分析、引援适配、阵容评分、泊松/Dixon-Coles 蒙特卡洛模拟、MCTS 临场推演、战术手册生成）都在浏览器内由 `frontend/src/engine/index.js` 完成，数据来自预导出的 `docs/static_site/data.json`（约 1.7 MB）。

### 构建

```bash
# 1) 如需刷新数据（可选，需要 Python 环境与已训练模型）
python scripts/export_static.py
cp docs/static_site/data.json frontend/public/data.json

# 2) 构建纯静态站点，输出到 docs/static_site/
cd frontend
npm install
npm run build -- --mode static
```

构建产物：`docs/static_site/index.html`、`assets/`、`data.json`。

### 发布到 GitHub Pages（任选其一）

**方式 A：从分支目录发布（最简单）**

1. 把整个项目推到 GitHub 仓库（`docs/static_site/` 一起提交）。
2. 仓库 **Settings → Pages → Build and deployment → Source** 选 **Deploy from a branch**，分支选 `main`，目录选 `/docs`（注意：站点入口是 `/docs/static_site/`，若 Pages 只支持 `/docs` 根目录，可把 `vite.config.js` 里 `outDir` 改为 `../docs`，或使用方式 B 的 Actions 直接发布 `docs/static_site` 目录）。
3. 访问 `https://<用户名>.github.io/<仓库名>/static_site/`。

**方式 B：GitHub Actions（推荐，入口为仓库根路径）**

在 `.github/workflows/pages.yml` 中添加：

```yaml
name: Deploy static site to Pages
on:
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
  pages: write
  id-token: write
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: 20 }
      - run: cd frontend && npm ci && npm run build -- --mode static
      - uses: actions/upload-pages-artifact@v3
        with: { path: docs/static_site }
  deploy:
    needs: build
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - id: deployment
        uses: actions/deploy-pages@v4
```

然后在 **Settings → Pages → Source** 选 **GitHub Actions**，推送后访问 `https://<用户名>.github.io/<仓库名>/`。

### 本地预览静态版

```bash
cd frontend
npx vite preview --outDir ../docs/static_site --port 4180
# 打开 http://127.0.0.1:4180/
```

说明：静态版没有后端，教练偏好与历史手册保存在浏览器 `localStorage`；战术手册为可打印的 HTML（浏览器「打印 → 另存为 PDF」即可得到 PDF）。

## 说明与限制

- 数据为公开数据快照（截至 2026-12-21），不是实时数据；每周二 12:00（北京时间）由 GitHub Actions 自动更新（见 `.github/workflows/update-data.yml`），也可以在 Actions 里手动触发。本地更新可依次运行 `scripts/download_data.py`、`build_data.py`、`train_models.py`、`export_static.py`，再把 `docs/static_site/data.json` 复制到 `frontend/public/data.json` 后执行 `npm run build:static`。
- 模拟与 MCTS 基于历史统计模型，结果用于决策参考而非确定性预测；阵容评分与适配度为启发式加权。
- 赔率、xG 等字段来自公开数据源，可能存在缺失；缺失时模型使用联赛均值/滚动均值回退。
