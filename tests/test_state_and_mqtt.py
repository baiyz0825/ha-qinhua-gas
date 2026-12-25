from __future__ import annotations

import sys

sys.path.insert(0, "qhgas")

from app.mqtt import MqttPublisher, discovery_payloads
from app.state import AddonState, SessionState


def test_session_expiry_and_recovery() -> None:
    state = AddonState()
    state.expired()
    assert not state.available and state.session is SessionState.EXPIRED
    state.recovered()
    assert state.available and state.session is SessionState.RECOVERED


def test_discovery_contains_required_entities() -> None:
    payloads = discovery_payloads("mock0001", "尾号 0001")
    all_payloads = list(payloads.values())
    assert any(x.get("device_class") == "monetary" for x in all_payloads)
    assert any(x.get("state_class") == "total_increasing" for x in all_payloads)
    assert any(x.get("name") == "最近缴费时间" and x.get("device_class") == "timestamp" for x in all_payloads)
    signal_cfg = payloads["homeassistant/sensor/qhgas_mock0001/signal/config"]
    assert "unit_of_measurement" not in signal_cfg
    session_cfg = payloads["homeassistant/binary_sensor/qhgas_mock0001/session/config"]
    assert session_cfg["availability_topic"] == "qhgas/status"
    assert "true" in session_cfg["value_template"]
    assert any("binary_sensor" in topic for topic in payloads)
    assert any("button" in topic for topic in payloads)
    assert any("event" in topic for topic in payloads)


class _FakeMqttClient:
    def __init__(self) -> None:
        self.published: list[tuple[str, str, bool]] = []

    def publish(self, topic: str, payload: str, retain: bool = False) -> None:
        self.published.append((topic, payload, retain))


def test_mqtt_publisher_availability_and_expiry() -> None:
    pub = MqttPublisher({"host": "core-mosquitto", "port": 1883})
    fake = _FakeMqttClient()
    pub.client = fake
    pub.publish_discovery("mock0001", "尾号 0001")
    pub.publish_state("mock0001", {"balance": "100.00", "session_expired": False})
    pub.publish_expired("mock0001")
    topics = {t: (p, r) for t, p, r in fake.published}
    assert topics["qhgas/mock0001/availability"] == ("offline", True)
    assert '"session_expired": true' in topics["qhgas/mock0001/session"][0]
    assert topics["qhgas/mock0001/event"][1] is False
