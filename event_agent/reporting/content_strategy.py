# =============================================================================
# event_agent/reporting/content_strategy.py — Content Intelligence Engine
# =============================================================================
"""
Authoritative Content Intelligence & Adaptation Layer for NEXUS AI.

Transforms raw DailyReconciliationReport and DailyAIAnalysisResult into a
single unified DailyContentPackage contract for both:
1. A 60–75 second vertical YouTube Short ("What did NEXUS discover today?")
2. A high-CTR 16:9 automated YouTube thumbnail (1280x720)

Invariants:
- Absolute zero fabrication of trades, P&L, numbers, or agent decisions.
- Negative P&L or no-trade days MUST NEVER use positive-result language.
- Both video and thumbnail MUST share identical runtime data and content hash.
- Adaptively selects the strongest story theme based on actual market results.
"""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from .trade_reconciliation import DailyReconciliationReport
from .ai_analyst import DailyAIAnalysisResult

logger = logging.getLogger(__name__)


# -----------------------------------------------------------------------------
# 1. Content Contract Dataclass
# -----------------------------------------------------------------------------
@dataclass
class DailyContentPackage:
    report_date: str
    content_theme: str                  # Descriptive report topic; not a claim of causation
    content_score: float                # 0.0 - 100.0 priority score
    content_reason: str                 # Rational justification for selected theme

    # Storyboard Text Headlines (Vertical 1080x1920 Short)
    hook: str
    result_headline: str
    result_subheadline: str
    trade_headline: str
    trade_subheadline: str
    agent_headline: str
    agent_subheadline: str
    risk_headline: str
    risk_subheadline: str
    why_headline: str
    why_subheadline: str
    next_headline: str
    next_subheadline: str
    close_headline: str

    # Voiceover narration built from reconciled ledger facts only
    video_script: str

    # Thumbnail Contract (16:9, 1280x720)
    thumbnail_template: str             # 'RESULT' | 'SIGNAL' | 'AI' | 'RISK' | 'NO_TRADE' | 'MARKET'
    thumbnail_headline: str
    thumbnail_subheadline: Optional[str]
    thumbnail_accent_color: str         # Journal palette accent: violet, teal, coral, or marigold
    thumbnail_badge_text: str

    # Runtime Data Verification & Provenance
    net_pnl: float
    total_trades: int
    win_rate: float
    best_trade_symbol: Optional[str]
    best_trade_pnl: Optional[float]
    data_hash: str
    data_mode: str = "PAPER_RECONCILED"  # 'PAPER_RECONCILED' | 'TEST_FIXTURE' | 'SIMULATION'
    generated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# -----------------------------------------------------------------------------
# 2. Content Intelligence Engine
# -----------------------------------------------------------------------------
class ContentIntelligenceEngine:
    """
    Deterministic intelligence selector that analyzes runtime reconciliation
    and AI outputs to construct the DailyContentPackage.
    """

    @classmethod
    def select_content_theme(
        cls,
        rec: DailyReconciliationReport,
        ai: Optional[DailyAIAnalysisResult] = None,
    ) -> Tuple[str, float, str]:
        """
        Select a factual topic from reconciled records; do not infer causes or
        claim that a rejected trade saved money.
        """
        net_pnl = rec.net_pnl
        total_trades = rec.total_trades
        best_trade = rec.best_trade or {}
        best_trade_pnl = float(best_trade.get("net_pnl") or best_trade.get("gross_pnl") or 0.0)
        rejected_intents = int(rec.rejected_trades_count or 0)

        if rec.data_sufficiency == "INSUFFICIENT_EVIDENCE" or rec.trading_status == "DATA_UNAVAILABLE":
            return (
                "NO_TRADE_PRESERVATION", 40.0,
                "The report marks this session's execution evidence as insufficient or unavailable."
            )

        # A reported individual result is a topic, not a claim about why it occurred.
        if best_trade_pnl >= 3000.0 and best_trade.get("symbol"):
            sym = best_trade.get("symbol", "").replace(".NS", "")
            return (
                "STANDOUT_TRADE",
                96.0,
                f"The reconciliation identifies {sym} as the highest reported trade at INR {best_trade_pnl:,.2f}."
            )

        # 2. Exceptional Profitable Result (|net_pnl| >= ₹2,000 and winning trades)
        if net_pnl >= 2000.0 and rec.winning_trades > 0:
            return (
                "PROFITABLE_ALPHA",
                94.0,
                f"The reconciliation reports net P&L of +INR {net_pnl:,.2f} across {total_trades} trades."
            )

        # 3. Standout Single Trade (single trade P&L >= ₹1,000)
        if best_trade_pnl >= 1000.0 and best_trade.get("symbol"):
            sym = best_trade.get("symbol", "").replace(".NS", "")
            return (
                "STANDOUT_TRADE",
                88.0,
                f"The reconciliation identifies {sym} as the highest reported trade at INR {best_trade_pnl:,.2f}."
            )

        # 4. Important Risk Event (risk rejected trades > 0)
        if rejected_intents > 0:
            return (
                "CAPITAL_PROTECTED",
                86.0,
                f"The reconciliation records {rejected_intents} rejected intent(s), including {int(rec.risk_rejected_count or 0)} risk and {int(rec.broker_rejected_count or 0)} broker rejections; avoided loss is not inferred."
            )

        # 5. Losing Day (net_pnl < 0)
        if net_pnl < 0:
            return (
                "SIGNAL_FAILURE",
                85.0,
                f"The reconciliation reports net P&L of -INR {abs(net_pnl):,.2f}; it does not establish the cause."
            )

        # 6. Agent Consensus / Multi-Agent Execution
        if total_trades >= 2 and len(rec.agent_pnl) >= 2:
            return (
                "AI_CONSENSUS",
                80.0,
                f"The reconciliation reports {total_trades} trades across {len(rec.agent_pnl)} strategy records."
            )

        # 7. Modest Profit
        if net_pnl > 0:
            return (
                "PROFITABLE_ALPHA",
                75.0,
                f"The reconciliation reports net P&L of +INR {net_pnl:,.2f} across {total_trades} trade(s)."
            )

        # No fills alone do not reveal why the system did not enter.
        return (
            "NO_TRADE_PRESERVATION",
            70.0,
            f"The reconciliation records no trades for {rec.report_date}; it does not attribute a reason."
        )

    @classmethod
    def build_storyboard_script(
        cls,
        rec: DailyReconciliationReport,
        ai: Optional[DailyAIAnalysisResult],
        theme: str,
    ) -> str:
        """
        Builds narration from reconciled figures only. AI-written explanations
        are deliberately excluded from the voiceover to avoid unsupported claims.
        """
        pnl_val = rec.net_pnl
        pnl_sign = "+" if pnl_val >= 0 else "-"
        pnl_formatted = f"{pnl_sign} rupees {abs(pnl_val):,.0f}" if pnl_val != 0 else "zero rupees"
        trades_count = rec.total_trades
        best = rec.best_trade or {}
        best_sym = (best.get("symbol") or "").replace(".NS", "")
        best_pnl = float(best.get("net_pnl") or best.get("gross_pnl") or 0.0)
        try:
            date = datetime.strptime(rec.report_date, "%Y-%m-%d").strftime("%B %d, %Y").replace(" 0", " ")
        except (TypeError, ValueError):
            date = rec.report_date or "the saved session"
        if rec.trading_status == "DATA_UNAVAILABLE" or rec.data_sufficiency == "INSUFFICIENT_EVIDENCE":
            return f"Here’s the NEXUS paper-session recap for {date}. The saved report doesn’t contain enough execution evidence to confirm the trade count or the result. Those figures are unavailable, not zero. This is simulated paper trading, not live performance or financial advice."

        rejections = int(rec.rejected_trades_count or 0)
        if trades_count == 0:
            lines = [
                f"Here’s the NEXUS paper-session recap for {date}.",
                f"The saved ledger shows no trades, with a recorded net result of {pnl_formatted}.",
            ]
            if rejections:
                lines.append(f"It also lists {rejections} rejected entr{ 'y' if rejections == 1 else 'ies' }, including {int(rec.risk_rejected_count or 0)} risk checks and {int(rec.broker_rejected_count or 0)} broker rejections. The report doesn’t estimate any loss avoided.")
            else:
                lines.append("The report doesn’t say why no entry was placed.")
            lines.append("These are simulated paper records, not live trading results or financial advice.")
            return " ".join(lines)

        lines = [
            f"Here’s the NEXUS paper-session recap for {date}.",
            f"The saved ledger shows {trades_count} paper trade{'' if trades_count == 1 else 's'}, with a net result of {pnl_formatted}.",
            f"The recorded win rate is {rec.win_rate:.0f} percent.",
        ]
        if best_sym:
            best_sign = "plus" if best_pnl >= 0 else "minus"
            lines.append(f"The strongest reported trade was {best_sym}, at {best_sign} rupees {abs(best_pnl):,.0f}.")
        worst = rec.worst_trade or {}
        worst_sym = (worst.get("symbol") or "").replace(".NS", "")
        worst_pnl = float(worst.get("net_pnl") or worst.get("gross_pnl") or 0.0)
        if worst_sym and worst_sym != best_sym:
            worst_sign = "plus" if worst_pnl >= 0 else "minus"
            lines.append(f"The weakest reported trade was {worst_sym}, at {worst_sign} rupees {abs(worst_pnl):,.0f}.")
        if rejections:
            lines.append(f"The ledger also lists {rejections} rejected entr{ 'y' if rejections == 1 else 'ies' }, including {int(rec.risk_rejected_count or 0)} risk checks and {int(rec.broker_rejected_count or 0)} broker rejections. It doesn’t estimate any loss avoided.")
        lines.append("These are simulated paper records, not live trading results or financial advice.")
        return " ".join(lines)

    @classmethod
    def build_thumbnail_spec(
        cls,
        rec: DailyReconciliationReport,
        ai: Optional[DailyAIAnalysisResult],
        theme: str,
    ) -> Tuple[str, str, Optional[str], str, str]:
        """
        Determines the 16:9 thumbnail parameters:
        Returns: (template, headline, subheadline, accent_color, badge_text)
        """
        net_pnl = rec.net_pnl
        best = rec.best_trade or {}
        best_sym = (best.get("symbol") or "").replace(".NS", "")
        best_pnl = float(best.get("net_pnl") or best.get("gross_pnl") or 0.0)

        best_sym_display = best_sym or "PAPER SESSION"
        pnl_display = f"+INR {abs(best_pnl):,.0f}" if best_pnl >= 0 else f"-INR {abs(best_pnl):,.0f}"
        net_pnl_display = f"+INR {abs(net_pnl):,.0f}" if net_pnl >= 0 else f"-INR {abs(net_pnl):,.0f}"

        if rec.trading_status == "DATA_UNAVAILABLE" or rec.data_sufficiency == "INSUFFICIENT_EVIDENCE":
            return "NO_TRADE", "DATA UNAVAILABLE", "Execution evidence is insufficient", "#77788B", "PAPER REPORT"

        if theme == "PROFITABLE_ALPHA":
            template = "RESULT"
            headline = "PAPER RESULT"
            subheadline = f"{best_sym_display} · {net_pnl_display}" if best_sym else net_pnl_display
            accent_color = "#198A66"  # Journal green
            badge_text = "RECONCILED PAPER DATA"

        elif theme == "STANDOUT_TRADE":
            template = "SIGNAL"
            headline = "TRADE RECORDED"
            subheadline = f"{best_sym_display} {pnl_display}"
            accent_color = "#4D4DE8"  # Journal violet
            badge_text = "PAPER TRADE"

        elif theme == "CAPITAL_PROTECTED":
            template = "RISK"
            headline = "REJECTIONS RECORDED"
            subheadline = f"{rec.rejected_trades_count} INTENTS RECORDED"
            accent_color = "#E6AE43"  # Journal marigold
            badge_text = "PAPER LEDGER"

        elif theme == "SIGNAL_FAILURE":
            template = "RESULT"
            headline = "PAPER RESULT"
            subheadline = net_pnl_display
            accent_color = "#D85B54"  # Journal coral
            badge_text = "RECONCILED PAPER DATA"

        elif theme == "AI_CONSENSUS":
            template = "AI"
            headline = "STRATEGY ACTIVITY"
            subheadline = f"{rec.total_trades} RECONCILED TRADES"
            accent_color = "#168F83"  # Journal teal
            badge_text = "PAPER LEDGER"

        else: # NO_TRADE_PRESERVATION
            template = "NO_TRADE"
            headline = "NO TRADES RECORDED"
            subheadline = "CHECK SESSION DETAILS"
            accent_color = "#77788B"  # Journal slate
            badge_text = "PAPER REPORT"

        return template, headline, subheadline, accent_color, badge_text

    @classmethod
    def build_content_package(
        cls,
        rec: Optional[DailyReconciliationReport] = None,
        ai: Optional[DailyAIAnalysisResult] = None,
        *,
        reconciliation: Optional[DailyReconciliationReport] = None,
        ai_analysis: Optional[DailyAIAnalysisResult] = None,
        data_mode: str = "PAPER_RECONCILED",
    ) -> DailyContentPackage:
        """
        Constructs the comprehensive DailyContentPackage contract.
        """
        actual_rec = rec if rec is not None else reconciliation
        actual_ai = ai if ai is not None else ai_analysis
        if actual_rec is None:
            raise ValueError("Reconciliation report must be provided to build_content_package")
        rec = actual_rec
        ai = actual_ai
        theme, score, reason = cls.select_content_theme(rec, ai)
        script = cls.build_storyboard_script(rec, ai, theme)
        template, thumb_head, thumb_sub, accent_color, badge_text = cls.build_thumbnail_spec(rec, ai, theme)

        # Format numbers
        pnl = rec.net_pnl
        pnl_sign = "+" if pnl >= 0 else "-"
        pnl_formatted = f"{pnl_sign}INR {abs(pnl):,.0f}" if pnl != 0 else "INR 0"
        best = rec.best_trade or {}
        best_sym = (best.get("symbol") or "").replace(".NS", "")
        best_pnl = float(best.get("net_pnl") or best.get("gross_pnl") or 0.0)

        # Narration and cards use ledger facts only; the AI summary/watchlist is
        # intentionally excluded because it may invent the cause of a result.
        risk_rejections = int(rec.rejected_trades_count or 0)
        if rec.trading_status == "DATA_UNAVAILABLE" or rec.data_sufficiency == "INSUFFICIENT_EVIDENCE":
            hook = "PAPER REPORT · DATA CHECK"
            res_head = "DATA UNAVAILABLE"
            res_sub = "Execution evidence is insufficient"
            trd_head = "TRADE DETAILS"
            trd_sub = "Not confirmed by this report"
            risk_head = "RISK DETAILS"
            risk_sub = "Not confirmed by this report"
        elif rec.total_trades == 0:
            hook = "PAPER SESSION RECAP"
            res_head = "NO TRADES RECORDED"
            res_sub = f"Net P&L {pnl_formatted} · {rec.report_date}"
            trd_head = "NO ENTRY IN THE LEDGER"
            trd_sub = "The report does not explain why"
            risk_head = "REJECTIONS RECORDED"
            risk_sub = f"{risk_rejections} total · {int(rec.risk_rejected_count or 0)} risk · {int(rec.broker_rejected_count or 0)} broker"
        else:
            hook = "PAPER SESSION RECAP"
            res_head = f"{rec.total_trades} TRADES RECORDED"
            res_sub = f"Net P&L {pnl_formatted} · {rec.report_date}"
            trd_head = f"{best_sym} · REPORTED TRADE" if best else "TRADES RECONCILED"
            trd_sub = f"Reported result {pnl_formatted} overall"
            risk_head = "REJECTIONS RECORDED"
            risk_sub = f"{risk_rejections} total · {int(rec.risk_rejected_count or 0)} risk · {int(rec.broker_rejected_count or 0)} broker"

        if rec.trading_status == "DATA_UNAVAILABLE" or rec.data_sufficiency == "INSUFFICIENT_EVIDENCE":
            agent_head = "EXECUTION DATA"
            agent_sub = "Trade count is not confirmed by this report"
        elif rec.total_trades == 0:
            agent_head = "STRATEGY ACTIVITY"
            agent_sub = "No trades recorded in the paper ledger"
        else:
            agent_head = "DECISIONS IN CONTEXT"
            agent_sub = f"{rec.total_trades} reconciled paper trade{'' if rec.total_trades == 1 else 's'}"
        why_head = "WHAT THE LEDGER SHOWS"
        why_sub = reason[:110]
        next_head = "NEXT SESSION"
        next_sub = "No forecast is included in this recap"
        close_head = "PAPER TRADING RECAP · NOT FINANCIAL ADVICE"

        # Compute deterministic content data hash
        raw_hash_str = f"{rec.report_date}|{theme}|{pnl}|{rec.total_trades}|{best_sym}|{script}"
        data_hash = hashlib.sha256(raw_hash_str.encode("utf-8")).hexdigest()

        return DailyContentPackage(
            report_date=rec.report_date,
            content_theme=theme,
            content_score=score,
            content_reason=reason,
            hook=hook,
            result_headline=res_head,
            result_subheadline=res_sub,
            trade_headline=trd_head,
            trade_subheadline=trd_sub,
            agent_headline=agent_head,
            agent_subheadline=agent_sub,
            risk_headline=risk_head,
            risk_subheadline=risk_sub,
            why_headline=why_head,
            why_subheadline=why_sub,
            next_headline=next_head,
            next_subheadline=next_sub,
            close_headline=close_head,
            video_script=script,
            thumbnail_template=template,
            thumbnail_headline=thumb_head,
            thumbnail_subheadline=thumb_sub,
            thumbnail_accent_color=accent_color,
            thumbnail_badge_text=badge_text,
            net_pnl=pnl,
            total_trades=rec.total_trades,
            win_rate=rec.win_rate,
            best_trade_symbol=best.get("symbol"),
            best_trade_pnl=best_pnl if best else None,
            data_hash=data_hash,
            data_mode=data_mode,
        )
