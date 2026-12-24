from __future__ import annotations

import json
from typing import Any

from .redact import redact

DISCOVERY = "homeassistant"


def discovery_payloads(device_id: str, card_label: str) -> dict[str, dict[str, Any]]:
    device = {"identifiers": [f"qhgas_{device_id}"], "name": f"秦华燃气 {card_label}", "manufacturer": "Xi'an Qinhua Gas", "model": "Read-only cloud meter"}
    base = {"device": device, "availability_topic": "qhgas/status", "payload_available": "online", "payload_not_available": "offline", "state_topic": f"qhgas/{device_id}/state"}
    specs = {
        "balance": {"name": "余额", "unit_of_measurement": "元", "device_class": "monetary", "value_template": "{{ value_json.balance }}"},
        "price": {"name": "当前气价", "unit_of_measurement": "元/m³", "value_template": "{{ value_json.nowPrice }}"},
        "battery": {"name": "电池电压", "unit_of_measurement": "V", "device_class": "voltage", "value_template": "{{ value_json.battery_level }}"},
        "signal": {"name": "信号", "unit_of_measurement": "dBm", "device_class": "signal_strength", "value_template": "{{ value_json.signal }}"},
        "valve": {"name": "阀门状态", "value_template": "{{ value_json.valveState }}"},
        "total_gas": {"name": "表底累计用气量", "unit_of_measurement": "m³", "device_class": "gas", "state_class": "total_increasing", "value_template": "{{ value_json.total_gas }}"},
        "monthly_gas": {"name": "本月用气", "unit_of_measurement": "m³", "device_class": "gas", "value_template": "{{ value_json.monthly_gas }}"},
        "last_month_gas": {"name": "上月用气", "unit_of_measurement": "m³", "device_class": "gas", "value_template": "{{ value_json.last_month_gas }}"},
        "last_payment": {"name": "最近缴费金额", "unit_of_measurement": "元", "device_class": "monetary", "value_template": "{{ value_json.last_payment }}"},
        "updated": {"name": "最后更新时间", "device_class": "timestamp", "value_template": "{{ value_json.updated }}"},
    }
    result: dict[str, dict[str, Any]] = {}
    for key, extra in specs.items():
        result[f"{DISCOVERY}/sensor/qhgas_{device_id}/{key}/config"] = base | {"unique_id": f"qhgas_{device_id}_{key}"} | extra
    result[f"{DISCOVERY}/binary_sensor/qhgas_{device_id}/session/config"] = base | {"name": "会话状态", "unique_id": f"qhgas_{device_id}_session", "device_class": "problem", "value_template": "{{ value_json.session_expired }}", "payload_on": "true", "payload_off": "false"}
    result[f"{DISCOVERY}/button/qhgas_{device_id}/refresh/config"] = {"name": "立即刷新", "unique_id": f"qhgas_{device_id}_refresh", "command_topic": f"qhgas/{device_id}/refresh", "payload_press": "PRESS", "device": device}
    return result


class MqttPublisher:
    """Tiny paho wrapper. It does nothing until Supervisor provides mqtt service credentials."""
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config, self.client = config or {}, None

    def available(self) -> bool:
        return bool(self.config.get("host"))

    def start(self) -> None:
        """Connect using Supervisor's service credentials and install LWT."""
        if not self.available() or self.client:
            return
        import paho.mqtt.client as mqtt

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        if self.config.get("username"):
            client.username_pw_set(self.config["username"], self.config.get("password"))
        client.will_set("qhgas/status", "offline", retain=True)
        client.connect_async(self.config["host"], int(self.config.get("port", 1883)))
        client.loop_start()
        client.publish("qhgas/status", "online", retain=True)
        self.client = client

    def publish_discovery(self, device_id: str, label: str) -> None:
        if not self.client:
            return
        for topic, data in discovery_payloads(device_id, label).items():
            self.client.publish(topic, json.dumps(data, ensure_ascii=False), retain=True)

    def publish_state(self, device_id: str, state: dict[str, Any]) -> None:
        if self.client:
            self.client.publish(f"qhgas/{device_id}/state", json.dumps(state, ensure_ascii=False, default=redact), retain=True)
