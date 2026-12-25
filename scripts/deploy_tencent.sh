#!/usr/bin/env bash
# 腾讯云轻量应用服务器（Ubuntu 24.04 LTS）一键部署脚本
# 用法: sudo bash deploy_tencent.sh /path/to/足球教练智能助教_英超版_分享包.zip [端口，默认80]
set -euo pipefail

ZIP="${1:-}"
PORT="${2:-80}"
APP_DIR="/opt/football-coach-agent"
SERVICE="football-coach"

if [ -z "$ZIP" ] || [ ! -f "$ZIP" ]; then
  echo "用法: sudo bash $0 /path/to/足球教练智能助教_英超版_分享包.zip [端口，默认80]"
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "未找到 python3，请确认服务器是 Ubuntu 24.04 或更新版本"; exit 1
fi
PYVER=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
if [ "$(printf '%s\n' 3.12 "$PYVER" | sort -V | head -n1)" != "3.12" ]; then
  echo "当前 Python 版本为 $PYVER，项目依赖需要 Python >= 3.12（请使用 Ubuntu 24.04 镜像）"; exit 1
fi

echo "[1/6] 安装系统依赖 (python3-venv / unzip / curl)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y python3-venv python3-pip unzip curl ca-certificates

echo "[2/6] 解压项目到 $APP_DIR"
rm -rf "$APP_DIR"
mkdir -p "$APP_DIR"
unzip -q -o "$ZIP" -d "$APP_DIR"

echo "[3/6] 创建虚拟环境并安装 Python 依赖（清华镜像）"
cd "$APP_DIR"
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip -q -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv/bin/python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

echo "[4/6] 写入 systemd 服务"
cat > "/etc/systemd/system/$SERVICE.service" <<EOF
[Unit]
Description=Football Coach Agent (Premier League)
After=network.target

[Service]
Type=simple
WorkingDirectory=$APP_DIR/backend
ExecStart=$APP_DIR/.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

echo "[5/6] 启动服务并设置开机自启"
systemctl daemon-reload
systemctl enable "$SERVICE" >/dev/null
systemctl restart "$SERVICE"
sleep 3
systemctl --no-pager --full status "$SERVICE" | head -n 12 || true

echo "[6/6] 本机自检"
curl -fsS "http://127.0.0.1:$PORT/api/health" && echo

IP=$(curl -fsS --max-time 5 https://api.ipify.org || true)
echo
echo "部署完成！"
echo "请在腾讯云控制台「轻量应用服务器 → 防火墙」确认已放行 TCP $PORT 端口"
echo "然后浏览器打开: http://${IP:-<服务器公网IP>}/"
echo "查看日志: journalctl -u $SERVICE -f"
