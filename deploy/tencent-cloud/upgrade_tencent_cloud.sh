#!/usr/bin/env bash
# ==============================================================================
# 霍尔果斯口岸国际物流监测中心 — 腾讯云服务器无损热升级脚本 (保留数据库与密钥)
# 用法：上传新版 khorgos-tencent-server.tar.gz 到 /root 后执行：
#   tar -xzf /root/khorgos-tencent-server.tar.gz -C /root && bash /root/khorgos-server/deploy/tencent-cloud/upgrade_tencent_cloud.sh
# ==============================================================================
set -euo pipefail

APP_DIR="${KHORGOS_INSTALL_DIR:-/opt/khorgos-logistics-monitor}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "================================================================"
echo "  正在无损升级腾讯云服务端 -> ${APP_DIR} (保留全部历史数据库与密钥)"
echo "================================================================"

if [ ! -d "$APP_DIR" ]; then
  echo "未检测到旧安装目录，自动转为全新安装..."
  exec bash "$SCRIPT_DIR/install_tencent_cloud.sh"
fi

cp -rf "$SRC_DIR/app" "$APP_DIR/"
cp -f "$SRC_DIR/server_cloud.py" "$SRC_DIR/requirements-server.txt" "$APP_DIR/"

"$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements-server.txt" -i https://mirrors.cloud.tencent.com/pypi/simple

systemctl restart khorgos-monitor
sleep 2
echo "升级完成！当前服务健康状态："
curl -s http://127.0.0.1:18620/api/health
echo ""
