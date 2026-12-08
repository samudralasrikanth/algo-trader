# =============================================================================
# event_agent/reporting/video_report/creatomate.py — Creatomate Video & Thumbnail Generator
# =============================================================================
"""
Generates high-retention 60–75 second vertical YouTube Shorts and automatic 16:9
high-CTR thumbnails using Creatomate REST API.

Story Architecture (YouTube Short):
- Eight scenes built from reconciled paper-ledger fields and the content package.
- The local renderer adds no unsourced market, agent, risk, or performance claims.
- Visuals use the warm paper, violet, teal, coral, and marigold Market Journal palette.

Thumbnail Architecture (16:9, 1280x720):
- Large mobile-readable text with the same Market Journal palette.
- Session facts and paper-only context come from the saved reconciliation.
"""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import logging
import math
import os
import platform
import shutil
import subprocess
import tempfile
import textwrap
import time
import urllib.request
import urllib.error
from typing import Any, Dict, List, Optional

from event_agent.reporting.trade_reconciliation import DailyReconciliationReport
from event_agent.reporting.ai_analyst import DailyAIAnalysisResult
from event_agent.reporting.content_strategy import ContentIntelligenceEngine, DailyContentPackage

logger = logging.getLogger(__name__)


# -----------------------------------------------------------------------------
# 1. Result Data Contracts
# -----------------------------------------------------------------------------
@dataclass
class VideoRenderResult:
    status: str                         # 'SUCCESS' | 'VIDEO_RENDER_FAILED'
    render_id: Optional[str] = None
    video_url: Optional[str] = None
    duration_seconds: float = 70.0
    output_format: str = "mp4"
    provider: str = "creatomate"
    latency_ms: int = 0
    error_message: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ThumbnailRenderResult:
    status: str                         # 'SUCCESS' | 'THUMBNAIL_RENDER_FAILED'
    render_id: Optional[str] = None
    image_url: Optional[str] = None
    output_format: str = "jpg"
    width: int = 1280
    height: int = 720
    template: str = "RESULT"
    headline: str = ""
    latency_ms: int = 0
    error_message: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: Optional[str] = None

    @property
    def template_id(self) -> str:
        return self.template

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["template_id"] = self.template
        return d


# -----------------------------------------------------------------------------
# 2. Creatomate Service Client
# -----------------------------------------------------------------------------
class CreatomateVideoService:
    """
    Creatomate API client for automated YouTube Shorts and Thumbnail generation.
    """

    API_URL = "https://api.creatomate.com/v1/renders"
    USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko)"

    def __init__(
        self,
        api_key: Optional[str] = None,
        template_id: Optional[str] = None,
        engine_mode: Optional[str] = None,
    ):
        self.api_key = api_key or os.environ.get("CREATOMATE_API_KEY")
        self.template_id = template_id or os.environ.get("CREATOMATE_TEMPLATE_ID")
        env_mode = os.environ.get("VIDEO_ENGINE")
        if engine_mode:
            self.engine_mode = engine_mode.strip().lower()
        elif api_key:
            # Explicit API key provided in code constructor takes precedence
            self.engine_mode = "creatomate"
        elif env_mode:
            self.engine_mode = env_mode.strip().lower()
        else:
            self.engine_mode = "local"

    # -------------------------------------------------------------------------
    # A. Video Generation (60–75s YouTube Short)
    # -------------------------------------------------------------------------
    def create_daily_report_video(
        self,
        reconciliation: DailyReconciliationReport,
        ai_analysis: Optional[DailyAIAnalysisResult] = None,
        audio_url_or_path: Optional[str] = None,
        content_package: Optional[DailyContentPackage] = None,
        timeout_seconds: int = 180,
    ) -> VideoRenderResult:
        """
        Builds the 8-scene YouTube Short storyboard (1080x1920) and submits for rendering.
        If engine_mode is 'local' or CREATOMATE_API_KEY is missing/empty, uses the free local engine.
        Polls until completion or timeout.
        """
        pkg = content_package or ContentIntelligenceEngine.build_content_package(reconciliation, ai_analysis)

        if self.engine_mode == "local" or not self.api_key:
            logger.info("Using Free Built-In Local Video Engine (engine_mode=%s, has_api_key=%s)...",
                        self.engine_mode, bool(self.api_key))
            return self._render_local_video(reconciliation, ai_analysis, audio_url_or_path, pkg)

        start_time = time.perf_counter()
        source_spec = self._build_storyboard_source(reconciliation, ai_analysis, audio_url_or_path, pkg)

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": self.USER_AGENT,
        }
        body = json.dumps({"source": source_spec}).encode("utf-8")

        # 1. Initiate Render
        try:
            req = urllib.request.Request(self.API_URL, data=body, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                render_item = data[0] if isinstance(data, list) else data
                render_id = render_item.get("id")
                initial_status = render_item.get("status")

                logger.info("Creatomate video render initiated: ID=%s status=%s", render_id, initial_status)

        except urllib.error.HTTPError as e:
            latency_ms = int((time.perf_counter() - start_time) * 1000)
            err_text = e.read().decode("utf-8", errors="ignore")
            logger.error("Creatomate POST video render failed (%d): %s", e.code, err_text)
            if e.code == 402 or "credit" in err_text.lower():
                logger.info("Creatomate credits exhausted (HTTP %d). Activating Local High-Fidelity Video Engine...", e.code)
                return self._render_local_video(reconciliation, ai_analysis, audio_url_or_path, pkg)
            return VideoRenderResult(
                status="VIDEO_RENDER_FAILED",
                render_id=None,
                video_url=None,
                duration_seconds=0.0,
                latency_ms=latency_ms,
                error_message=f"HTTP {e.code}: {err_text[:200]}",
            )
        except Exception as e:
            latency_ms = int((time.perf_counter() - start_time) * 1000)
            logger.error("Creatomate video error: %s", e)
            return VideoRenderResult(
                status="VIDEO_RENDER_FAILED",
                render_id=None,
                video_url=None,
                duration_seconds=0.0,
                latency_ms=latency_ms,
                error_message=str(e),
            )

        # 2. Poll Render until terminal state
        poll_url = f"{self.API_URL}/{render_id}"
        poll_start = time.time()
        while time.time() - poll_start < timeout_seconds:
            time.sleep(3)
            try:
                poll_req = urllib.request.Request(poll_url, headers=headers)
                with urllib.request.urlopen(poll_req, timeout=15) as poll_resp:
                    status_data = json.loads(poll_resp.read().decode("utf-8"))
                    curr_status = status_data.get("status")
                    logger.debug("Creatomate poll video %s: status=%s", render_id, curr_status)

                    if curr_status == "succeeded":
                        latency_ms = int((time.perf_counter() - start_time) * 1000)
                        video_url = status_data.get("url")
                        duration = float(status_data.get("duration") or source_spec.get("duration", 70.0))
                        logger.info("Creatomate video SUCCEEDED: %s in %dms", video_url, latency_ms)
                        return VideoRenderResult(
                            status="SUCCESS",
                            render_id=render_id,
                            video_url=video_url,
                            duration_seconds=duration,
                            latency_ms=latency_ms,
                            completed_at=datetime.now(timezone.utc).isoformat(),
                        )
                    elif curr_status == "failed":
                        latency_ms = int((time.perf_counter() - start_time) * 1000)
                        err = status_data.get("error_message") or "Creatomate video rendering failed on server"
                        logger.error("Creatomate video render FAILED: %s", err)
                        return VideoRenderResult(
                            status="VIDEO_RENDER_FAILED",
                            render_id=render_id,
                            video_url=None,
                            duration_seconds=0.0,
                            latency_ms=latency_ms,
                            error_message=err,
                        )

            except Exception as poll_err:
                logger.debug("Creatomate video polling transient warning: %s", poll_err)

        # Timeout
        latency_ms = int((time.perf_counter() - start_time) * 1000)
        return VideoRenderResult(
            status="VIDEO_RENDER_FAILED",
            render_id=render_id,
            video_url=None,
            duration_seconds=0.0,
            latency_ms=latency_ms,
            error_message=f"Video rendering timed out after {timeout_seconds}s",
        )

    # -------------------------------------------------------------------------
    # B. Thumbnail Generation (16:9, 1280x720)
    # -------------------------------------------------------------------------
    def create_daily_thumbnail(
        self,
        content_package: DailyContentPackage,
        timeout_seconds: int = 90,
    ) -> ThumbnailRenderResult:
        """
        Builds the 1280x720 16:9 thumbnail storyboard and renders as an image.
        If engine_mode is 'local' or CREATOMATE_API_KEY is missing/empty, uses the free local engine.
        Polls until completion or timeout.
        """
        if self.engine_mode == "local" or not self.api_key:
            logger.info("Using Free Built-In Local Thumbnail Engine (engine_mode=%s, has_api_key=%s)...",
                        self.engine_mode, bool(self.api_key))
            return self._render_local_thumbnail(content_package)

        start_time = time.perf_counter()
        source_spec = self._build_thumbnail_source(content_package)

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": self.USER_AGENT,
        }
        body = json.dumps({"source": source_spec}).encode("utf-8")

        # 1. Initiate Render
        try:
            req = urllib.request.Request(self.API_URL, data=body, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                render_item = data[0] if isinstance(data, list) else data
                render_id = render_item.get("id")
                initial_status = render_item.get("status")

                logger.info("Creatomate thumbnail render initiated: ID=%s status=%s", render_id, initial_status)

        except urllib.error.HTTPError as e:
            latency_ms = int((time.perf_counter() - start_time) * 1000)
            err_text = e.read().decode("utf-8", errors="ignore")
            logger.error("Creatomate POST thumbnail failed (%d): %s", e.code, err_text)
            if e.code == 402 or "credit" in err_text.lower():
                logger.info("Creatomate credits exhausted (HTTP %d). Activating Local High-Fidelity Thumbnail Engine...", e.code)
                return self._render_local_thumbnail(content_package)
            return ThumbnailRenderResult(
                status="THUMBNAIL_RENDER_FAILED",
                render_id=None,
                image_url=None,
                template=content_package.thumbnail_template,
                headline=content_package.thumbnail_headline,
                latency_ms=latency_ms,
                error_message=f"HTTP {e.code}: {err_text[:200]}",
            )
        except Exception as e:
            latency_ms = int((time.perf_counter() - start_time) * 1000)
            logger.error("Creatomate thumbnail error: %s", e)
            return ThumbnailRenderResult(
                status="THUMBNAIL_RENDER_FAILED",
                render_id=None,
                image_url=None,
                template=content_package.thumbnail_template,
                headline=content_package.thumbnail_headline,
                latency_ms=latency_ms,
                error_message=str(e),
            )

        # 2. Poll Render until terminal state
        poll_url = f"{self.API_URL}/{render_id}"
        poll_start = time.time()
        while time.time() - poll_start < timeout_seconds:
            time.sleep(2)
            try:
                poll_req = urllib.request.Request(poll_url, headers=headers)
                with urllib.request.urlopen(poll_req, timeout=15) as poll_resp:
                    status_data = json.loads(poll_resp.read().decode("utf-8"))
                    curr_status = status_data.get("status")
                    logger.debug("Creatomate poll thumbnail %s: status=%s", render_id, curr_status)

                    if curr_status == "succeeded":
                        latency_ms = int((time.perf_counter() - start_time) * 1000)
                        image_url = status_data.get("url")
                        logger.info("Creatomate thumbnail SUCCEEDED: %s in %dms", image_url, latency_ms)
                        return ThumbnailRenderResult(
                            status="SUCCESS",
                            render_id=render_id,
                            image_url=image_url,
                            template=content_package.thumbnail_template,
                            headline=content_package.thumbnail_headline,
                            latency_ms=latency_ms,
                            completed_at=datetime.now(timezone.utc).isoformat(),
                        )
                    elif curr_status == "failed":
                        latency_ms = int((time.perf_counter() - start_time) * 1000)
                        err = status_data.get("error_message") or "Creatomate thumbnail render failed on server"
                        logger.error("Creatomate thumbnail render FAILED: %s", err)
                        return ThumbnailRenderResult(
                            status="THUMBNAIL_RENDER_FAILED",
                            render_id=render_id,
                            image_url=None,
                            template=content_package.thumbnail_template,
                            headline=content_package.thumbnail_headline,
                            latency_ms=latency_ms,
                            error_message=err,
                        )

            except Exception as poll_err:
                logger.debug("Creatomate thumbnail polling transient warning: %s", poll_err)

        # Timeout
        latency_ms = int((time.perf_counter() - start_time) * 1000)
        return ThumbnailRenderResult(
            status="THUMBNAIL_RENDER_FAILED",
            render_id=render_id,
            image_url=None,
            template=content_package.thumbnail_template,
            headline=content_package.thumbnail_headline,
            latency_ms=latency_ms,
            error_message=f"Thumbnail rendering timed out after {timeout_seconds}s",
        )

    # -------------------------------------------------------------------------
    # C. 8-Scene 60–75s YouTube Short Storyboard Builder
    # -------------------------------------------------------------------------
    def _build_storyboard_source(
        self,
        rec: DailyReconciliationReport,
        ai: Optional[DailyAIAnalysisResult],
        audio_url_or_path: Optional[str] = None,
        content_package: Optional[DailyContentPackage] = None,
    ) -> Dict[str, Any]:
        """
        Builds Creatomate dynamic JSON source with 8 narrative YouTube Short scenes.
        Total duration: 70.0s (pacing 8–10s per scene).
        Format: 1080x1920 vertical.
        """
        pkg = content_package or ContentIntelligenceEngine.build_content_package(rec, ai)
        total_duration = 70.0

        evidence_available = (
            rec.trading_status != "DATA_UNAVAILABLE"
            and rec.data_sufficiency != "INSUFFICIENT_EVIDENCE"
        )
        pnl_color = (
            "#198A66" if rec.net_pnl > 0 else "#D85B54" if rec.net_pnl < 0 else "#77788B"
        ) if evidence_available and rec.total_trades > 0 else "#77788B"
        accent_color = pkg.thumbnail_accent_color

        elements = []

        # Background Audio (Voiceover)
        if audio_url_or_path and audio_url_or_path.startswith("http"):
            elements.append({
                "type": "audio",
                "source": audio_url_or_path,
                "time": 0.0,
                "duration": total_duration,
                "volume": "100%",
            })

        # Global Dark Canvas
        elements.append({
            "type": "shape",
            "shape": "rectangle",
            "width": "100%",
            "height": "100%",
            "fill_color": "#F8F5ED",
            "time": 0.0,
            "duration": total_duration,
        })

        # =====================================================================
        # SCENE 1: THE HOOK (0.0s – 8.0s)
        # "What did NEXUS discover today?" + Dynamic Hook
        # =====================================================================
        s1_time = 0.0
        s1_dur = 8.0

        elements.extend([
            # Top Brand Ribbon
            {
                "type": "text",
                "text": "NEXUS MARKET JOURNAL · PAPER SESSION",
                "time": s1_time,
                "duration": s1_dur,
                "y": "16%",
                "font_family": "Inter",
                "font_weight": "800",
                "font_size": 34,
                "fill_color": accent_color,
                "letter_spacing": 4,
            },
            # Primary Question (Split into two cleanly positioned lines to prevent text collision)
            {
                "type": "text",
                "text": "A DAY AT THE",
                "time": s1_time,
                "duration": s1_dur,
                "y": "31%",
                "font_family": "Inter",
                "font_weight": "900",
                "font_size": 72,
                "fill_color": "#2D2B4B",
            },
            {
                "type": "text",
                "text": "PAPER DESK",
                "time": s1_time + 0.1,
                "duration": s1_dur - 0.1,
                "y": "39%",
                "font_family": "Inter",
                "font_weight": "900",
                "font_size": 72,
                "fill_color": "#2D2B4B",
            },
            # Dynamic Hook Card
            {
                "type": "shape",
                "shape": "rectangle",
                "width": "86%",
                "height": "22%",
                "fill_color": "#FFFDF8",
                "stroke_color": accent_color,
                "stroke_width": 4,
                "border_radius": 24,
                "y": "64%",
                "time": s1_time + 0.5,
                "duration": s1_dur - 0.5,
            },
            {
                "type": "text",
                "text": pkg.hook,
                "time": s1_time + 0.7,
                "duration": s1_dur - 0.7,
                "y": "64%",
                "width": "80%",
                "font_family": "Inter",
                "font_weight": "800",
                "font_size": 52,
                "fill_color": accent_color,
            },
        ])

        # =====================================================================
        # SCENE 2: THE RESULT (8.0s – 16.0s)
        # Large P&L, trade count, win rate
        # =====================================================================
        s2_time = 8.0
        s2_dur = 8.0

        elements.extend([
            {
                "type": "text",
                "text": "TODAY'S PAPER LEDGER",
                "time": s2_time,
                "duration": s2_dur,
                "y": "18%",
                "font_family": "Inter",
                "font_weight": "800",
                "font_size": 36,
                "fill_color": "#6B7280",
                "letter_spacing": 3,
            },
            {
                "type": "text",
                "text": pkg.result_headline,
                "time": s2_time + 0.3,
                "duration": s2_dur - 0.3,
                "y": "40%",
                "font_family": "Inter",
                "font_weight": "900",
                "font_size": 118,
                "fill_color": pnl_color,
            },
            {
                "type": "text",
                "text": pkg.result_subheadline,
                "time": s2_time + 0.5,
                "duration": s2_dur - 0.5,
                "y": "56%",
                "font_family": "Inter",
                "font_weight": "700",
                "font_size": 42,
                "fill_color": "#2D2B4B",
            },
            # Status Badge Pill
            {
                "type": "shape",
                "shape": "rectangle",
                "width": "54%",
                "height": "8%",
                "fill_color": "#EFEDFF",
                "stroke_color": pnl_color,
                "stroke_width": 3,
                "border_radius": 32,
                "y": "72%",
                "time": s2_time + 0.8,
                "duration": s2_dur - 0.8,
            },
            {
                "type": "text",
                "text": (
                    f"WIN RATE: {rec.win_rate:.0f}%" if evidence_available and rec.total_trades > 0
                    else "NO TRADES · NO WIN RATE" if evidence_available
                    else "WIN RATE UNAVAILABLE"
                ),
                "time": s2_time + 1.0,
                "duration": s2_dur - 1.0,
                "y": "72%",
                "font_family": "Inter",
                "font_weight": "800",
                "font_size": 36,
                "fill_color": pnl_color,
            },
        ])

        # =====================================================================
        # SCENE 3: THE TRADE (16.0s – 25.0s)
        # Winning trade or capital protection trade
        # =====================================================================
        s3_time = 16.0
        s3_dur = 9.0

        best = rec.best_trade or {}
        has_best_trade = evidence_available and rec.total_trades > 0 and bool(best)
        best_sym = (best.get("symbol") or "").replace(".NS", "") if has_best_trade else (
            "NO TRADE RECORDED" if evidence_available and rec.total_trades == 0
            else "TRADE DETAILS UNAVAILABLE" if evidence_available
            else "EXECUTION DATA UNAVAILABLE"
        )
        best_pnl = float(best.get("net_pnl") or best.get("gross_pnl") or 0.0)
        best_pnl_str = f"{'+' if best_pnl >= 0 else ''}INR {best_pnl:,.2f}"
        trade_result_label = (
            best_pnl_str if has_best_trade
            else "NO TRADE RECORDED" if evidence_available and rec.total_trades == 0
            else "TRADE DETAILS UNAVAILABLE" if evidence_available
            else "RESULT NOT CONFIRMED"
        )

        elements.extend([
            {
                "type": "text",
                "text": "STANDOUT TRADE" if has_best_trade else "TRADE LEDGER NOTE",
                "time": s3_time,
                "duration": s3_dur,
                "y": "18%",
                "font_family": "Inter",
                "font_weight": "800",
                "font_size": 36,
                "fill_color": "#6B7280",
                "letter_spacing": 3,
            },
            # Trade Highlight Box
            {
                "type": "shape",
                "shape": "rectangle",
                "width": "86%",
                "height": "48%",
                "fill_color": "#E2F4ED",
                "stroke_color": accent_color,
                "stroke_width": 4,
                "border_radius": 24,
                "y": "50%",
                "time": s3_time,
                "duration": s3_dur,
            },
            {
                "type": "text",
                "text": best_sym,
                "time": s3_time + 0.3,
                "duration": s3_dur - 0.3,
                "y": "36%",
                "font_family": "Inter",
                "font_weight": "900",
                "font_size": 72,
                "fill_color": "#2D2B4B",
            },
            {
                "type": "text",
                "text": trade_result_label,
                "time": s3_time + 0.5,
                "duration": s3_dur - 0.5,
                "y": "48%",
                "font_family": "Inter",
                "font_weight": "900",
                "font_size": 64,
                "fill_color": pnl_color,
            },
            {
                "type": "text",
                "text": pkg.trade_subheadline,
                "time": s3_time + 0.8,
                "duration": s3_dur - 0.8,
                "y": "62%",
                "width": "76%",
                "font_family": "Inter",
                "font_weight": "600",
                "font_size": 34,
                "fill_color": "#69727F",
            },
        ])

        # =====================================================================
        # SCENES 4–7: Four short paper notes, sourced from the content package.
        # =====================================================================
        def journal_note_scene(start: float, duration: float, kicker: str, headline: str, detail: str, accent: str):
            return [
                {
                    "type": "text", "text": kicker, "time": start, "duration": duration,
                    "y": "17%", "font_family": "Inter", "font_weight": "800",
                    "font_size": 34, "fill_color": "#6B7280", "letter_spacing": 3,
                },
                {
                    "type": "text", "text": headline, "time": start + 0.25, "duration": duration - 0.25,
                    "y": "30%", "width": "85%", "font_family": "Inter", "font_weight": "900",
                    "font_size": 62, "fill_color": accent, "line_height": 1.08,
                },
                {
                    "type": "shape", "shape": "rectangle", "width": "86%", "height": "32%",
                    "fill_color": "#FFFDF8", "stroke_color": "#E3DDCF", "stroke_width": 2,
                    "border_radius": 24, "y": "58%", "time": start, "duration": duration,
                },
                {
                    "type": "text", "text": detail, "time": start + 0.55, "duration": duration - 0.55,
                    "y": "61%", "width": "78%", "font_family": "Inter", "font_weight": "650",
                    "font_size": 34, "fill_color": "#2D2B4B", "line_height": 1.3,
                },
            ]

        s4_time, s4_dur = 25.0, 9.0
        elements.extend(journal_note_scene(s4_time, s4_dur, "FROM THE STRATEGY DESK", pkg.agent_headline, pkg.agent_subheadline, "#4D4DE8"))

        s5_time, s5_dur = 34.0, 9.0
        elements.extend(journal_note_scene(s5_time, s5_dur, "RISK & SAFETY · PAPER ORDER CHECKS", pkg.risk_headline, pkg.risk_subheadline, "#E6AE43"))

        s6_time, s6_dur = 43.0, 9.0
        elements.extend(journal_note_scene(s6_time, s6_dur, "WHAT THE SAVED DATA SHOWS", pkg.why_headline, pkg.why_subheadline, "#168F83"))

        s7_time, s7_dur = 52.0, 10.0
        elements.extend(journal_note_scene(s7_time, s7_dur, "A LOOK AHEAD · NOT A TRADE INSTRUCTION", pkg.next_headline, pkg.next_subheadline, "#4D4DE8"))

        # =====================================================================
        # SCENE 8: CLOSE & BRANDING (62.0s – 70.0s)
        # NEXUS Close & Compliance Invariants
        # =====================================================================
        s8_time = 62.0
        s8_dur = 8.0

        elements.extend([
            {
                "type": "text",
                "text": "NEXUS MARKET JOURNAL",
                "time": s8_time,
                "duration": s8_dur,
                "y": "32%",
                "font_family": "Inter",
                "font_weight": "900",
                "font_size": 96,
                "fill_color": "#4D4DE8",
                "letter_spacing": 6,
            },
            {
                "type": "text",
                "text": "A DAY AT THE PAPER DESK.",
                "time": s8_time + 0.3,
                "duration": s8_dur - 0.3,
                "y": "45%",
                "font_family": "Inter",
                "font_weight": "800",
                "font_size": 52,
                "fill_color": "#2D2B4B",
            },
            {
                "type": "text",
                "text": "RECAP, CLEARLY TOLD.",
                "time": s8_time + 0.4,
                "duration": s8_dur - 0.4,
                "y": "52%",
                "font_family": "Inter",
                "font_weight": "800",
                "font_size": 52,
                "fill_color": "#4D4DE8",
            },
            # Strict Compliance Banner
            {
                "type": "shape",
                "shape": "rectangle",
                "width": "88%",
                "height": "16%",
                "fill_color": "#EFEDFF",
                "border_radius": 16,
                "y": "76%",
                "time": s8_time,
                "duration": s8_dur,
            },
            {
                "type": "text",
                "text": "SIMULATED PAPER TRADING · NO REAL ORDERS",
                "time": s8_time + 0.4,
                "duration": s8_dur - 0.4,
                "y": "73%",
                "width": "84%",
                "font_family": "Inter",
                "font_weight": "600",
                "font_size": 22,
                "fill_color": "#636D78",
            },
            {
                "type": "text",
                "text": "THIS RECAP USES THE SAVED PAPER LEDGER",
                "time": s8_time + 0.5,
                "duration": s8_dur - 0.5,
                "y": "79%",
                "width": "84%",
                "font_family": "Inter",
                "font_weight": "600",
                "font_size": 20,
                "fill_color": "#6B7280",
            },
        ])

        return {
            "output_format": "mp4",
            "width": 1080,
            "height": 1920,
            "duration": total_duration,
            "elements": elements,
        }

    # -------------------------------------------------------------------------
    # D. 16:9 Thumbnail Storyboard Builder (1280x720)
    # -------------------------------------------------------------------------
    def _build_thumbnail_source(
        self,
        pkg: DailyContentPackage,
    ) -> Dict[str, Any]:
        """
        Builds Creatomate dynamic JSON source for 16:9 clickable thumbnail (1280x720).
        High-contrast, bold typography, zero date/job metadata.
        """
        accent_color = pkg.thumbnail_accent_color

        elements = [
            # 1. Dark Midnight Gradient Canvas
            {
                "type": "shape",
                "shape": "rectangle",
                "width": "100%",
                "height": "100%",
                "fill_color": "#F8F5ED",
                "duration": 1.0,
            },
            # 2. Glowing Accent Border Frame
            {
                "type": "shape",
                "shape": "rectangle",
                "width": "96%",
                "height": "93%",
                "fill_color": "rgba(45, 43, 75, 0.08)",
                "stroke_color": accent_color,
                "stroke_width": 6,
                "border_radius": 24,
                "duration": 1.0,
            },
            # 3. Top Branding Tag
            {
                "type": "text",
                "text": "NEXUS MARKET JOURNAL",
                "font_family": "Inter",
                "font_weight": "900",
                "font_size": 42,
                "fill_color": "#2D2B4B",
                "x": "16%",
                "y": "16%",
                "letter_spacing": 4,
                "duration": 1.0,
            },
            # 4. Category Badge Pill
            {
                "type": "shape",
                "shape": "rectangle",
                "width": "30%",
                "height": "8%",
                "fill_color": "#FFFDF8",
                "stroke_color": accent_color,
                "stroke_width": 2,
                "border_radius": 20,
                "x": "76%",
                "y": "16%",
                "duration": 1.0,
            },
            {
                "type": "text",
                "text": pkg.thumbnail_badge_text,
                "font_family": "Inter",
                "font_weight": "800",
                "font_size": 24,
                "fill_color": accent_color,
                "x": "76%",
                "y": "16%",
                "duration": 1.0,
            },
            # 5. Dominant Headline (Huge Mobile-Readable Text)
            {
                "type": "text",
                "text": pkg.thumbnail_headline,
                "font_family": "Inter",
                "font_weight": "900",
                "font_size": 110,
                "fill_color": accent_color if pkg.thumbnail_template in ("RESULT", "SIGNAL") else "#2D2B4B",
                "y": "46%",
                "duration": 1.0,
            },
            # 6. Subheadline (Curiosity / Context)
            {
                "type": "text",
                "text": pkg.thumbnail_subheadline or "WHAT DID NEXUS DISCOVER?",
                "font_family": "Inter",
                "font_weight": "800",
                "font_size": 44,
                "fill_color": "#636D78",
                "y": "68%",
                "duration": 1.0,
            },
            # 7. Bottom Footnote Pill
            {
                "type": "text",
                "text": "SIMULATED PAPER SESSION",
                "font_family": "Inter",
                "font_weight": "700",
                "font_size": 22,
                "fill_color": "#77788B",
                "y": "86%",
                "letter_spacing": 2,
                "duration": 1.0,
            },
        ]

        return {
            "output_format": "jpg",
            "width": 1280,
            "height": 720,
            "duration": 1.0,
            "elements": elements,
        }

    # -------------------------------------------------------------------------
    # E. Local High-Fidelity Video & Thumbnail Fallback Engines
    # -------------------------------------------------------------------------
    @staticmethod
    def _resolve_font(size: int, bold: bool = False):
        """Cross-platform font loader compatible with macOS and Linux GitHub runners."""
        from PIL import ImageFont
        candidates = [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf" if bold else "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        ]
        for p in candidates:
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    continue
        try:
            return ImageFont.load_default()
        except Exception:
            return None

    def _render_local_video(
        self,
        reconciliation: DailyReconciliationReport,
        ai_analysis: Optional[DailyAIAnalysisResult],
        audio_url_or_path: Optional[str] = None,
        content_package: Optional[DailyContentPackage] = None,
    ) -> VideoRenderResult:
        """
        Renders a broadcast-grade 1080x1920 vertical YouTube Short locally using
        OpenCV, Pillow, and Apple native AVFoundation Swift muxer.
        """
        start_time = time.perf_counter()
        try:
            import cv2
            import numpy as np
            from PIL import Image, ImageDraw, ImageFont
        except ImportError as ie:
            logger.error("Local video render dependencies missing: %s", ie)
            return VideoRenderResult(status="VIDEO_RENDER_FAILED", error_message=str(ie))

        pkg = content_package or ContentIntelligenceEngine.build_content_package(reconciliation, ai_analysis)
        report_date = reconciliation.report_date or datetime.now().strftime("%Y-%m-%d")
        net_pnl = reconciliation.net_pnl
        total_trades = reconciliation.total_trades
        evidence_available = (
            reconciliation.trading_status != "DATA_UNAVAILABLE"
            and reconciliation.data_sufficiency != "INSUFFICIENT_EVIDENCE"
        )

        # Use only the narration attached to this report. Never pick up a stale
        # "latest" audio file from an earlier session.
        resolved_audio = None
        downloaded_audio = None
        if audio_url_or_path:
            audio_ref = str(audio_url_or_path).strip()
            if audio_ref.startswith(("https://", "http://")):
                try:
                    with urllib.request.urlopen(audio_ref, timeout=25) as response:
                        audio_bytes = response.read()
                    if not audio_bytes:
                        raise ValueError("empty narration response")
                    with tempfile.NamedTemporaryFile(prefix="nexus_narration_", suffix=".mp3", delete=False) as audio_file:
                        audio_file.write(audio_bytes)
                        downloaded_audio = audio_file.name
                    resolved_audio = downloaded_audio
                except Exception as exc:
                    logger.warning("Could not retrieve narration audio (%s)", type(exc).__name__)
                    return VideoRenderResult(
                        status="VIDEO_RENDER_FAILED",
                        provider="nexus_local_engine",
                        error_message="Narration audio could not be retrieved for this video.",
                    )
            elif os.path.isfile(audio_ref) and os.path.getsize(audio_ref) > 0:
                resolved_audio = os.path.abspath(audio_ref)
            else:
                return VideoRenderResult(
                    status="VIDEO_RENDER_FAILED",
                    provider="nexus_local_engine",
                    error_message="The narration audio file is missing or empty.",
                )

        # Determine duration from audio asset
        duration_sec = 70.0
        if resolved_audio:
            try:
                if shutil.which("ffprobe"):
                    probe = subprocess.run(
                        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", resolved_audio],
                        capture_output=True, text=True, timeout=10,
                    )
                    if probe.returncode == 0 and probe.stdout.strip():
                        duration_sec = max(10.0, float(probe.stdout.strip()))
                else:
                    probe_swift = f'''
import AVFoundation
let url = URL(fileURLWithPath: "{resolved_audio}")
let asset = AVURLAsset(url: url)
print(asset.duration.seconds)
'''
                    res = subprocess.run(["swift", "-e", probe_swift], capture_output=True, text=True, timeout=10)
                    dur_str = res.stdout.strip()
                    if dur_str:
                        duration_sec = max(10.0, float(dur_str))
            except Exception as e:
                logger.warning("Could not probe audio duration: %s; using 70.0s", e)

        fps = 15.0
        total_frames = int(duration_sec * fps)
        width, height = 1080, 1920

        # Fonts
        font_h1 = self._resolve_font(60, bold=True)
        font_h2 = self._resolve_font(44, bold=True)
        font_body = self._resolve_font(36, bold=False)
        font_metric = self._resolve_font(80, bold=True)
        font_sub = self._resolve_font(28, bold=False)
        font_badge = self._resolve_font(30, bold=True)

        # Every scene is assembled from reconciled report fields. No synthetic
        # market claims, agent votes, or risk outcomes are added by the renderer.
        journal_accents = [
            (22, 143, 131), (77, 77, 232), (239, 128, 104), (230, 174, 67),
            (25, 138, 102), (77, 77, 232), (22, 143, 131), (239, 128, 104),
        ]
        scene_specs = [
            ("NEXUS MARKET JOURNAL", f"PAPER SESSION · {report_date}", pkg.hook, "SESSION RECAP", [pkg.result_headline, pkg.result_subheadline]),
            ("THE PAPER RESULT", "FROM THE SAVED LEDGER", pkg.result_headline, "SESSION RESULT", [
                pkg.result_subheadline,
                f"Paper trades recorded: {total_trades}" if evidence_available else "Trade count and outcome are not confirmed.",
            ]),
            ("TRADE NOTES", "WHAT THE LEDGER RECORDED", pkg.trade_headline, "TRADE DETAILS", [pkg.trade_subheadline]),
            ("STRATEGY DESKS", "RECORDED STRATEGY ACTIVITY", pkg.agent_headline, "STRATEGY NOTE", [pkg.agent_subheadline]),
            ("RISK & SAFETY", "CHECKS RECORDED FOR THE SESSION", pkg.risk_headline, "SAFETY NOTE", [pkg.risk_subheadline]),
            ("SESSION CONTEXT", "WHAT THE SAVED DATA SHOWS", pkg.why_headline, "CONTEXT", [pkg.why_subheadline]),
            ("LOOKING AHEAD", "NOT A TRADE INSTRUCTION", pkg.next_headline, "NEXT SESSION", [pkg.next_subheadline]),
            ("A NOTE FROM NEXUS", "PAPER TRADING · SIMULATED ONLY", pkg.close_headline, "THE JOURNAL", [
                f"Session covered: {report_date}",
                "Results come from the saved paper ledger." if evidence_available else "Execution evidence could not be confirmed.",
            ]),
        ]
        scenes = [
            {
                "id": idx + 1,
                "title": title,
                "subtitle": subtitle,
                "headline": headline,
                "badge": badge,
                "badge_color": journal_accents[idx],
                "accent": journal_accents[idx],
                "content": [str(line) for line in content if line],
            }
            for idx, (title, subtitle, headline, badge, content) in enumerate(scene_specs)
        ]

        scene_dur = duration_sec / len(scenes)
        scene_images = []
        paper = (248, 245, 237)
        ink = (45, 43, 75)
        muted = (105, 111, 125)
        card = (255, 253, 248)
        border = (227, 221, 207)
        teal = (22, 143, 131)

        for sc in scenes:
            im = Image.new("RGB", (width, height), paper)
            draw = ImageDraw.Draw(im)

            # Warm paper, faint ruled lines, and a taped note echo the Journal cover.
            for y in range(195, 1640, 180):
                draw.line([(80, y), (width - 80, y)], fill=(238, 233, 222), width=1)
            draw.ellipse((720, 145, 1040, 465), outline=(229, 225, 238), width=3)
            draw.ellipse((760, 185, 1000, 425), outline=(237, 232, 221), width=2)
            draw.rounded_rectangle((30, 30, width - 30, height - 30), radius=30, outline=border, width=2)
            tape_x = 430
            draw.polygon([(tape_x, 35), (tape_x + 220, 38), (tape_x + 215, 88), (tape_x - 4, 82)], fill=(241, 139, 121))

            # Running header and session date.
            draw.text((80, 105), "NEXUS MARKET JOURNAL", fill=ink, font=font_sub)
            draw.text((width - 390, 105), report_date, fill=muted, font=font_sub)
            draw.line([(80, 160), (width - 80, 160)], fill=border, width=2)

            # A small paper badge instead of a technical HUD label.
            draw.rounded_rectangle((80, 205, 515, 268), radius=18, fill=(226, 244, 237), outline=(203, 226, 215), width=2)
            draw.text((103, 218), sc["badge"], fill=sc["accent"], font=font_badge)
            draw.text((80, 300), sc["title"], fill=muted, font=font_sub)

            headline_lines = textwrap.wrap(str(sc["headline"]), width=27) or [""]
            draw.multiline_text((80, 365), "\n".join(headline_lines[:3]), fill=ink, font=font_h1, spacing=7)

            # Featured paper card. Only the reconciled session result gets a P&L figure.
            draw.rounded_rectangle((80, 610, width - 80, 835), radius=26, fill=card, outline=border, width=2)
            if sc["id"] == 2:
                if evidence_available:
                    pnl_label = ("+" if net_pnl >= 0 else "−") + f"INR {abs(net_pnl):,.2f}"
                    pnl_color_rgb = (25, 138, 102) if net_pnl > 0 else (216, 91, 84) if net_pnl < 0 else muted
                    draw.text((120, 637), pnl_label, fill=pnl_color_rgb, font=font_metric)
                    draw.text((120, 752), "NET PAPER P&L · SAVED RECONCILIATION", fill=muted, font=font_sub)
                else:
                    draw.text((120, 665), "RESULT UNAVAILABLE", fill=muted, font=font_h2)
                    draw.text((120, 752), "EXECUTION EVIDENCE NOT CONFIRMED", fill=muted, font=font_sub)
            elif sc["id"] == 1:
                session_metric = (
                    f"{total_trades} PAPER TRADE" + ("S" if total_trades != 1 else "") if total_trades
                    else "NO TRADES RECORDED"
                ) if evidence_available else "SESSION DATA UNAVAILABLE"
                draw.text((120, 665), session_metric, fill=ink, font=font_h2)
                draw.text((120, 752), "SIMULATED · FROM THE PAPER LEDGER", fill=muted, font=font_sub)
            else:
                draw.text((120, 665), "PAPER SESSION", fill=sc["accent"], font=font_h2)
                draw.text((120, 752), "SIMULATED · FROM THE SAVED LEDGER", fill=muted, font=font_sub)

            # A note card contains only facts supplied by the daily content package.
            draw.rounded_rectangle((80, 885, width - 80, 1595), radius=26, fill=card, outline=border, width=2)
            draw.text((120, 925), sc["subtitle"], fill=muted, font=font_badge)
            draw.line([(120, 980), (width - 120, 980)], fill=border, width=2)
            start_y = 1035
            for item in sc["content"]:
                wrapped = textwrap.wrap(str(item), width=38) or [""]
                draw.ellipse((124, start_y + 12, 138, start_y + 26), fill=sc["accent"])
                draw.multiline_text((160, start_y), "\n".join(wrapped[:3]), fill=ink, font=font_body, spacing=6)
                start_y += max(90, len(wrapped[:3]) * 52 + 28)
                if start_y > 1500:
                    break

            # Footer makes the paper-only status explicit.
            draw.line([(80, 1680), (width - 80, 1680)], fill=border, width=2)
            draw.text((80, 1720), "SIMULATED PAPER TRADING · NO REAL ORDERS", fill=muted, font=font_sub)

            bgr = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)
            scene_images.append(bgr)

        # Encode frames
        temp_raw_video = f"/tmp/nexus_raw_video_{report_date}.mp4"
        codec_order = ("avc1", "mp4v") if platform.system() == "Darwin" else ("mp4v", "avc1")
        writer = None
        selected_codec = None
        for codec in codec_order:
            fourcc = cv2.VideoWriter_fourcc(*codec)
            candidate = cv2.VideoWriter(temp_raw_video, fourcc, fps, (width, height))
            if candidate.isOpened():
                writer = candidate
                selected_codec = codec
                break
            candidate.release()
            if os.path.exists(temp_raw_video):
                os.remove(temp_raw_video)
        if writer is None:
            if downloaded_audio and os.path.exists(downloaded_audio):
                os.remove(downloaded_audio)
            return VideoRenderResult(
                status="VIDEO_RENDER_FAILED",
                provider="nexus_local_engine",
                error_message="The local video encoder could not be opened.",
            )
        logger.info("Local video writer opened using %s", selected_codec)

        # Small pastel paper scraps drift around the margins, echoing the
        # floating journal notes on the site without covering the session text.
        floating_notes = [
            (43, 520, 0.1, (239, 128, 104)),
            (1037, 820, 1.4, (22, 143, 131)),
            (43, 1240, 2.7, (230, 174, 67)),
            (1037, 1510, 3.8, (77, 77, 232)),
        ]

        for frame_idx in range(total_frames):
            current_time = frame_idx / fps
            scene_idx = min(int(current_time / scene_dur), len(scenes) - 1)
            frame = scene_images[scene_idx].copy()

            # A quiet paper-toned progress rail replaces the synthetic HUD/avatar.
            progress_pct = frame_idx / max(total_frames, 1)
            bar_width = int((width - 160) * progress_pct)
            accent_bgr = tuple(reversed(scenes[scene_idx]["accent"]))
            rail = (207, 221, 227)
            cv2.rectangle(frame, (80, 1800), (width - 80, 1812), rail, -1)
            cv2.rectangle(frame, (80, 1800), (80 + bar_width, 1812), accent_bgr, -1)

            for scene_number in range(len(scenes)):
                dot_x = 80 + int(scene_number * ((width - 160) / (len(scenes) - 1)))
                dot_color = accent_bgr if scene_number <= scene_idx else rail
                cv2.circle(frame, (dot_x, 1840), 6, dot_color, -1)

            floating_layer = frame.copy()
            for base_x, base_y, phase, color_rgb in floating_notes:
                x = int(base_x + math.sin(current_time * 0.72 + phase) * 8)
                y = int(base_y + math.cos(current_time * 0.58 + phase) * 17)
                angle = math.sin(current_time * 0.5 + phase) * 8
                points = cv2.boxPoints(((x, y), (34, 22), angle)).astype(np.int32)
                color_bgr = tuple(reversed(color_rgb))
                cv2.fillConvexPoly(floating_layer, points, color_bgr)
                cv2.polylines(floating_layer, [points], True, (245, 241, 232), 2, cv2.LINE_AA)
                cv2.line(floating_layer, (x - 8, y), (x + 8, y), (255, 253, 248), 2, cv2.LINE_AA)
            frame = cv2.addWeighted(floating_layer, 0.58, frame, 0.42, 0)

            writer.write(frame)

        writer.release()
        if not os.path.exists(temp_raw_video) or os.path.getsize(temp_raw_video) < 1000:
            if downloaded_audio and os.path.exists(downloaded_audio):
                os.remove(downloaded_audio)
            return VideoRenderResult(
                status="VIDEO_RENDER_FAILED",
                provider="nexus_local_engine",
                error_message="The local video encoder produced no usable frames.",
            )

        # Destination paths
        videos_dir = os.path.abspath("web_app/reports/videos")
        os.makedirs(videos_dir, exist_ok=True)
        dated_path = os.path.join(videos_dir, f"nexus_daily_report_{report_date}.mp4")
        latest_path = os.path.join(videos_dir, "nexus_daily_report_latest.mp4")

        # Audio Muxing via ffmpeg (Linux Cloud Runners) or Swift AVFoundation (macOS)
        mux_success = False
        if resolved_audio:
            if not os.path.exists(resolved_audio) or os.path.getsize(resolved_audio) == 0:
                if os.path.exists(temp_raw_video):
                    os.remove(temp_raw_video)
                if downloaded_audio and os.path.exists(downloaded_audio):
                    os.remove(downloaded_audio)
                return VideoRenderResult(
                    status="VIDEO_RENDER_FAILED",
                    provider="nexus_local_engine",
                    error_message="Narration audio disappeared before the MP4 could be assembled.",
                )
            if shutil.which("ffmpeg"):
                try:
                    cmd = [
                        "ffmpeg", "-y", "-i", temp_raw_video, "-i", resolved_audio,
                        "-map", "0:v:0", "-map", "1:a:0",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                        "-shortest", "-movflags", "+faststart", dated_path,
                    ]
                    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    mux_success = os.path.exists(dated_path) and os.path.getsize(dated_path) > 1000
                except Exception as fe:
                    logger.warning("ffmpeg mux failed: %s; falling back to swift if available", fe)

            if not mux_success and shutil.which("swift"):
                swift_muxer = f'''
import Foundation
import AVFoundation

let videoUrl = URL(fileURLWithPath: "{temp_raw_video}")
let audioUrl = URL(fileURLWithPath: "{resolved_audio}")
let outputUrl = URL(fileURLWithPath: "{dated_path}")

let videoAsset = AVURLAsset(url: videoUrl)
let audioAsset = AVURLAsset(url: audioUrl)
let composition = AVMutableComposition()

if let videoTrack = videoAsset.tracks(withMediaType: .video).first,
   let compVideoTrack = composition.addMutableTrack(withMediaType: .video, preferredTrackID: kCMPersistentTrackID_Invalid) {{
    try? compVideoTrack.insertTimeRange(CMTimeRange(start: .zero, duration: videoAsset.duration), of: videoTrack, at: .zero)
}}

if let audioTrack = audioAsset.tracks(withMediaType: .audio).first,
   let compAudioTrack = composition.addMutableTrack(withMediaType: .audio, preferredTrackID: kCMPersistentTrackID_Invalid) {{
    let dur = min(audioAsset.duration.seconds, videoAsset.duration.seconds)
    let time = CMTime(seconds: dur, preferredTimescale: 600)
    try? compAudioTrack.insertTimeRange(CMTimeRange(start: .zero, duration: time), of: audioTrack, at: .zero)
}}

try? FileManager.default.removeItem(at: outputUrl)

if let export = AVAssetExportSession(asset: composition, presetName: AVAssetExportPresetHighestQuality) {{
    export.outputURL = outputUrl
    export.outputFileType = .mp4
    export.shouldOptimizeForNetworkUse = true
    let sema = DispatchSemaphore(value: 0)
    export.exportAsynchronously {{
        sema.signal()
    }}
    sema.wait()
}}
'''
                swift_script_path = f"/tmp/nexus_muxer_{report_date}.swift"
                with open(swift_script_path, "w") as f:
                    f.write(swift_muxer)
                subprocess.run(["swift", swift_script_path], capture_output=True, text=True)
                if os.path.exists(swift_script_path):
                    os.remove(swift_script_path)
                mux_success = os.path.exists(dated_path) and os.path.getsize(dated_path) > 1000

            if mux_success:
                if not shutil.which("ffprobe"):
                    mux_success = False
                else:
                    try:
                        probe = subprocess.run(
                            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name", "-of", "json", dated_path],
                            capture_output=True, text=True, timeout=15,
                        )
                        streams = json.loads(probe.stdout).get("streams", []) if probe.returncode == 0 else []
                        video_stream = next((stream for stream in streams if stream.get("codec_type") == "video"), {})
                        audio_stream = next((stream for stream in streams if stream.get("codec_type") == "audio"), {})
                        mux_success = video_stream.get("codec_name") == "h264" and audio_stream.get("codec_name") == "aac"
                    except Exception:
                        mux_success = False

            if not mux_success:
                if os.path.exists(dated_path):
                    os.remove(dated_path)
                if os.path.exists(temp_raw_video):
                    os.remove(temp_raw_video)
                if downloaded_audio and os.path.exists(downloaded_audio):
                    os.remove(downloaded_audio)
                return VideoRenderResult(
                    status="VIDEO_RENDER_FAILED",
                    provider="nexus_local_engine",
                    latency_ms=int((time.perf_counter() - start_time) * 1000),
                    error_message="Narration could not be muxed and verified; silent video output was blocked.",
                )
        elif os.path.exists(temp_raw_video):
            # Direct renderer calls may create a silent visual preview. The
            # production report pipeline separately requires a successful voice stage.
            shutil.copy2(temp_raw_video, dated_path)

        if os.path.exists(temp_raw_video):
            os.remove(temp_raw_video)
        if downloaded_audio and os.path.exists(downloaded_audio):
            os.remove(downloaded_audio)

        if not os.path.exists(dated_path) or os.path.getsize(dated_path) < 1000:
            return VideoRenderResult(
                status="VIDEO_RENDER_FAILED",
                provider="nexus_local_engine",
                latency_ms=int((time.perf_counter() - start_time) * 1000),
                error_message="The final MP4 was not created successfully.",
            )

        final_duration_sec = duration_sec
        if shutil.which("ffprobe"):
            try:
                duration_probe = subprocess.run(
                    ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", dated_path],
                    capture_output=True, text=True, timeout=15,
                )
                if duration_probe.returncode == 0 and duration_probe.stdout.strip():
                    probed_duration = float(duration_probe.stdout.strip())
                    if probed_duration > 0:
                        final_duration_sec = probed_duration
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                logger.warning("Could not probe final video duration: %s", exc)

        # Create latest symlink/copy
        if os.path.exists(dated_path):
            shutil.copy2(dated_path, latest_path)

        latency_ms = int((time.perf_counter() - start_time) * 1000)
        logger.info("Local video render SUCCEEDED: %s in %dms", dated_path, latency_ms)
        return VideoRenderResult(
            status="SUCCESS",
            render_id=f"LOCAL-VID-{report_date}",
            video_url=f"/reports/videos/nexus_daily_report_{report_date}.mp4",
            duration_seconds=final_duration_sec,
            output_format="mp4",
            provider="nexus_local_engine",
            latency_ms=latency_ms,
            completed_at=datetime.now(timezone.utc).isoformat(),
        )

    def _render_local_thumbnail(
        self,
        content_package: DailyContentPackage,
    ) -> ThumbnailRenderResult:
        """
        Renders a high-CTR 1280x720 16:9 thumbnail locally using Pillow.
        """
        start_time = time.perf_counter()
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError as ie:
            return ThumbnailRenderResult(status="THUMBNAIL_RENDER_FAILED", error_message=str(ie))

        w, h = 1280, 720
        paper = (248, 245, 237)
        ink = (45, 43, 75)
        muted = (105, 111, 125)
        card = (255, 253, 248)
        border = (227, 221, 207)
        raw_accent = str(content_package.thumbnail_accent_color or "#4D4DE8").lstrip("#")
        try:
            accent = tuple(int(raw_accent[i:i + 2], 16) for i in (0, 2, 4))
        except (ValueError, IndexError):
            accent = (77, 77, 232)
        im = Image.new("RGB", (w, h), paper)
        draw = ImageDraw.Draw(im)

        draw.ellipse((890, -95, 1280, 295), outline=(231, 227, 239), width=3)
        draw.ellipse((930, -55, 1240, 255), outline=(237, 232, 221), width=2)
        draw.rounded_rectangle((22, 22, w - 22, h - 22), radius=24, outline=border, width=2)
        draw.polygon([(520, 18), (760, 20), (755, 56), (516, 52)], fill=(241, 139, 121))

        f_head = self._resolve_font(54, bold=True)
        f_sub = self._resolve_font(25, bold=False)
        f_badge = self._resolve_font(22, bold=True)
        f_metric = self._resolve_font(32, bold=True)

        draw.text((60, 58), "NEXUS MARKET JOURNAL", fill=ink, font=f_sub)
        draw.text((960, 58), content_package.report_date, fill=muted, font=f_sub)
        draw.line([(60, 104), (w - 60, 104)], fill=border, width=2)

        badge = content_package.thumbnail_badge_text or "PAPER SESSION"
        draw.rounded_rectangle((60, 135, 430, 184), radius=18, fill=(226, 244, 237), outline=(203, 226, 215), width=2)
        draw.text((80, 148), badge[:34], fill=accent, font=f_badge)

        headline = content_package.thumbnail_headline or "PAPER SESSION RECAP"
        headline_lines = textwrap.wrap(headline, width=25) or [""]
        draw.multiline_text((60, 225), "\n".join(headline_lines[:2]), fill=ink, font=f_head, spacing=5)

        draw.rounded_rectangle((60, 440, w - 60, 590), radius=22, fill=card, outline=border, width=2)
        metric = content_package.thumbnail_subheadline or "Saved paper trading session"
        draw.multiline_text((95, 467), "\n".join(textwrap.wrap(metric, width=48)[:2]), fill=accent, font=f_metric, spacing=4)

        draw.line([(60, 625), (w - 60, 625)], fill=border, width=2)
        draw.text((60, 649), "SIMULATED PAPER TRADING · NO REAL ORDERS", fill=muted, font=f_sub)

        thumbs_dir = os.path.abspath("web_app/reports/thumbnails")
        os.makedirs(thumbs_dir, exist_ok=True)
        report_date = datetime.now().strftime("%Y-%m-%d")
        dated_path = os.path.join(thumbs_dir, f"nexus_daily_thumbnail_{report_date}.jpg")
        latest_path = os.path.join(thumbs_dir, "nexus_daily_thumbnail_latest.jpg")

        im.save(dated_path, quality=95)
        import shutil
        shutil.copy2(dated_path, latest_path)

        latency_ms = int((time.perf_counter() - start_time) * 1000)
        logger.info("Local thumbnail render SUCCEEDED: %s in %dms", dated_path, latency_ms)
        return ThumbnailRenderResult(
            status="SUCCESS",
            render_id=f"LOCAL-THUMB-{report_date}",
            image_url=f"/reports/thumbnails/nexus_daily_thumbnail_{report_date}.jpg",
            template=content_package.thumbnail_template,
            headline=headline,
            latency_ms=latency_ms,
            completed_at=datetime.now(timezone.utc).isoformat(),
        )

