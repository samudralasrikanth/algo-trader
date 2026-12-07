from datetime import datetime, timedelta, timezone

from event_agent.arena.day_trader_flow import evaluate_day_trader_flow
from event_agent.arena.models import ProposedTrade, RiskEvaluation


def _proposal() -> ProposedTrade:
    return ProposedTrade.create_simple(
        agent_id="ALPHA",
        symbol="LT.NS",
        action="BUY",
        quantity=10,
        entry_price=3500.0,
        stop_loss=3430.0,
        target=3640.0,
    )


def _clock() -> dict:
    return {"can_accept_orders": True, "current_phase": "INTRADAY"}


def test_day_trader_flow_is_ready_with_fresh_live_quote(monkeypatch):
    monkeypatch.delenv("NIFTY_REQUIRE_REPLAY", raising=False)
    now = datetime.now(timezone.utc)
    result = evaluate_day_trader_flow(
        proposal=_proposal(),
        stock_data={
            "base_price": 3500.0,
            "execution_price_source": "LIVE_QUOTE",
            "base_price_timestamp": now.isoformat(),
            "max_price_age_seconds": 300,
        },
        evaluation=RiskEvaluation(is_approved=True, adjusted_quantity=10),
        market_clock=_clock(),
        now=now,
    )

    assert result.status == "READY"
    assert result.is_executable is True
    assert {stage.name: stage.status for stage in result.stages}["TIME_MACHINE"] == "SKIPPED"


def test_day_trader_flow_blocks_stale_or_non_live_quote():
    now = datetime.now(timezone.utc)
    result = evaluate_day_trader_flow(
        proposal=_proposal(),
        stock_data={
            "base_price": 3500.0,
            "price_source": "LOCKED_FORECAST",
            "base_price_timestamp": (now - timedelta(minutes=10)).isoformat(),
        },
        evaluation=RiskEvaluation(is_approved=True, adjusted_quantity=10),
        market_clock=_clock(),
        now=now,
    )

    assert result.status == "BLOCKED"
    entry = next(stage for stage in result.stages if stage.name == "ENTRY")
    assert entry.status == "BLOCK"


def test_day_trader_flow_can_require_verified_replay(monkeypatch):
    monkeypatch.setenv("NIFTY_REQUIRE_REPLAY", "1")
    result = evaluate_day_trader_flow(
        proposal=_proposal(),
        stock_data={"base_price": 3500.0, "execution_price_source": "LIVE_QUOTE"},
        evaluation=RiskEvaluation(is_approved=True, adjusted_quantity=10),
        market_clock=_clock(),
    )

    assert result.status == "BLOCKED"
    replay = next(stage for stage in result.stages if stage.name == "TIME_MACHINE")
    assert replay.status == "BLOCK"
