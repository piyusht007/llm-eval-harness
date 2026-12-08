"""Provider-pluggable LLM access with an on-disk response cache.

Providers:
  * mock   - offline, deterministic, free (default; used in CI)
  * openai - OpenAI API         (OPENAI_API_KEY, OPENAI_MODEL)
  * azure  - Azure OpenAI       (AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, AZURE_OPENAI_DEPLOYMENT, ...)

Every provider can be wrapped in `CachedProvider`, keyed on (provider, model, system,
user, temperature, json_mode). Commit a cache produced by a real model and CI can
replay those responses without network access or spend.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from .mock_model import mock_judge, mock_summarize


@dataclass
class Completion:
    text: str
    model: str
    cached: bool = False
    usage: dict = field(default_factory=dict)


class Provider(Protocol):
    name: str
    model: str

    def complete(
        self, system: str, user: str, *, temperature: float = 0.0, json_mode: bool = False, tag: str = ""
    ) -> Completion: ...


class MockProvider:
    """Deterministic simulator. `tag` tells it which role to play (summarize | judge)."""

    name = "mock"

    def __init__(self, model: str = "mock-1"):
        self.model = model

    def complete(
        self, system: str, user: str, *, temperature: float = 0.0, json_mode: bool = False, tag: str = ""
    ) -> Completion:
        text = mock_judge(user) if tag == "judge" else mock_summarize(system, user)
        return Completion(text=text, model=self.model, usage={"prompt_tokens": 0, "completion_tokens": 0})


class _OpenAIBase:
    name = "openai"
    max_retries = 4

    def __init__(self, client, model: str):
        self.client = client
        self.model = model

    def complete(
        self, system: str, user: str, *, temperature: float = 0.0, json_mode: bool = False, tag: str = ""
    ) -> Completion:
        kwargs = dict(
            model=self.model,
            temperature=temperature,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        delay = 1.0
        for attempt in range(self.max_retries):
            try:
                resp = self.client.chat.completions.create(**kwargs)
                usage = getattr(resp, "usage", None)
                return Completion(
                    text=resp.choices[0].message.content or "",
                    model=getattr(resp, "model", self.model),
                    usage={
                        "prompt_tokens": getattr(usage, "prompt_tokens", 0),
                        "completion_tokens": getattr(usage, "completion_tokens", 0),
                    },
                )
            except Exception:
                if attempt == self.max_retries - 1:
                    raise
                time.sleep(delay)
                delay *= 2
        raise RuntimeError("unreachable")


class OpenAIProvider(_OpenAIBase):
    name = "openai"

    def __init__(self, model: str | None = None):
        try:
            from openai import OpenAI
        except ImportError as e:  # pragma: no cover
            raise RuntimeError("pip install 'llm-eval-harness[openai]' to use the openai provider") from e
        super().__init__(OpenAI(api_key=_require("OPENAI_API_KEY")), model or os.getenv("OPENAI_MODEL", "gpt-4o-mini"))


class AzureOpenAIProvider(_OpenAIBase):
    name = "azure"

    def __init__(self, deployment: str | None = None):
        try:
            from openai import AzureOpenAI
        except ImportError as e:  # pragma: no cover
            raise RuntimeError("pip install 'llm-eval-harness[openai]' to use the azure provider") from e
        client = AzureOpenAI(
            azure_endpoint=_require("AZURE_OPENAI_ENDPOINT"),
            api_key=_require("AZURE_OPENAI_API_KEY"),
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01"),
        )
        super().__init__(client, deployment or _require("AZURE_OPENAI_DEPLOYMENT"))


class CachedProvider:
    """Read-through JSON file cache in front of any provider."""

    def __init__(self, inner: Provider, cache_dir: str | Path):
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self.dir = Path(cache_dir)
        self.hits = 0
        self.misses = 0

    def key(self, system: str, user: str, temperature: float, json_mode: bool) -> str:
        payload = json.dumps([self.inner.name, self.inner.model, system, user, temperature, json_mode])
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def complete(
        self, system: str, user: str, *, temperature: float = 0.0, json_mode: bool = False, tag: str = ""
    ) -> Completion:
        k = self.key(system, user, temperature, json_mode)
        path = self.dir / k[:2] / f"{k}.json"
        if path.exists():
            self.hits += 1
            data = json.loads(path.read_text(encoding="utf-8"))
            return Completion(text=data["text"], model=data["model"], cached=True, usage=data.get("usage", {}))
        self.misses += 1
        out = self.inner.complete(system, user, temperature=temperature, json_mode=json_mode, tag=tag)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.stem}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(
            json.dumps({"text": out.text, "model": out.model, "usage": out.usage, "tag": tag}), encoding="utf-8"
        )
        tmp.replace(path)
        return out


def _require(var: str) -> str:
    val = os.getenv(var)
    if not val:
        raise RuntimeError(f"environment variable {var} is required for this provider (see .env.example)")
    return val


def get_provider(
    name: str | None = None, *, role: str = "task", cache_dir: str | None = None, use_cache: bool = True
) -> Provider:
    """Build a provider by name. role='judge' picks up EVAL_JUDGE_MODEL / AZURE_OPENAI_JUDGE_DEPLOYMENT."""
    name = (name or os.getenv("EVAL_PROVIDER") or "mock").lower()
    if name == "mock":
        p: Provider = MockProvider("mock-judge-1" if role == "judge" else "mock-summarizer-1")
    elif name == "openai":
        p = OpenAIProvider((os.getenv("EVAL_JUDGE_MODEL") or None) if role == "judge" else None)
    elif name == "azure":
        p = AzureOpenAIProvider((os.getenv("AZURE_OPENAI_JUDGE_DEPLOYMENT") or None) if role == "judge" else None)
    else:
        raise ValueError(f"unknown provider '{name}' (expected mock | openai | azure)")
    if use_cache:
        p = CachedProvider(p, cache_dir or os.getenv("EVAL_CACHE_DIR", ".eval_cache"))
    return p
