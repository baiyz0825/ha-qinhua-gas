# 西安秦华燃气 Home Assistant Add-on

[![CI](https://github.com/baiyz0825/ha-qinhua-gas/actions/workflows/ci.yml/badge.svg)](https://github.com/baiyz0825/ha-qinhua-gas/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/baiyz0825/ha-qinhua-gas)](https://github.com/baiyz0825/ha-qinhua-gas/releases)
[![License](https://img.shields.io/github/license/baiyz0825/ha-qinhua-gas)](LICENSE)

> **免责声明 / Disclaimer：** 本项目为非官方个人学习项目，与西安秦华燃气及其关联方无任何关联，仅供个人学习与对**本人账号**数据的只读访问。严禁用于商业用途、批量爬取、访问他人数据或绕过认证；使用前请先阅读完整的 [免责声明 (DISCLAIMER.md)](DISCLAIMER.md)。

[![Open your Home Assistant instance and show the add add-on repository dialog with a specific repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fbaiyz0825%2Fha-qinhua-gas)

这是一个 Supervisor Add-on：通过用户自己微信微网厅获得的 openid 重新认证，只读取余额、气价、表具、电池、信号、用气和缴费历史，并用 MQTT Discovery 自动创建实体。没有、也不会加入控阀、写表或缴费接口。

## 功能亮点

- **纯只读与礼貌访问**：默认 60 分钟轮询（硬性下限 30 分钟），带随机抖动与指数退避；无任何控阀/写表/缴费接口。
- **引导式 iPhone 代理抓包向导**：点击「开始抓取」后临时监听 `8899` 端口，仅拦截 `*.qhgas.com` 明文 HTTP `/index.html?openid=…`，验证后立即关闭端口；HTTPS `CONNECT` 盲转发不解密、不记录。
- **MQTT Discovery 自动发现**：通过 Supervisor `services/mqtt` 自动接入 Broker，支持多卡自动发现（每卡独立设备）及卡片筛选。
- **会话过期闭环**：遇到 401 自动重新认证并重试一次；仍失败时将表具数据置为 `unavailable`、会话二元传感器置为 `problem`，触发 `event` 实体、`qhgas_session_expired` 事件及固定 ID 的持久通知（恢复后自动清除）。
- **严格脱敏与零 CDN**：单页中文 Ingress 面板零外部 CDN；日志、诊断导出与 MQTT 不回显完整 openid、卡号、户名或令牌。

## 工作原理

```mermaid
flowchart LR
  I[iPhone 微信微网厅] -->|仅明文 HTTP /index.html| P[临时 LAN 代理]
  P -->|openid，验证后立即关闭| A[Qhgas Add-on 私有 /data]
  A -->|只读加密请求，≥30 分钟| W[秦华微网厅]
  A -->|MQTT Discovery| H[Home Assistant]
```

## 安装与授权

1. 点击上方 **Add Add-on Repository** 按钮，或在 Home Assistant 中打开 **Settings → Add-ons → Add-on Store → Repositories** 添加 `https://github.com/baiyz0825/ha-qinhua-gas`，安装 **Qinhua Gas (read-only)** 并启动。
2. 确保已安装并运行 MQTT（如 `core-mosquitto`）及 MQTT 集成；未检测到 MQTT 时管理页会明确提示，仍可完成授权与脱敏诊断。
3. 在侧边栏打开 **秦华燃气** Ingress 管理页（界面示例如下，均使用 mock 数据生成）：

![Ingress 管理页总览（Mock 数据）](docs/img/ingress-overview.png)

4. 点击 **「开始抓取（10 分钟）」**，按页面指引在 iPhone「设置 → Wi-Fi → ⓘ → 配置代理 → 手动」填入页面显示的 `HA IP` 与 `8899`：

![iPhone 临时代理抓取向导（Mock 数据）](docs/img/proxy-wizard.png)

5. 在手机微信打开「西安秦华燃气」公众号 → 微网厅，加载首页后代理自动解析并验证 `openid`，成功后立即关闭端口。**iOS 无法由加载项远程关闭代理，请在手机上手动将 Wi-Fi 代理改回「关闭」。**

也可以仅粘贴自己的微网厅链接/openid；它仅保存到 add-on 私有 `/data`，日志、诊断和 MQTT 绝不会包含它。

## 实体

每张燃气卡会自动创建一个 MQTT 设备（`qhgas_<卡号后8位>`）：

| 实体类型 | 名称 | 说明 / 单位 / Device Class |
| --- | --- | --- |
| `sensor` | 余额 | `元`，`device_class: monetary` |
| `sensor` | 当前气价 | `元/m³` |
| `sensor` | 电池电压 | `V`，`device_class: voltage` |
| `sensor` | 信号 | NB-IoT CSQ 信号值 |
| `sensor` | 阀门状态 | 只读状态文本（如开阀/关阀） |
| `sensor` | 表底累计用气量 | `m³`，`device_class: gas`，`state_class: total_increasing` |
| `sensor` | 本月用气 | `m³`，`device_class: gas` |
| `sensor` | 上月用气 | `m³`，`device_class: gas` |
| `sensor` | 最近缴费金额 | `元`，`device_class: monetary` |
| `sensor` | 最近缴费时间 | `device_class: timestamp`（ISO 8601 +08:00） |
| `sensor` | 最后更新时间 | `device_class: timestamp` |
| `binary_sensor` | 会话状态 | `device_class: problem`（正常=`off`，过期=`on`） |
| `button` | 立即刷新 | 触发一次只读刷新 |
| `event` | 授权过期事件 | `event_types: ["session_expired"]` |

所有数据传感器同时绑定服务在线状态（LWT）与卡片可用性；认证失效时数据实体变为 `unavailable`，同时 `会话状态` 变为 `problem` 并触发 `qhgas_session_expired` 事件与持久通知。

## 自动化与卡片示例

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
  - sensor.qin_hua_ran_qi_wei_hao_0001_yu_e
  - sensor.qin_hua_ran_qi_wei_hao_0001_dang_qian_qi_jie
  - sensor.qin_hua_ran_qi_wei_hao_0001_biao_di_lei_ji_yong_qi_liang
  - sensor.qin_hua_ran_qi_wei_hao_0001_ben_yue_yong_qi
  - binary_sensor.qin_hua_ran_qi_wei_hao_0001_hui_hua_zhuang_tai
  - button.qin_hua_ran_qi_wei_hao_0001_li_ji_shua_xin
```

> 提示：MQTT 自动发现的中文 `entity_id` 会随 HA 本地化拼音生成，请在 **设置 → 设备与服务 → MQTT** 中查看实际实体 ID。

## 工作原理与隐私

- 临时代理只接受局域网来源；仅从 `*.qhgas.com` 的明文 HTTP `GET /index.html?...&openid=` 提取 28 位 openid。其他 HTTP 透明转发且不记录；HTTPS CONNECT 只做盲转发，绝不解密或记录。
- 请求使用重新认证取得的短期会话；遇到 401 自动认证并重试一次，仍失败才发 `qhgas_session_expired` 和固定 ID 的持久通知。
- 所有查询间隔至少 30 分钟，默认 60 分钟并带抖动和失败退避。

## FAQ / 排障

- **为何 iPhone 还不能上网？** 授权成功后必须手动关闭 Wi-Fi 代理。
- **为何只抓取明文 HTTP？** 微信微网厅入口本身为明文 HTTP，代理无需安装证书即可提取 `openid`，同时确保所有 HTTPS 流量不被解密。
- **没有数据？** 检查 MQTT 是否运行、卡片是否为物联网表，并在脱敏日志中查看错误；不要在 issue 贴 openid、卡号、链接、token 或未脱敏截图。
- **openid/授权过期？** 在 Ingress 页重新授权；add-on 不会尝试绕过认证。
- **接口不稳定？** 微信网页端接口并非公开 API，可能变化或限流，请降低刷新频率。

## 致谢

协议字段的互操作性参考了 [KleinPan/qhgas-ha](https://github.com/KleinPan/qhgas-ha) 和 [chjspp520/xian-gas](https://github.com/chjspp520/xian-gas)；本项目重新实现为 Supervisor Add-on，并强化了认证、隐私与只读边界。
