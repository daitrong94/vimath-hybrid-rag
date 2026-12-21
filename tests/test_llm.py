"""Tests for the LLM cache, cost tracking and budget cap (no network)."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from vimath_rag.eval.tracking import BudgetExceededError, CostTracker, Price
from vimath_rag.generation.llm import (
    CachedLLMClient,
    GeminiClient,
    LLMResponse,
    LLMResponseError,
    LLMUnavailableError,
    Message,
    OpenAIClient,
    cache_key,
)
from vimath_rag.ingest.vlm_ocr import ocr_page, strip_code_fence

PRICES = {"m": Price(input_per_mtok=1.0, output_per_mtok=10.0)}


class FakeClient:
    backend = "fake"
    model = "m"

    def __init__(self, text: str = "ok") -> None:
        self.calls = 0
        self.text = text

    def generate(self, messages, *, temperature=0.0, max_tokens=1024) -> LLMResponse:
        self.calls += 1
        return LLMResponse(self.text, "m", input_tokens=1000, output_tokens=100, latency_ms=1.0)


def test_cost_estimate_and_unknown_model() -> None:
    tracker = CostTracker(PRICES)
    assert tracker.estimate("m", 1_000_000, 100_000) == pytest.approx(2.0)
    with pytest.raises(KeyError, match="no price"):
        tracker.estimate("other", 1, 1)


def test_ledger_total_carries_over_to_new_tracker(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.jsonl"
    first = CostTracker(PRICES, budget_usd=1.0, ledger_path=ledger)
    first.record("m", 500_000, 0)
    second = CostTracker(PRICES, budget_usd=1.0, ledger_path=ledger)
    assert second.spent_usd == pytest.approx(0.5)
    assert second.run_usd == 0.0
    second.check(0.5)
    with pytest.raises(BudgetExceededError, match="total"):
        second.check(0.51)


def test_cache_hit_skips_call_and_cost(tmp_path: Path) -> None:
    inner, tracker = FakeClient(), CostTracker(PRICES)
    client = CachedLLMClient(inner, tmp_path, tracker)
    first = client.generate([Message("user", "xin chào")])
    again = client.generate([Message("user", "xin chào")])
    assert (first.cached, again.cached) == (False, True)
    assert inner.calls == 1
    assert tracker.calls == 1


def test_budget_blocks_before_calling(tmp_path: Path) -> None:
    inner = FakeClient()
    client = CachedLLMClient(inner, tmp_path, CostTracker(PRICES, budget_usd=0.001))
    with pytest.raises(BudgetExceededError):
        client.generate([Message("user", "hi")], max_tokens=1000)
    assert inner.calls == 0


def test_cache_key_depends_on_image_content(tmp_path: Path) -> None:
    a, b, c = tmp_path / "a.png", tmp_path / "b.png", tmp_path / "c.png"
    a.write_bytes(b"1")
    b.write_bytes(b"1")
    c.write_bytes(b"2")
    keys = [cache_key("x", "m", [Message("user", "t", images=(p,))]) for p in (a, b, c)]
    assert keys[0] == keys[1] != keys[2]


def test_ocr_page_strips_wrapping_fence(tmp_path: Path) -> None:
    image = tmp_path / "p.png"
    image.write_bytes(b"1")
    client = FakeClient("```markdown\n# BÀI 8\n```")
    assert ocr_page(image, client, max_tokens=10).text == "# BÀI 8"
    assert strip_code_fence("text\n```\ncode\n```\nmore") == "text\n```\ncode\n```\nmore"


def test_cached_file_is_valid_json(tmp_path: Path) -> None:
    CachedLLMClient(FakeClient("số"), tmp_path).generate([Message("user", "q")])
    (path,) = tmp_path.glob("*.json")
    assert json.loads(path.read_text(encoding="utf-8"))["text"] == "số"


def test_free_tier_call_is_logged_but_costs_nothing(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.jsonl"
    tracker = CostTracker(PRICES, budget_usd=0.0, ledger_path=ledger)
    client = CachedLLMClient(FakeClient(), None, tracker, free_tier=True)
    client.generate([Message("user", "hi")])
    entry = json.loads(ledger.read_text(encoding="utf-8"))
    assert entry["cost_usd"] == 0.0
    assert entry["list_price_usd"] > 0.0


def test_gemini_client_wraps_network_and_api_errors() -> None:
    errors = pytest.importorskip("google.genai.errors")
    httpx2 = pytest.importorskip("httpx2")

    class Failing:
        def __init__(self, exc: Exception) -> None:
            self.models = self
            self.exc = exc

        def generate_content(self, **_: object) -> None:
            raise self.exc

    quota = errors.ClientError(429, {"error": {"message": "quota", "status": "EXHAUSTED"}})
    for exc in (httpx2.ConnectError("offline"), httpx2.ReadTimeout("slow"), quota):
        client = GeminiClient("m")
        client._client = Failing(exc)
        with pytest.raises(LLMUnavailableError):
            client.generate([Message("user", "hi")])


class FakeResponses:
    """Stands in for ``openai.OpenAI().responses``."""

    def __init__(self, status: str = "completed") -> None:
        self.responses = self
        self.status = status
        self.params: dict = {}

    def create(self, **params: object) -> SimpleNamespace:
        self.params = params
        return SimpleNamespace(
            output_text="ok",
            status=self.status,
            incomplete_details=SimpleNamespace(reason="max_output_tokens"),
            usage=SimpleNamespace(input_tokens=7, output_tokens=3),
        )


def test_openai_client_request_and_errors(tmp_path: Path) -> None:
    pytest.importorskip("openai")
    image = tmp_path / "p.png"
    image.write_bytes(b"1")
    client = OpenAIClient("m", reasoning_effort="low", image_detail="original")
    client._client = FakeResponses()
    response = client.generate([Message("user", "hi", images=(image,))])
    assert (response.text, response.input_tokens, response.output_tokens) == ("ok", 7, 3)
    params = client._client.params
    assert params["store"] is False
    assert "temperature" not in params
    assert params["input"][0]["content"][0]["detail"] == "original"

    client._client = FakeResponses(status="incomplete")
    with pytest.raises(LLMResponseError, match="max_output_tokens"):
        client.generate([Message("user", "hi")])


def test_calls_in_flight_count_against_the_budget() -> None:
    tracker = CostTracker(PRICES, budget_usd=1.0)
    with tracker.reserve(0.6), pytest.raises(BudgetExceededError), tracker.reserve(0.6):
        pass
    with tracker.reserve(0.6):  # released after the block above
        pass
