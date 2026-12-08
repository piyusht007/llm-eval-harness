"""Config (eval.toml), golden-set loading and a tiny .env loader (no extra dependencies)."""

from __future__ import annotations

import hashlib
import json
import os
import tomllib
from pathlib import Path

REQUIRED_CASE_KEYS = {"id", "transcript", "required_facts", "expected"}


def load_config(path: str | Path = "eval.toml") -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def load_dotenv(path: str | Path = ".env") -> None:
    """Populate os.environ from a .env file without overriding existing variables."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if v.strip():
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_golden(path: str | Path) -> list[dict]:
    cases, seen = [], set()
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            case = json.loads(line)
            missing = REQUIRED_CASE_KEYS - case.keys()
            if missing:
                raise ValueError(f"{path}:{n}: case is missing keys {sorted(missing)}")
            if case["id"] in seen:
                raise ValueError(f"{path}:{n}: duplicate case id {case['id']}")
            seen.add(case["id"])
            cases.append(case)
    return cases


def file_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]
