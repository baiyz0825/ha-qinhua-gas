#!/usr/bin/env python3
"""Conservative repository scanner: catches likely real identifiers before commits/CI."""
from __future__ import annotations

import re
import sys
from pathlib import Path

SKIP = {".git", ".venv", "__pycache__", "data"}
RULES = {
    "private key": re.compile(r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----"),
    "github token": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    "jwt": re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    "openid": re.compile(r"(?i)openid[=:][\"']?[A-Za-z0-9_-]{28}"),
}

bad = []
for path in Path(".").rglob("*"):
    if any(part in SKIP for part in path.parts) or not path.is_file() or path.stat().st_size > 1_000_000:
        continue
    try: text = path.read_text(errors="ignore")
    except OSError: continue
    for label, rule in RULES.items():
        if rule.search(text): bad.append(f"{path}: possible {label}")
if bad:
    print("\n".join(bad)); sys.exit(1)
print("secret scan passed")
