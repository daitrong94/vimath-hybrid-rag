"""Latency, token and cost tracking with a hard budget cap (total API budget <= 10 USD).

Prices come from ``configs/models.yaml: prices_usd_per_mtok`` and must be copied from the
providers' pricing pages before paid runs; unknown models are refused rather than priced at 0.
Calls of a role marked ``free_tier: true`` cost 0 but are still logged with their list price.
"""

import json
import threading
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

from vimath_rag.config import resolve_path


class BudgetExceededError(RuntimeError):
    """Raised before an LLM call would push spending over the configured cap."""


@dataclass(frozen=True)
class Price:
    """USD per million tokens."""

    input_per_mtok: float
    output_per_mtok: float


@dataclass
class CostTracker:
    """Accumulates LLM spending and enforces ``budget_usd`` (``configs/eval.yaml: budget``).

    ``ledger_path`` is an append-only JSONL file shared across runs (git-ignored, ``.cache/``),
    so the total cap holds over the whole project, not just one run. ``spent_usd`` starts at the
    ledger total; ``run_usd`` counts this tracker's own calls.
    """

    prices: Mapping[str, Price]
    budget_usd: float | None = None
    run_budget_usd: float | None = None
    ledger_path: Path | None = None
    spent_usd: float = 0.0
    run_usd: float = 0.0
    calls: int = 0
    reserved_usd: float = 0.0  # upper-bound cost of the calls in flight
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.ledger_path is not None and self.ledger_path.exists():
            with self.ledger_path.open(encoding="utf-8") as f:
                self.spent_usd += sum(json.loads(line)["cost_usd"] for line in f if line.strip())

    @classmethod
    def from_config(cls, models_cfg: Mapping[str, Any], eval_cfg: Mapping[str, Any]) -> Self:
        """Build from ``models.yaml`` (prices) and ``eval.yaml`` (budget, ledger path)."""
        prices = {
            model: Price(input_per_mtok=p["input"], output_per_mtok=p["output"])
            for model, p in (models_cfg.get("prices_usd_per_mtok") or {}).items()
        }
        budget = eval_cfg["budget"]
        return cls(
            prices=prices,
            budget_usd=budget["max_usd_total"],
            run_budget_usd=budget["max_usd_per_run"],
            ledger_path=resolve_path(budget["ledger"]),
        )

    def estimate(self, model: str, input_tokens: int, output_tokens: int) -> float:
        """Cost in USD; ``KeyError`` for models missing from ``prices``."""
        if model not in self.prices:
            raise KeyError(f"no price for {model!r} in configs/models.yaml: prices_usd_per_mtok")
        price = self.prices[model]
        return (
            input_tokens * price.input_per_mtok + output_tokens * price.output_per_mtok
        ) / 1_000_000

    def check(self, estimated_usd: float) -> None:
        """Raise :class:`BudgetExceededError` if the next call could exceed a cap, counting the
        calls in flight."""
        estimated_usd += self.reserved_usd
        for label, spent, cap in (
            ("total", self.spent_usd, self.budget_usd),
            ("per-run", self.run_usd, self.run_budget_usd),
        ):
            if cap is not None and spent + estimated_usd > cap:
                raise BudgetExceededError(
                    f"{label} budget: spent {spent:.4f} + next call up to {estimated_usd:.4f} "
                    f"> {cap:.2f} USD"
                )

    @contextmanager
    def reserve(self, estimated_usd: float) -> Iterator[None]:
        """Check the budget and hold ``estimated_usd`` while a call is in flight, so that
        concurrent calls cannot exceed a cap together."""
        with self._lock:
            self.check(estimated_usd)
            self.reserved_usd += estimated_usd
        try:
            yield
        finally:
            with self._lock:
                self.reserved_usd -= estimated_usd

    def record(
        self, model: str, input_tokens: int, output_tokens: int, *, free: bool = False
    ) -> float:
        """Add one call and return its cost (0 when ``free``; the list price is logged anyway)."""
        list_price = self.estimate(model, input_tokens, output_tokens)
        cost = 0.0 if free else list_price
        with self._lock:
            self.spent_usd += cost
            self.run_usd += cost
            self.calls += 1
            if self.ledger_path is not None:
                self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
                entry = {
                    "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "model": model,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "cost_usd": cost,
                    "list_price_usd": list_price,
                }
                with self.ledger_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(entry) + "\n")
        return cost


@contextmanager
def timer(store: dict[str, float], key: str) -> Iterator[None]:
    """Measure the wall-clock milliseconds of a ``with`` block into ``store[key]``."""
    start = time.perf_counter()
    try:
        yield
    finally:
        store[key] = (time.perf_counter() - start) * 1000.0
