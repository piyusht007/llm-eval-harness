"""Versioned prompt files.

A prompt file is Markdown with a small front-matter block and two sections:

    ---
    id: support-summary
    version: v2
    temperature: 0
    ---
    ## System
    ...instructions...
    ## User
    ...template with {{placeholders}}...

`{{name}}` placeholders are used (instead of str.format braces) so that prompts can
contain literal JSON examples.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

_SECTION_RE = re.compile(r"^##\s+(System|User)\s*$", re.MULTILINE | re.IGNORECASE)
_PLACEHOLDER_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")


@dataclass(frozen=True)
class Prompt:
    path: str
    system: str
    user_template: str
    meta: dict = field(default_factory=dict)

    @property
    def version(self) -> str:
        return str(self.meta.get("version", Path(self.path).stem))

    @property
    def temperature(self) -> float:
        return float(self.meta.get("temperature", 0))

    @property
    def sha256(self) -> str:
        return hashlib.sha256((self.system + "\x00" + self.user_template).encode("utf-8")).hexdigest()[:12]

    def render(self, **values: str) -> str:
        def sub(m: re.Match) -> str:
            key = m.group(1)
            if key not in values:
                raise KeyError(f"prompt {self.path} needs a value for '{{{{{key}}}}}'")
            return str(values[key])

        return _PLACEHOLDER_RE.sub(sub, self.user_template)


def parse_prompt(text: str, path: str = "<string>") -> Prompt:
    meta: dict = {}
    body = text
    if text.lstrip().startswith("---"):
        _, fm, body = text.lstrip().split("---", 2)
        for line in fm.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()

    parts = _SECTION_RE.split(body)
    # parts = [preamble, name1, content1, name2, content2, ...]
    sections = {parts[i].lower(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    if "system" not in sections or "user" not in sections:
        raise ValueError(f"{path}: prompt must contain '## System' and '## User' sections")
    return Prompt(path=path, system=sections["system"], user_template=sections["user"], meta=meta)


def load_prompt(path: str | Path) -> Prompt:
    p = Path(path)
    return parse_prompt(p.read_text(encoding="utf-8"), path=p.as_posix())
