"""LLM client abstraction shared by generation, LLM-as-judge and KG extraction.

Backends (``configs/models.yaml: llm``):
- ``gemini``: google-genai SDK, key in ``GEMINI_API_KEY`` (dev, free tier)
- ``openai``: openai SDK, key in ``OPENAI_API_KEY``
- ``anthropic``: anthropic SDK, key in ``ANTHROPIC_API_KEY``
- ``ollama``: local models through Ollama's OpenAI-compatible endpoint (``OLLAMA_BASE_URL``)

Every LLM call in the project goes through :func:`get_llm_client`, so the disk cache and the
:class:`~vimath_rag.eval.tracking.CostTracker` budget cap see it. Requires the ``llm`` extra;
import the SDKs lazily inside the client classes.
"""

import base64
import hashlib
import json
import mimetypes
import os
import time
from collections.abc import Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Literal, Protocol

from vimath_rag.config import load_env, resolve_path
from vimath_rag.eval.tracking import CostTracker

# Rough upper bounds used only for the budget check before a call.
_CHARS_PER_TOKEN = 2
_TOKENS_PER_IMAGE = 3000

Role = Literal["system", "user", "assistant"]
Backend = Literal["gemini", "openai", "anthropic", "ollama"]


@dataclass(frozen=True)
class Message:
    role: Role
    content: str
    images: tuple[Path, ...] = ()  # image files sent before the text (user messages)


@dataclass(frozen=True)
class LLMResponse:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    cached: bool = False


class LLMResponseError(RuntimeError):
    """The model returned no usable text (blocked, truncated, empty); ``reason`` says why."""

    def __init__(self, model: str, reason: str) -> None:
        super().__init__(f"{model}: no usable response (finish reason {reason})")
        self.reason = reason


class LLMUnavailableError(RuntimeError):
    """The API refused or failed the request after retries (quota, overload, network)."""


class LLMClient(Protocol):
    backend: str
    model: str

    def generate(
        self, messages: Sequence[Message], *, temperature: float = 0.0, max_tokens: int = 1024
    ) -> LLMResponse: ...


def _message_key(message: Message) -> dict[str, Any]:
    digests = [hashlib.sha256(p.read_bytes()).hexdigest() for p in message.images]
    return {"role": message.role, "content": message.content, "images": digests}


def cache_key(backend: str, model: str, messages: Sequence[Message], **params: Any) -> str:
    """Stable SHA-256 key of a request (images by content, not path), used by the disk cache."""
    payload = {
        "backend": backend,
        "model": model,
        "messages": [_message_key(m) for m in messages],
        "params": params,
    }
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class GeminiClient:
    """google-genai client with image input. Output tokens include thinking tokens, as billed."""

    backend = "gemini"

    def __init__(
        self,
        model: str,
        api_key_env: str = "GEMINI_API_KEY",
        *,
        thinking_level: str | None = None,
        timeout_s: float = 180,
    ) -> None:
        self.model = model
        self.api_key_env = api_key_env
        self.thinking_level = thinking_level
        self.timeout_s = timeout_s
        self._client: Any = None

    def _get_client(self) -> Any:
        if self._client is None:
            from google import genai
            from google.genai import types

            key = os.environ.get(self.api_key_env, "").strip()
            if not key:
                raise RuntimeError(f"{self.api_key_env} is not set (see .env.example)")
            retry = types.HttpRetryOptions(
                attempts=5, initial_delay=5, max_delay=60, http_status_codes=[429, 500, 502, 503]
            )
            self._client = genai.Client(
                api_key=key,
                http_options=types.HttpOptions(
                    timeout=int(self.timeout_s * 1000), retry_options=retry
                ),
            )
        return self._client

    def generate(
        self, messages: Sequence[Message], *, temperature: float = 0.0, max_tokens: int = 1024
    ) -> LLMResponse:
        import httpx2
        from google.genai import errors, types

        system = "\n\n".join(m.content for m in messages if m.role == "system")
        contents = [
            types.Content(
                role="model" if m.role == "assistant" else "user",
                parts=[
                    *(
                        types.Part.from_bytes(
                            data=p.read_bytes(),
                            mime_type=mimetypes.guess_type(p.name)[0] or "image/png",
                        )
                        for p in m.images
                    ),
                    types.Part.from_text(text=m.content),
                ],
            )
            for m in messages
            if m.role != "system"
        ]
        config = types.GenerateContentConfig(
            system_instruction=system or None,
            temperature=temperature,
            max_output_tokens=max_tokens,
            thinking_config=types.ThinkingConfig(thinking_level=self.thinking_level)
            if self.thinking_level
            else None,
        )
        start = time.perf_counter()
        try:
            response = self._get_client().models.generate_content(
                model=self.model, contents=contents, config=config
            )
        except errors.APIError as exc:
            raise LLMUnavailableError(f"{exc.code} {exc.status}: {exc.message}") from exc
        except httpx2.HTTPError as exc:
            raise LLMUnavailableError(f"{type(exc).__name__}: {exc}") from exc
        latency_ms = (time.perf_counter() - start) * 1000.0
        candidate = response.candidates[0] if response.candidates else None
        reason = getattr(getattr(candidate, "finish_reason", None), "name", "NO_CANDIDATE")
        text = response.text or ""
        if reason != "STOP" or not text.strip():
            raise LLMResponseError(self.model, reason)
        usage = response.usage_metadata
        return LLMResponse(
            text=text,
            model=self.model,
            input_tokens=usage.prompt_token_count or 0,
            output_tokens=(usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0),
            latency_ms=latency_ms,
        )


class OpenAIClient:
    """openai client (Responses API) with image input. Output tokens include reasoning tokens.

    ``temperature`` is only sent when no ``reasoning_effort`` is set: reasoning models reject it.
    Requests use ``store=False``. TODO(M4): Ollama through ``base_url``.
    """

    backend = "openai"

    def __init__(
        self,
        model: str,
        api_key_env: str = "OPENAI_API_KEY",
        *,
        reasoning_effort: str | None = None,
        image_detail: str = "high",
        timeout_s: float = 180,
    ) -> None:
        self.model = model
        self.api_key_env = api_key_env
        self.reasoning_effort = reasoning_effort
        self.image_detail = image_detail
        self.timeout_s = timeout_s
        self._client: Any = None

    def _get_client(self) -> Any:
        if self._client is None:
            import openai

            key = os.environ.get(self.api_key_env, "").strip()
            if not key:
                raise RuntimeError(f"{self.api_key_env} is not set (see .env.example)")
            self._client = openai.OpenAI(api_key=key, timeout=self.timeout_s, max_retries=4)
        return self._client

    def _content(self, message: Message) -> list[dict[str, str]]:
        kind = "output_text" if message.role == "assistant" else "input_text"
        parts = []
        for path in message.images:
            mime = mimetypes.guess_type(path.name)[0] or "image/png"
            data = base64.b64encode(path.read_bytes()).decode("ascii")
            url = f"data:{mime};base64,{data}"
            parts.append({"type": "input_image", "image_url": url, "detail": self.image_detail})
        return [*parts, {"type": kind, "text": message.content}]

    def generate(
        self, messages: Sequence[Message], *, temperature: float = 0.0, max_tokens: int = 1024
    ) -> LLMResponse:
        import openai

        params: dict[str, Any] = {
            "model": self.model,
            "input": [{"role": m.role, "content": self._content(m)} for m in messages],
            "max_output_tokens": max_tokens,
            "store": False,
        }
        if self.reasoning_effort:
            params["reasoning"] = {"effort": self.reasoning_effort}
        else:
            params["temperature"] = temperature
        start = time.perf_counter()
        try:
            response = self._get_client().responses.create(**params)
        except openai.APIError as exc:
            raise LLMUnavailableError(f"{type(exc).__name__}: {exc}") from exc
        latency_ms = (time.perf_counter() - start) * 1000.0
        text = response.output_text or ""
        if response.status != "completed" or not text.strip():
            details = getattr(response.incomplete_details, "reason", None)
            raise LLMResponseError(self.model, details or response.status or "empty")
        return LLMResponse(
            text=text,
            model=self.model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            latency_ms=latency_ms,
        )


class AnthropicClient:
    """anthropic client. TODO(M4): system messages go in the ``system`` parameter, not in
    ``messages``; read token counts from ``usage``."""

    backend = "anthropic"

    def __init__(self, model: str, api_key_env: str = "ANTHROPIC_API_KEY") -> None:
        self.model = model
        self.api_key_env = api_key_env

    def generate(
        self, messages: Sequence[Message], *, temperature: float = 0.0, max_tokens: int = 1024
    ) -> LLMResponse:
        raise NotImplementedError("TODO(M4): AnthropicClient.generate")


class CachedLLMClient:
    """Wraps a client with a JSON disk cache (``cache_dir=None`` disables it) and cost tracking.

    A cache hit returns the stored response with ``cached=True`` at no cost. On a miss the budget
    is checked with an upper-bound estimate before the call, and the real usage recorded after it.
    """

    def __init__(
        self,
        inner: LLMClient,
        cache_dir: Path | None,
        tracker: CostTracker | None = None,
        *,
        key_params: Mapping[str, Any] | None = None,
        free_tier: bool = False,
    ) -> None:
        self.inner = inner
        self.cache_dir = cache_dir
        self.tracker = tracker
        self.key_params = dict(key_params or {})
        self.free_tier = free_tier
        self.backend = inner.backend
        self.model = inner.model

    def generate(
        self, messages: Sequence[Message], *, temperature: float = 0.0, max_tokens: int = 1024
    ) -> LLMResponse:
        path: Path | None = None
        if self.cache_dir is not None:
            key = cache_key(
                self.backend,
                self.model,
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                **self.key_params,
            )
            path = self.cache_dir / f"{key}.json"
            if path.exists():
                stored = LLMResponse(**json.loads(path.read_text(encoding="utf-8")))
                return replace(stored, cached=True)
        budget: AbstractContextManager[None] = nullcontext()
        if self.tracker is not None and not self.free_tier:
            chars = sum(len(m.content) for m in messages)
            images = sum(len(m.images) for m in messages)
            input_tokens = chars // _CHARS_PER_TOKEN + images * _TOKENS_PER_IMAGE
            estimate = self.tracker.estimate(self.model, input_tokens, max_tokens)
            budget = self.tracker.reserve(estimate)
        with budget:
            response = self.inner.generate(messages, temperature=temperature, max_tokens=max_tokens)
            if self.tracker is not None:
                self.tracker.record(
                    self.model, response.input_tokens, response.output_tokens, free=self.free_tier
                )
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(asdict(response), ensure_ascii=False), encoding="utf-8")
        return response


def get_llm_client(
    role: str,
    models_cfg: Mapping[str, Any],
    *,
    tracker: CostTracker | None = None,
) -> LLMClient:
    """Build the cached, cost-tracked client for ``models_cfg["llm"][role]``.

    TODO(M4): anthropic and ollama backends.
    """
    spec = models_cfg["llm"][role]
    if "TBD" in (spec["backend"], spec["model"]):
        raise ValueError(f"llm role {role!r} is still TBD in configs/models.yaml")
    load_env()
    inner: LLMClient
    if spec["backend"] == "gemini":
        params = {"thinking_level": spec.get("thinking_level")}
        inner = GeminiClient(spec["model"], spec["api_key_env"], **params)
    elif spec["backend"] == "openai":
        params = {
            "reasoning_effort": spec.get("reasoning_effort"),
            "image_detail": spec.get("image_detail", "high"),
        }
        inner = OpenAIClient(spec["model"], spec["api_key_env"], **params)
    else:
        raise NotImplementedError(f"TODO(M4): backend {spec['backend']!r}")
    cache = models_cfg["cache"]
    cache_dir = resolve_path(cache["dir"]) if cache["enabled"] else None
    return CachedLLMClient(
        inner,
        cache_dir,
        tracker,
        key_params=params,
        free_tier=spec.get("free_tier", False),
    )
