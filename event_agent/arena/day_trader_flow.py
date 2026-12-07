"""Auditable day-trader handoff for the NIFTY paper arena.

This is the NIFTY/PAPER adaptation of the staged workflow used by the linked
day-trader skill.  It deliberately does not place orders.  It makes the
handoffs explicit before the existing institutional risk gate and paper broker:

    setup -> entry -> exit plan -> time-machine -> budget -> risk -> broker

The time-machine stage is informational until a verified intraday candle set is
available.  Missing candle history must never be replaced with fabricated
odds, and can be made a hard gate with NIFTY_REQUIRE_REPLAY=1.
"""

import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .models import InstrumentType, ProposedTrade, RiskEvaluation, TradeAction, TradeDirection


@dataclass
class FlowStage:
    name: str
    status: str
    reason: str
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "reason": self.reason,
            "details": self.details,
        }


@dataclass
class DayTraderFlowResult:
    symbol: str
    agent_id: str
    status: str
    stages: List[FlowStage]
    generated_at: str

    @property
    def is_executable(self) -> bool:
        return self.status == "READY"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "agent_id": self.agent_id,
            "status": self.status,
            "generated_at": self.generated_at,
            "stages": [stage.to_dict() for stage in self.stages],
        }


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def evaluate_day_trader_flow(
    proposal: ProposedTrade,
    stock_data: Optional[Dict[str, Any]],
    evaluation: RiskEvaluation,
    market_clock: Dict[str, Any],
    now: Optional[datetime] = None,
) -> DayTraderFlowResult:
    """Evaluate the staged handoff without changing the central risk decision."""
    now = now or _now_utc()
    data = stock_data or {}
    stages: List[FlowStage] = []

    if proposal.action in (TradeAction.NO_TRADE, TradeAction.HOLD):
        stages.append(FlowStage("SETUP", "SKIPPED", "Proposal is not an entry."))
        return DayTraderFlowResult(
            symbol=proposal.symbol,
            agent_id=proposal.agent_id,
            status="NOT_AN_ENTRY",
            stages=stages,
            generated_at=now.isoformat(),
        )

    stages.append(FlowStage(
        "SETUP",
        "PASS",
        "Actionable proposal received from the AI agent.",
        {"action": proposal.action.value, "instrument": proposal.instrument.instrument_type.value},
    ))

    source = data.get("execution_price_source") or data.get("price_source")
    if source and source != "LIVE_QUOTE":
        stages.append(FlowStage(
            "ENTRY",
            "BLOCK",
            "A fresh live quote is required; locked forecast prices are never execution prices.",
            {"execution_price_source": source},
        ))
    else:
        entry_details = {"price": round(float(data.get("base_price", proposal.entry_price)), 2)}
        timestamp = data.get("base_price_timestamp") or data.get("price_timestamp")
        if timestamp:
            try:
                quote_time = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
                if quote_time.tzinfo is None:
                    quote_time = quote_time.replace(tzinfo=timezone.utc)
                age = max(0.0, (now - quote_time.astimezone(timezone.utc)).total_seconds())
                entry_details["quote_age_seconds"] = round(age, 2)
                if age > float(data.get("max_price_age_seconds", 300.0)):
                    stages.append(FlowStage("ENTRY", "BLOCK", "Live quote is stale.", entry_details))
                else:
                    stages.append(FlowStage("ENTRY", "PASS", "Fresh live quote available.", entry_details))
            except (TypeError, ValueError):
                stages.append(FlowStage("ENTRY", "BLOCK", "Live quote timestamp is malformed.", entry_details))
        else:
            stages.append(FlowStage("ENTRY", "PASS", "Live quote available; timestamp not supplied by provider.", entry_details))

    if proposal.strategy:
        stop_amount = float(getattr(proposal.strategy, "stop_loss_amount", 0.0) or 0.0)
        target_amount = float(getattr(proposal.strategy, "target_profit_amount", 0.0) or 0.0)
        valid_exit = stop_amount > 0 and target_amount > 0
        details = {"stop_loss_amount": stop_amount, "target_profit_amount": target_amount}
        stages.append(FlowStage(
            "EXIT_PLAN",
            "PASS" if valid_exit else "BLOCK",
            "Strategy-level loss and profit exits are defined." if valid_exit else "Strategy exits are missing.",
            details,
        ))
    else:
        entry = float(proposal.entry_price or 0.0)
        stop = float(proposal.stop_loss or 0.0)
        target = float(proposal.target or 0.0)
        if proposal.direction == TradeDirection.BUY:
            valid_exit = 0 < stop < entry < target
        else:
            valid_exit = target < entry < stop
        stages.append(FlowStage(
            "EXIT_PLAN",
            "PASS" if valid_exit else "BLOCK",
            "Stop and target are valid for the trade direction." if valid_exit else "Stop/target are missing or on the wrong side of entry.",
            {"entry": entry, "stop": stop, "target": target},
        ))

    replay_required = os.getenv("NIFTY_REQUIRE_REPLAY", "0").lower() in ("1", "true", "yes")
    stages.append(FlowStage(
        "TIME_MACHINE",
        "BLOCK" if replay_required else "SKIPPED",
        "Verified 5-minute replay history is not attached to this cloud cycle." if replay_required else "Replay deferred until verified 5-minute candle history is available; no odds fabricated.",
        {"required": replay_required, "replay_status": "NOT_RUN_NO_CANDLE_HISTORY"},
    ))

    qty = int(evaluation.adjusted_quantity or 0)
    stages.append(FlowStage(
        "BUDGET",
        "PASS" if qty > 0 else "BLOCK",
        "Risk engine returned a positive executable quantity." if qty > 0 else "Risk sizing returned zero quantity.",
        {"adjusted_quantity": qty},
    ))
    stages.append(FlowStage(
        "RISK",
        "PASS" if evaluation.is_approved else "BLOCK",
        evaluation.rejection_reason or ("Central risk gate passed." if evaluation.is_approved else "Central risk gate blocked."),
        {"checks_passed": list(evaluation.checks_passed)},
    ))
    market_open = bool(market_clock.get("can_accept_orders"))
    stages.append(FlowStage(
        "BROKER",
        "PASS" if market_open else "BLOCK",
        "Paper broker may receive the approved order." if market_open else "Market clock does not accept new orders.",
        {"market_phase": market_clock.get("current_phase")},
    ))

    blocked = [stage for stage in stages if stage.status == "BLOCK"]
    return DayTraderFlowResult(
        symbol=proposal.symbol,
        agent_id=proposal.agent_id,
        status="BLOCKED" if blocked else "READY",
        stages=stages,
        generated_at=now.isoformat(),
    )
