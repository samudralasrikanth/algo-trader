"""Read-only market fact extraction & validation from NEXUS exported data."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class BenchmarkFact:
    name: str
    price: float
    change: float
    change_pct: float
    market_state: str
    source: str


@dataclass
class ValidatedMarketFacts:
    snapshot_id: str
    generated_at: str
    market_date: str
    nifty: BenchmarkFact
    banknifty: Optional[BenchmarkFact]
    india_vix: Optional[BenchmarkFact]
    sp500: Optional[BenchmarkFact]
    composite_regime: str
    regime_confidence: float
    regime_dimensions: Dict[str, str]
    upcoming_macro: List[Dict[str, Any]]
    top_headlines: List[str]
    net_pnl_summary: Optional[Dict[str, Any]]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _parse_benchmark(raw: Optional[Dict[str, Any]], fallback_name: str) -> Optional[BenchmarkFact]:
    if not isinstance(raw, dict):
        return None
    price = raw.get("price")
    change = raw.get("change", 0.0)
    change_pct = raw.get("change_pct", 0.0)
    if price is None or not isinstance(price, (int, float)) or not math.isfinite(float(price)):
        return None
    return BenchmarkFact(
        name=str(raw.get("asset") or fallback_name),
        price=round(float(price), 2),
        change=round(float(change or 0.0), 2),
        change_pct=round(float(change_pct or 0.0), 2),
        market_state=str(raw.get("market_state") or "UNKNOWN"),
        source=str(raw.get("source") or "NEXUS"),
    )


def extract_facts_from_data_json(data_json_path: Path) -> ValidatedMarketFacts:
    """Read web_app/data.json read-only and extract validated facts for video scripting."""
    raw = json.loads(Path(data_json_path).read_text(encoding="utf-8"))

    benchmarks = raw.get("indian_closing_benchmarks") or {}
    intl = raw.get("international_markets") or {}

    nifty = _parse_benchmark(benchmarks.get("NIFTY 50"), "NIFTY 50")
    if nifty is None:
        raise ValueError("Validated fact check failed: NIFTY 50 benchmark missing or non-finite.")

    banknifty = _parse_benchmark(
        benchmarks.get("NIFTY BANK") or benchmarks.get("BANK NIFTY"),
        "BANK NIFTY",
    )
    india_vix = _parse_benchmark(benchmarks.get("INDIA VIX"), "INDIA VIX")
    sp500 = _parse_benchmark(intl.get("S&P 500"), "S&P 500")

    regime = raw.get("regime") or {}
    generated_at = str(raw.get("generated_at") or "")
    market_date = generated_at[:10] if len(generated_at) >= 10 else str(raw.get("next_trading_day") or "")

    macro_raw = raw.get("macro_events") or {}
    upcoming_macro: List[Dict[str, Any]] = []
    if isinstance(macro_raw, dict):
        for item in (macro_raw.get("upcoming") or [])[:3]:
            if isinstance(item, dict):
                upcoming_macro.append(
                    {
                        "event": str(item.get("event") or item.get("title") or "Macro Event"),
                        "date": str(item.get("date") or ""),
                        "impact": str(item.get("impact") or "MEDIUM"),
                    }
                )

    headlines: List[str] = []
    for news in (raw.get("news_intelligence") or [])[:5]:
        if isinstance(news, dict):
            title = str(news.get("title") or news.get("headline") or "").strip()
            if title:
                headlines.append(title)

    dvr = raw.get("daily_video_report")
    net_pnl_summary = None
    if isinstance(dvr, dict) and dvr.get("total_trades") is not None:
        net_pnl_summary = {
            "report_date": dvr.get("report_date"),
            "total_trades": dvr.get("total_trades"),
            "win_rate": dvr.get("win_rate"),
            "net_pnl": dvr.get("net_pnl"),
        }

    digest_src = json.dumps(
        {
            "generated_at": generated_at,
            "nifty": asdict(nifty),
            "regime": regime.get("composite_regime"),
        },
        sort_keys=True,
    )
    snapshot_id = f"FACT-{hashlib.sha256(digest_src.encode()).hexdigest()[:12]}"

    return ValidatedMarketFacts(
        snapshot_id=snapshot_id,
        generated_at=generated_at,
        market_date=market_date,
        nifty=nifty,
        banknifty=banknifty,
        india_vix=india_vix,
        sp500=sp500,
        composite_regime=str(regime.get("composite_regime") or "NEUTRAL"),
        regime_confidence=float(regime.get("confidence") or 0.0),
        regime_dimensions={str(k): str(v) for k, v in (regime.get("dimensions") or {}).items()},
        upcoming_macro=upcoming_macro,
        top_headlines=headlines,
        net_pnl_summary=net_pnl_summary,
    )


def validate_facts(facts: ValidatedMarketFacts) -> Tuple[bool, List[str]]:
    """Fact Validation Engine gate before any script is generated."""
    errors: List[str] = []
    if facts.nifty.price <= 0:
        errors.append("NIFTY 50 price must be positive.")
    if abs(facts.nifty.change_pct) > 25.0:
        errors.append(f"Suspicious NIFTY change_pct={facts.nifty.change_pct}% exceeds sanity bound.")
    if facts.india_vix is not None and (facts.india_vix.price <= 0 or facts.india_vix.price > 120):
        errors.append(f"INDIA VIX out of bounds: {facts.india_vix.price}")
    if not facts.market_date:
        errors.append("Market date missing from snapshot.")
    return (len(errors) == 0, errors)
