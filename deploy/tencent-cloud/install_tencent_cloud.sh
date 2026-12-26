#!/usr/bin/env bash
# ==============================================================================
# 霍尔果斯口岸国际物流实时监测中心 — 腾讯云服务器一键部署脚本 (v2.2.0)
# 适用系统：Ubuntu 20.04/22.04/24.04 · Debian 11/12 · OpenCloudOS · CentOS/Rocky
# 用法：
#   sudo bash deploy/tencent-cloud/install_tencent_cloud.sh
# 可选环境变量：
#   KHORGOS_PORT=18620 KHORGOS_ACCESS_KEY="你的团队密钥" sudo -E bash deploy/tencent-cloud/install_tencent_cloud.sh
# ==============================================================================
set -euo pipefail

APP_DIR="${KHORGOS_INSTALL_DIR:-/opt/khorgos-logistics-monitor}"
PORT="${KHORGOS_PORT:-18620}"
EDITION="${KHORGOS_EDITION:-cn}"
ACCESS_KEY="${KHORGOS_ACCESS_KEY:-}"
PUBLIC_READONLY="${KHORGOS_PUBLIC_READONLY:-1}"
SERVICE_NAME="khorgos-monitor"

echo "================================================================"
echo "  霍尔果斯口岸国际物流监测中心 · 腾讯云 24 小时云端部署脚本"
echo "================================================================"

if [ "$(id -u)" -ne 0 ]; then
  echo "[错误] 请使用 root 或 sudo 权限运行本脚本。"
  exit 1
fi

# 1. 检测并安装基础依赖 (python3 / venv / git)
if command -v apt-get >/dev/null 2>&1; then
  apt-get update -y
  apt-get install -y python3 python3-venv python3-pip git curl
elif command -v dnf >/dev/null 2>&1; then
  dnf install -y python3 python3-pip git curl
elif command -v yum >/dev/null 2>&1; then
  yum install -y python3 python3-pip git curl
fi

# 2. 同步代码到 /opt/khorgos-logistics-monitor
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_SRC="$(cd "$SCRIPT_DIR/../.." && pwd)"

if [ -f "$REPO_SRC/server_cloud.py" ] && [ "$REPO_SRC" != "$APP_DIR" ]; then
  echo "[1/5] 复制项目文件到 $APP_DIR ..."
  mkdir -p "$APP_DIR"
  cp -r "$REPO_SRC/app" "$REPO_SRC/server_cloud.py" "$REPO_SRC/requirements-server.txt" "$APP_DIR/"
elif [ ! -f "$APP_DIR/server_cloud.py" ]; then
  echo "[1/5] 克隆仓库到 $APP_DIR ..."
  git clone --depth=1 https://github.com/zikrullam9-netizen/khorgos-logistics-monitor.git "$APP_DIR"
else
  echo "[1/5] 已存在项目目录 $APP_DIR，直接更新依赖..."
fi

# 3. 创建虚拟环境并用腾讯云 PyPI 内网镜像加速安装
echo "[2/5] 创建 Python 虚拟环境并安装服务端依赖（腾讯云高速源）..."
cd "$APP_DIR"
python3 -m venv .venv
"$APP_DIR/.venv/bin/pip" install --upgrade pip -i https://mirrors.cloud.tencent.com/pypi/simple
"$APP_DIR/.venv/bin/pip" install -r requirements-server.txt -i https://mirrors.cloud.tencent.com/pypi/simple

mkdir -p "$APP_DIR/data/exports"

# 4. 写入 systemd 守护进程（开机自启 + 崩溃自动重启）
echo "[3/5] 配置 systemd 后台常驻服务 ($SERVICE_NAME)..."
cat > "/etc/systemd/system/${SERVICE_NAME}.service" <<EOF
[Unit]
Description=Khorgos Port International Logistics Monitor (Tencent Cloud Server)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=${APP_DIR}
Environment="TZ=Asia/Shanghai"
Environment="KHORGOS_CLOUD_MODE=1"
Environment="KHORGOS_EDITION=${EDITION}"
Environment="KHORGOS_HOST=0.0.0.0"
Environment="KHORGOS_PORT=${PORT}"
Environment="KHORGOS_DATA_DIR=${APP_DIR}/data"
Environment="KHORGOS_ACCESS_KEY=${ACCESS_KEY}"
Environment="KHORGOS_PUBLIC_READONLY=${PUBLIC_READONLY}"
ExecStart=${APP_DIR}/.venv/bin/python ${APP_DIR}/server_cloud.py
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable "${SERVICE_NAME}"
systemctl restart "${SERVICE_NAME}"

# 5. 放行本机防火墙端口（同时提醒在腾讯云控制台安全组放行）
echo "[4/5] 尝试放行系统防火墙端口 ${PORT}..."
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "Status: active"; then
  ufw allow "${PORT}/tcp" || true
elif command -v firewall-cmd >/dev/null 2>&1 && systemctl is-active --quiet firewalld; then
  firewall-cmd --permanent --add-port="${PORT}/tcp" || true
  firewall-cmd --reload || true
fi

sleep 2
PUB_IP="$(curl -s --max-time 4 http://metadata.tencentyun.com/latest/meta-data/public-ipv4 2>/dev/null || curl -s --max-time 4 https://ifconfig.me 2>/dev/null || echo '你的腾讯云公网IP')"

echo ""
echo "================================================================"
echo "  [5/5] 部署成功！服务状态如下："
systemctl is-active "${SERVICE_NAME}" && echo "  运行状态：RUNNING（开机自启已开启）"
echo "----------------------------------------------------------------"
echo "  电脑浏览器 / 云端接入版.exe 填写地址："
echo "    http://${PUB_IP}:${PORT}"
echo ""
echo "  手机端直接打开（微信/Safari/安卓浏览器极速直连）："
echo "    http://${PUB_IP}:${PORT}/mobile"
echo ""
echo "  健康检查接口："
echo "    http://${PUB_IP}:${PORT}/api/health"
echo ""
echo "  【重要提示】请务必在腾讯云控制台 -> 防火墙 / 安全组中放行 TCP ${PORT} 端口！"
echo "  常用运维命令："
echo "    查看日志：journalctl -u ${SERVICE_NAME} -f"
echo "    重启服务：systemctl restart ${SERVICE_NAME}"
echo "================================================================"
