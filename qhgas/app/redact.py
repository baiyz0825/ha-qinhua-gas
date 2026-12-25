from __future__ import annotations

import re

OPENID = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9_-]{28}(?![A-Za-z0-9])")
SENSITIVE = re.compile(r"(?i)(authorization|token|openid|cardId|userName|user_id|telephone|orderNo|f_meternumber|f_barcode|ukey|password)\s*[:=]\s*[^,\s]+")


def redact(value: object) -> str:
    text = str(value)
    text = OPENID.sub(lambda m: f"{m.group()[:4]}…{m.group()[-4:]}", text)
    return SENSITIVE.sub(lambda m: f"{m.group(1)}=<redacted>", text)


def mask_openid(openid: str) -> str:
    return f"{openid[:4]}…{openid[-4:]}" if len(openid) >= 8 else "<not set>"


def mask_card(card_id: str) -> str:
    return f"尾号 {card_id[-4:]}" if len(card_id) >= 4 else "尾号 ****"
