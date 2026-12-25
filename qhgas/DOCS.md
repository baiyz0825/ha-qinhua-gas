# Qinhua Gas

本加载项仅对**个人账号**进行只读数据查询，不包含任何控阀、写表或缴费操作。

## 快速开始

1. 确保 Home Assistant 已安装并启动 MQTT Broker（例如官方 `Mosquitto broker`）及 MQTT 集成。
2. 启动本加载项后，点击侧边栏 **秦华燃气**（Ingress 管理页）。
3. 点击 **开始抓取**，按向导在 iPhone Wi-Fi 中临时设置 HTTP 代理为 `HA 主机IP:8899`，然后在微信打开「西安秦华燃气」公众号微网厅。
4. 授权保存后代理会立即关闭；**请务必在 iPhone 上手动关闭 Wi-Fi 代理**。
5. 也可直接在管理页粘贴微网厅链接或 28 位 openid，或在加载项「配置」中填写 `openid` 与 `poll_minutes`（最低 30 分钟）。
