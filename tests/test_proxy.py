from __future__ import annotations

import sys

sys.path.insert(0, "qhgas")

from app.proxy import extract_openid, lan_source, qhgas_host
from app.redact import mask_openid

OPENID = "mockopenid012345678901234567"


def test_openid_extraction_requires_qhgas_index_route() -> None:
    assert extract_openid(f"http://wkf.qhgas.com/index.html?openid={OPENID}") == OPENID
    assert extract_openid(f"/other?openid={OPENID}") is None
    assert extract_openid("/index.html?openid=too-short") is None


def test_proxy_filters() -> None:
    assert lan_source("192.168.1.2")
    assert lan_source("127.0.0.1")
    assert not lan_source("8.8.8.8")
    assert qhgas_host("wkf.qhgas.com")
    assert not qhgas_host("qhgas.com.example.org")


def test_masked_identifier() -> None:
    assert mask_openid(OPENID).startswith("mock…")
    assert mask_openid(OPENID).endswith("4567")
