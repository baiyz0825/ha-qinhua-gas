"""Redacted synthetic fixtures matching verified Qinhua Gas read-only response shapes."""
from __future__ import annotations

MOCK_OPENID = "mockopenid012345678901234567"

MOCK_CARDS = [
    {
        "cardId": "0000000001",
        "userId": MOCK_OPENID,
        "userName": "Mock User A",
        "telephone": "13800000001",
        "boundTime": "2025-01-01 00:00:00",
    },
    {
        "cardId": "0000000002",
        "userId": MOCK_OPENID,
        "userName": "Mock User B",
        "telephone": "13800000002",
        "boundTime": "2025-02-01 00:00:00",
    },
]

MOCK_BALANCE = {
    "0000000001": {
        "cardId": "0000000001",
        "balance": "128.50",
        "nowPrice": "2.18",
        "battery_level": "3.6",
        "signal": "21",
        "valveState": "开阀",
        "date": "2026-12-24 08:30:00.0",
        "msg": "成功",
        "resultValue": 0,
    },
    "0000000002": {
        "cardId": "0000000002",
        "balance": "64.20",
        "nowPrice": "2.18",
        "battery_level": "3.5",
        "signal": "18",
        "valveState": "开阀",
        "date": "2026-12-24 08:15:00.0",
        "msg": "成功",
        "resultValue": 0,
    },
}

MOCK_METER = {
    "0000000001": [
        {
            "f_barcode": "0000000001",
            "f_hand_date": "2026-12-23 00:00:00.0",
            "f_jval": 120.0,
            "f_meter_base": 500.0,
            "f_meternumber": "00000000000001",
            "f_now_price": 2.18,
            "f_status": "正常",
            "f_tablebase": 499.0,
            "f_times": 1,
            "f_upload_type": "自动上报",
        },
        {
            "f_barcode": "0000000001",
            "f_hand_date": "2026-12-24 00:00:00.0",
            "f_jval": 128.5,
            "f_meter_base": 512.4,
            "f_meternumber": "00000000000001",
            "f_now_price": 2.18,
            "f_status": "正常",
            "f_tablebase": 512.4,
            "f_times": 1,
            "f_upload_type": "自动上报",
        },
    ],
    "0000000002": [
        {
            "f_barcode": "0000000002",
            "f_hand_date": "2026-12-24 00:00:00.0",
            "f_jval": 64.2,
            "f_meter_base": 210.5,
            "f_meternumber": "00000000000002",
            "f_now_price": 2.18,
            "f_status": "正常",
            "f_tablebase": 210.5,
            "f_times": 1,
            "f_upload_type": "自动上报",
        }
    ],
}

MOCK_USAGE = {
    ("0000000001", "本月"): [{"day": "2026-12-01", "f_gas": 1.5}, {"day": "2026-12-02", "f_gas": 2.25}],
    ("0000000001", "上月"): [{"day": "2026-11-01", "f_gas": 10.0}, {"day": "2026-11-02", "f_gas": 5.5}],
    ("0000000002", "本月"): [{"day": "2026-12-01", "f_gas": 0.8}],
    ("0000000002", "上月"): [],
}

MOCK_PAYMENTS = {
    "0000000001": [
        {
            "cardId": "0000000001",
            "orderDate": "2026-10-01 09:00:00",
            "orderMoney": 100,
            "orderNo": "202610010000000000001",
            "state": "已付款",
            "userName": "Mock User A",
        },
        {
            "cardId": "0000000001",
            "orderDate": "2026-12-10 14:20:30",
            "orderMoney": 200,
            "orderNo": "202612100000000000002",
            "state": "已付款",
            "userName": "Mock User A",
        },
    ],
    "0000000002": [],
}
