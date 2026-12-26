# 腾讯云服务器 24 小时云端部署与多端接入指南（v2.2.0）

将本程序部署到您的 **腾讯云轻量应用服务器（Lighthouse）** 或 **云服务器 CVM** 后，您可以实现：
- **24 小时不间断采集** 霍尔果斯排号、中欧班列、27 种进出口商品价格、中国银行外汇牌价与走廊气象；
- **全员/多设备毫秒级国内直连**：Windows「云端接入版 `.exe`」、公司任意电脑浏览器、iPhone Safari、安卓 APK 与微信公众号定时日报全部直连您的腾讯云服务器，不再依赖 GitHub 或本机开机；
- **团队共享台账**：在途发运 6 阶段看板、历史 A4 报价单、车队通讯录与一线情报全团队实时同步。

---

## 第一步：在腾讯云控制台放行端口

登录腾讯云控制台 → 进入您的服务器 → **防火墙（轻量应用服务器）** 或 **安全组（CVM）** → 添加入站规则：
- 协议：`TCP`
- 端口：`18620`（如果后续配了域名 + Nginx，可额外放行 `80` 和 `443`）
- 来源：`0.0.0.0/0`

---

## 第二步：一键部署服务端（任选一种方式）

### 方式 A：Linux 原生一键安装脚本（最推荐，5 分钟完成 + 自动开机自启）

登录腾讯云 SSH 终端执行：

```bash
git clone --depth=1 https://github.com/zikrullam9-netizen/khorgos-logistics-monitor.git /opt/khorgos-logistics-monitor
cd /opt/khorgos-logistics-monitor

# 开放模式一键部署（个人或内网推荐）：
sudo bash deploy/tencent-cloud/install_tencent_cloud.sh

# 如需开启「团队管理密钥」（所有人可看盘，仅持密钥者可增删改订单/报价/设置）：
KHORGOS_ACCESS_KEY="这里填你的自定义密钥" sudo -E bash deploy/tencent-cloud/install_tencent_cloud.sh
```

> 脚本自动使用**腾讯云内网 PyPI 镜像**加速安装，无需代理，几秒钟完成依赖安装并注册 `systemd` 后台服务。

### 方式 B：Docker Compose 一键启动（适合已装 Docker 的服务器）

```bash
git clone --depth=1 https://github.com/zikrullam9-netizen/khorgos-logistics-monitor.git
cd khorgos-logistics-monitor

# 可选：如要设置管理密钥，执行：export KHORGOS_ACCESS_KEY="你的密钥"
docker compose up -d --build
```

数据库与导出文件自动持久化保存在 `./cloud_data/` 目录，容器重启数据不丢失。

---

## 第三步：电脑端 & 手机端接入您的腾讯云服务器

1. **Windows 桌面「云端接入版 `.exe`」（本仓库专门为您打包的独立客户端）**：
   - 双击 `dist\霍尔果斯物流监控_云端接入版.exe`；
   - 填入您的腾讯云服务器地址（例如 `http://您的公网IP:18620` 或 `https://您的域名`）及可选管理密钥；
   - 点击 **「测试连通性并立即接入」**，自动保存地址并直接打开原生桌面工作台（支持托盘常驻、随时切换服务器）。
2. **Windows 本地独立版（国内特供版 / 全球版）云端双向同步**：
   - 打开左侧 **「数据源与设置」** → 找到 **「腾讯云服务器云端同步」** 卡片；
   - 填入腾讯云地址后，可一键 **「上传本地台账到腾讯云」** 或 **「从腾讯云拉取同步到本地」**。
3. **手机端（iPhone / 安卓 / 微信）极速直连**：
   - 方式 1（最简单）：手机浏览器或微信直接打开 `http://您的公网IP:18620/mobile`（iPhone Safari 点分享 →「添加到主屏幕」即成为专属国内极速 App）；
   - 方式 2（安卓独立 APK）：在安卓 App 底部「设置」页填入您的腾讯云地址，立即切为腾讯云直连模式。
4. **域名 HTTPS 与微信小程序上线（可选）**：
   - 若您有已备案域名并申请了腾讯云免费 SSL 证书，参考本目录 `nginx.conf.example` 配置反代（已内置 SSE `proxy_buffering off`），即可实现 `https://` 加密访问并直接填为微信小程序合法域名。
