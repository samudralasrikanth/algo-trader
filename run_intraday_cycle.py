#!/usr/bin/env python3
"""Run one guarded paper-trading decision cycle during NSE market hours.

This is the execution entry point used by the five-minute cloud trigger.  It
never uses ``force_execute``: outside 09:15–15:30 IST the market clock blocks
the cycle instead of creating an off-hours fill.
"""

import argparse
import copy
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from event_agent.arena.market_clock import MarketClock
from event_agent.arena.orchestrator import ArenaOrchestrator
from event_agent.engine.live_market_feed import fetch_live_quotes
from event_agent.storage.ledger import get_active_night_predictions, log_job_execution


_CYCLE_DETAIL_MARKER = "NEXUS_INTRADAY_CYCLE_JSON="


def _target_date(now: datetime) -> str:
    return MarketClock.get_ist_time(now).strftime("%Y-%m-%d")


def _log_cycle(result: Dict[str, Any], started_at: datetime) -> None:
    """Persist a compact, real-cycle summary for the dashboard and audit log."""
    decisions = list(result.get("decisions") or [])
    actionable = [d for d in decisions if str(d.get("action", "")).upper() not in ("NO_TRADE", "HOLD")]
    primary = (actionable or decisions[:1])[:1]
    primary = primary[0] if primary else None
    counts: Dict[str, int] = {}
    for decision in decisions:
        action = str(decision.get("action") or "UNKNOWN").upper()
        counts[action] = counts.get(action, 0) + 1

    all_flows = list(result.get("day_trader_flow") or [])
    primary_flow = next((flow for flow in all_flows if primary and
                         flow.get("agent_id") == primary.get("agent_id") and
                         flow.get("symbol") == primary.get("symbol")), None)

    def compact_decision(decision: Dict[str, Any]) -> Dict[str, Any]:
        keep = (
            "agent_id", "symbol", "action", "instrument_type", "confidence",
            "risk_approved", "rejections", "reason", "entry_price", "stop_loss",
            "target", "quantity", "day_trader_flow_status",
        )
        return {key: decision.get(key) for key in keep if decision.get(key) is not None}

    detail = {
        "status": result.get("status", "UNKNOWN"),
        "execution_status": result.get("execution_status", "UNKNOWN"),
        "market_date": result.get("market_date"),
        "triggered_at": result.get("triggered_at") or started_at.isoformat(),
        "market_clock": result.get("market_clock") or {},
        "forecast_count": int(result.get("forecast_count") or 0),
        "decision_count": len(decisions),
        "decision_counts": counts,
        "primary_decision": compact_decision(primary) if primary else None,
        "day_trader_flow": primary_flow,
        "executed_trades_count": int(result.get("executed_trades_count") or 0),
        "executed_trades": list(result.get("executed_trades") or [])[:10],
        "execution_failures": list(result.get("execution_failures") or [])[:5],
        "reason": result.get("reason"),
    }
    short_summary = (
        f"Guarded intraday paper cycle: {detail['executed_trades_count']} fills; "
        f"{len(decisions)} decisions evaluated; status={detail['execution_status']}; "
        f"failures={len(detail['execution_failures'])}."
    )
    marker = _CYCLE_DETAIL_MARKER + json.dumps(detail, separators=(",", ":"), default=str)
    log_job_execution(
        job_type="INTRADAY_ARENA_CYCLE",
        started_at=started_at.isoformat(),
        completed_at=datetime.now(timezone.utc).isoformat(),
        status="SUCCESS" if result.get("status") == "SUCCESS" else str(result.get("status", "FAILED")),
        target_date=str(result.get("market_date") or _target_date(started_at)),
        records_stored=detail["executed_trades_count"],
        log_summary=f"{short_summary}\n{marker}",
    )


def _refresh_locked_predictions(predictions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Use current quotes for execution while retaining the locked forecast edge."""
    result = [copy.deepcopy(p) for p in predictions]
    symbols = [p.get("symbol") for p in result if p.get("symbol")]
    # The credit-spread agent trades the index, which is not one of the 50
    # constituent rows.  Its spot must be fetched explicitly; a hard-coded
    # fallback would create a synthetic derivative entry.
    if "^NSEI" not in symbols and "NIFTY50" not in symbols:
        symbols.append("^NSEI")
    quotes = fetch_live_quotes(symbols)
    quote_timestamp = datetime.now(timezone.utc).isoformat()
    for pred in result:
        quote = quotes.get(pred.get("symbol"))
        if not quote or quote.get("price", 0) <= 0:
            pred["execution_price_source"] = "NO_LIVE_QUOTE"
            pred["quote_unavailable"] = True
            continue
        price = float(quote["price"])
        pred["execution_price_source"] = "LIVE_QUOTE"
        pred["base_price_timestamp"] = quote.get("timestamp", quote_timestamp)
        pred["max_price_age_seconds"] = 300.0
        pred["quote_unavailable"] = False
        expected = float(pred.get("expected_1d_pct", pred.get("predicted_1d_pct", 0.0)) or 0.0)
        direction = str(pred.get("direction", "NEUTRAL")).upper()
        move = abs(expected)
        pred["base_price"] = price
        if direction in ("BEARISH", "SELL") or expected < 0:
            pred["target_price"] = round(price * (1.0 - move / 100.0), 2)
            pred["stop_loss"] = round(price * (1.0 + max(move * 0.5, 0.5) / 100.0), 2)
        elif direction in ("BULLISH", "BUY") or expected > 0:
            pred["target_price"] = round(price * (1.0 + move / 100.0), 2)
            pred["stop_loss"] = round(price * (1.0 - max(move * 0.5, 0.5) / 100.0), 2)

    index_quote = quotes.get("^NSEI") or quotes.get("NIFTY50")
    if index_quote and float(index_quote.get("price", 0.0) or 0.0) > 0 and not any(
        p.get("symbol") in ("^NSEI", "NIFTY50") for p in result
    ):
        result.append({
            "symbol": "^NSEI",
            "name": "NIFTY 50",
            "sector": "Index",
            "base_price": float(index_quote["price"]),
            "execution_price_source": "LIVE_QUOTE",
            "base_price_timestamp": index_quote.get("timestamp", quote_timestamp),
            "max_price_age_seconds": 300.0,
            "predicted_1d_pct": 0.0,
            "direction": "NEUTRAL",
            "action": "NO_TRADE",
            "conviction": 50.0,
            "active_catalysts": [],
        })
    return result


def run_cycle(simulated_time: Optional[datetime] = None) -> Dict[str, Any]:
    now = simulated_time or datetime.now(timezone.utc)
    clock = MarketClock.get_status(now)
    if not MarketClock.is_market_open(now):
        result = {
            "status": "SKIPPED_OUTSIDE_MARKET_HOURS",
            "execution_status": "MARKET_CLOSED",
            "market_clock": clock,
            "executed_trades_count": 0,
        }
        result["market_date"] = _target_date(now)
        result["triggered_at"] = now.isoformat()
        _log_cycle(result, now)
        return result

    trade_date = _target_date(now)
    predictions = get_active_night_predictions(target_trade_date=trade_date)
    if not predictions:
        result = {
            "status": "SKIPPED_NO_LOCKED_FORECAST",
            "execution_status": "NO_LOCKED_FORECAST",
            "market_date": trade_date,
            "market_clock": clock,
            "executed_trades_count": 0,
            "reason": f"No locked night predictions found for {trade_date}.",
        }
        result["triggered_at"] = now.isoformat()
        _log_cycle(result, now)
        return result

    orchestrator = ArenaOrchestrator()
    result = orchestrator.run_cycle(
        market_date=trade_date,
        predictions=_refresh_locked_predictions(predictions),
        simulated_time=now,
        force_execute=False,
        execute_trades=True,
    )
    result["status"] = "SUCCESS"
    result["execution_status"] = "FILLED" if result.get("executed_trades_count", 0) > 0 else "NO_EXECUTIONS"
    result["triggered_at"] = now.isoformat()
    result["forecast_count"] = len(predictions)
    _log_cycle(result, now)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--at", dest="simulated_time", help="UTC ISO timestamp for deterministic tests")
    args = parser.parse_args()
    simulated = datetime.fromisoformat(args.simulated_time.replace("Z", "+00:00")) if args.simulated_time else None
    result = run_cycle(simulated)
    print(json.dumps({
        "status": result.get("status"),
        "market_date": result.get("market_date"),
        "market_clock": result.get("market_clock"),
        "executed_trades_count": result.get("executed_trades_count", 0),
        "executed_trades": result.get("executed_trades", []),
        "execution_status": result.get("execution_status"),
        "execution_failures": result.get("execution_failures", []),
        "reason": result.get("reason"),
    }, indent=2, default=str))


if __name__ == "__main__":
    main()
