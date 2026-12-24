# 西安秦华燃气 Home Assistant Add-on

[![CI](https://github.com/baiyz0825/ha-qinhua-gas/actions/workflows/ci.yml/badge.svg)](https://github.com/baiyz0825/ha-qinhua-gas/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/baiyz0825/ha-qinhua-gas)](https://github.com/baiyz0825/ha-qinhua-gas/releases)
[![License](https://img.shields.io/github/license/baiyz0825/ha-qinhua-gas)](LICENSE)

> **非官方、仅只读。** 本项目与西安秦华燃气无任何关联，仅供本人账号的学习与只读数据访问。请先阅读 [免责声明](DISCLAIMER.md)，不要用于商业、批量访问、他人账号或绕过认证。

[![Open your Home Assistant instance and show the add add-on repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fbaiyz0825%2Fha-qinhua-gas)

这是一个 Supervisor Add-on：通过用户自己微信微网厅获得的 openid 重新认证，只读取余额、气价、表具、电池、信号、用气和缴费历史，并用 MQTT Discovery 自动创建实体。没有、也不会加入控阀、写表或缴费接口。

```mermaid
flowchart LR
  I[iPhone 微信微网厅] -->|仅明文 HTTP /index.html| P[临时 LAN 代理]
  P -->|openid，验证后立即关闭| A[Qhgas Add-on 私有 /data]
  A -->|只读加密请求，≥30 分钟| W[秦华微网厅]
  A -->|MQTT Discovery| H[Home Assistant]
```

## 安装与授权

1. Settings → Add-ons → Add-on Store → repositories，添加本仓库，安装 **Qinhua Gas (read-only)**。
2. 确保已安装并运行 MQTT（例如 `core-mosquitto`）；没有 MQTT 时管理页会明确提示，add-on 仍可授权和诊断。
3. 打开 Ingress 管理页，默认轮询 60 分钟（最小 30 分钟）。
4. 点“开始抓取”，iPhone Wi-Fi 的 HTTP 代理设为 HA 主机 IP 与 `8899`；在微信打开「西安秦华燃气」→微网厅。
5. 验证成功后代理立即关闭。**iOS 无法由 add-on 远程关闭代理，请自行关闭 iPhone Wi-Fi 代理。**

也可以仅粘贴自己的微网厅链接/openid；它仅保存到 add-on 私有 `/data`，日志、诊断和 MQTT 绝不会包含它。

## 实体

每张卡会出现一个 MQTT 设备：余额（元）、当前气价、电池电压、信号、阀门状态、表底累计用气量、本月用气、上月用气、最近缴费金额、最后更新时间、会话状态（二元传感器）及“立即刷新”按钮。所有实体均保留 MQTT availability；认证失效时会话状态为 problem，其余数据不再冒充新鲜数据。

```yaml
automation:
  - alias: 提醒秦华燃气授权失效
    triggers:
      - trigger: event
        event_type: qhgas_session_expired
    actions:
      - action: notify.notify
        data:
          message: 秦华燃气授权已过期，请在 Add-on Ingress 页重新授权。
```

```yaml
type: entities
title: 秦华燃气
entities:
  - sensor.qhgas_mock0001_balance
  - sensor.qhgas_mock0001_price
  - binary_sensor.qhgas_mock0001_session
  - button.qhgas_mock0001_refresh
```

## 工作原理与隐私

- 临时代理只接受局域网来源；仅从 `*.qhgas.com` 的明文 HTTP `GET /index.html?...&openid=` 提取 28 位 openid。其他 HTTP 透明转发且不记录；HTTPS CONNECT 只做盲转发，绝不解密或记录。
- 请求使用重新认证取得的短期会话；遇到 401 自动认证并重试一次，仍失败才发 `qhgas_session_expired` 和固定 ID 的持久通知。
- 所有查询间隔至少 30 分钟，默认 60 分钟并带抖动和失败退避。

## FAQ / 排障

- **为何 iPhone 还不能上网？** 授权成功后必须手动关闭 Wi-Fi 代理。
- **没有数据？** 检查 MQTT 是否运行、卡片是否为物联网表，并在脱敏日志中查看错误；不要在 issue 贴 openid、卡号、链接、token 或截图。
- **openid/授权过期？** 在 Ingress 页重新授权；add-on 不会尝试绕过认证。
- **接口不稳定？** 微信网页端接口并非公开 API，可能变化或限流，请降低刷新频率。

## 致谢

协议字段的互操作性参考了 [KleinPan/qhgas-ha](https://github.com/KleinPan/qhgas-ha) 和 [chjspp520/xian-gas](https://github.com/chjspp520/xian-gas)；本项目重新实现为 Supervisor Add-on，并强化了认证、隐私和只读边界。
