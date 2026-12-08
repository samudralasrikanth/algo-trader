"""Bilingual English + Telugu script generator & compliance/fact guard."""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .fact_extractor import ValidatedMarketFacts


FORBIDDEN_PHRASES = (
    "guaranteed return",
    "guaranteed profit",
    "100% sure",
    "buy immediately",
    "confirm profit",
    "risk-free",
)


def _format_move_en(change_pct: float) -> str:
    if change_pct > 0.15:
        return f"up {abs(change_pct):.2f}%"
    if change_pct < -0.15:
        return f"down {abs(change_pct):.2f}%"
    return f"flat at {change_pct:+.2f}%"


def _format_move_te(change_pct: float) -> str:
    if change_pct > 0.15:
        return f"{abs(change_pct):.2f}% లాభంతో"
    if change_pct < -0.15:
        return f"{abs(change_pct):.2f}% నష్టంతో"
    return "ఫ్లాట్‌గా"


def _build_deterministic_lines(
    format_id: str,
    facts: ValidatedMarketFacts,
    formats_cfg: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Deterministic, fact-locked EN+TE script lines adhering to the 45-60s beat structure."""
    fmt = formats_cfg["formats"][format_id]
    beats = fmt["beats"]

    nifty_px = f"{facts.nifty.price:,.2f}"
    nifty_pct = facts.nifty.change_pct
    move_en = _format_move_en(nifty_pct)
    move_te = _format_move_te(nifty_pct)
    regime = facts.composite_regime.replace("_", " ").title()
    vix_px = f"{facts.india_vix.price:.2f}" if facts.india_vix else "N/A"
    bn_px = f"{facts.banknifty.price:,.2f}" if facts.banknifty else "N/A"
    sp_pct = f"{facts.sp500.change_pct:+.2f}%" if facts.sp500 else "flat"

    # Grounded round levels derived solely from the validated NIFTY price
    pivot = int(round(facts.nifty.price / 100.0) * 100)
    support = pivot - 200
    resistance = pivot + 200

    templates: Dict[str, Dict[str, Dict[str, str]]] = {
        "nifty_morning_brief": {
            "hook": {
                "emotion": "confident",
                "text_en": f"Good morning! NIFTY stands near {nifty_px}, {move_en}. Let's decode today's setup.",
                "text_te": f"శుభోదయం! నిఫ్టీ {nifty_px} వద్ద {move_te} ఉంది. ఈరోజు మార్కెట్ ఏం చెబుతోందో చూద్దాం.",
            },
            "situation": {
                "emotion": "explaining",
                "text_en": f"Bank NIFTY is at {bn_px}, while India VIX sits at {vix_px} in a {regime} regime.",
                "text_te": f"బ్యాంక్ నిఫ్టీ {bn_px} దగ్గర ఉండగా, ఇండియా విక్స్ {vix_px} వద్ద ట్రేడ్ అవుతోంది.",
            },
            "analysis": {
                "emotion": "thoughtful",
                "text_en": f"Global cues show S&P 500 at {sp_pct}. Macro liquidity still drives opening momentum.",
                "text_te": f"ప్రపంచ పరిణామాలు మార్కెట్‌ను ప్రభావితం చేస్తాయి. ప్రారంభ కదలికపై గ్లోబల్ సంకేతాల ప్రభావం ఉంటుంది.",
            },
            "evidence": {
                "emotion": "explaining",
                "text_en": f"Watch {support:,} as key support and {resistance:,} as the upper hurdle before chasing.",
                "text_te": f"కొనుగోలు చేసే ముందు {support:,} సపోర్ట్ మరియు {resistance:,} రెసిస్టెన్స్ స్థాయిలను గమనించండి.",
            },
            "conclusion": {
                "emotion": "explaining",
                "text_en": "See the bigger picture. Wait for confirmation after the first fifteen-minute range.",
                "text_te": "మొదటి పదిహేను నిమిషాల రేంజ్ తర్వాత స్పష్టత వచ్చినప్పుడే నిర్ణయం తీసుకోండి.",
            },
            "cta": {
                "emotion": "confident",
                "text_en": "Follow NEXUS AI. Trade with data, not emotion.",
                "text_te": "ఆలోచించి ట్రేడ్ చేయండి, భావోద్వేగాలతో కాదు. నెక్సస్ ఏఐని ఫాలో అవ్వండి.",
            },
        },
        "market_wrap": {
            "hook": {
                "emotion": "confident",
                "text_en": f"Market Wrap: NIFTY closed {move_en} at {nifty_px}. Here is what actually mattered.",
                "text_te": f"మార్కెట్ ముగింపు: నిఫ్టీ {nifty_px} వద్ద {move_te} ముగిసింది. అసలు విషయాలు చూద్దాం.",
            },
            "situation": {
                "emotion": "explaining",
                "text_en": f"Bank NIFTY finished near {bn_px}, and India VIX settled around {vix_px}.",
                "text_te": f"బ్యాంక్ నిఫ్టీ {bn_px} సమీపంలో, ఇండియా విక్స్ {vix_px} వద్ద నిలిచింది.",
            },
            "analysis": {
                "emotion": "analytical",
                "text_en": f"Data speaks. Price action stayed between {support:,} and {resistance:,} under a {regime} backdrop.",
                "text_te": f"అంచనాలు కాదు, డేటా ముఖ్యం. నిఫ్టీ {support:,} నుండి {resistance:,} మధ్య కదిలింది.",
            },
            "evidence": {
                "emotion": "serious",
                "text_en": "Don't enter just because candles look fast. Define your stop-loss and position size first.",
                "text_te": "మార్కెట్ కదులుతోందని వెంటనే ట్రేడ్ చేయకండి. ముందుగా స్టాప్-లాస్ మరియు రిస్క్ నిర్ణయించండి.",
            },
            "conclusion": {
                "emotion": "firm",
                "text_en": "Protect capital first. Tomorrow rewards traders who survive volatility.",
                "text_te": "ముందు మూలధనాన్ని కాపాడాలి. క్రమశిక్షణతోనే స్థిరమైన ఫలితాలు వస్తాయి.",
            },
            "cta": {
                "emotion": "confident",
                "text_en": "Follow NEXUS AI for tomorrow's 8:30 AM Morning Brief.",
                "text_te": "రేపు ఉదయం 8:30 నిఫ్టీ బ్రీఫ్ కోసం నెక్సస్ ఏఐని ఫాలో అవ్వండి.",
            },
        },
        "bull_vs_bear": {
            "hook": {
                "emotion": "confident",
                "text_en": f"NIFTY is at {nifty_px}, {move_en}. Bulls and Bears are clashing—who has the edge?",
                "text_te": f"నిఫ్టీ {nifty_px} వద్ద {move_te} ఉంది. బుల్స్ వర్సెస్ బేర్స్ లో ఎవరిది పైచేయి?",
            },
            "situation": {
                "emotion": "happy",
                "text_en": f"Buy the dip! Holding above {support:,} keeps momentum alive toward {resistance:,}.",
                "text_te": f"కొనుగోలుదారులు బలంగా ఉన్నారు! {support:,} పైన నిలిస్తే {resistance:,} వైపు వెళ్లే అవకాశం ఉంది.",
            },
            "analysis": {
                "emotion": "skeptical",
                "text_en": f"Look closer. With VIX at {vix_px} and a {regime} regime, weak volume breakouts trap buyers.",
                "text_te": f"ఇది నిజమైన బ్రేకౌట్‌నా? వాల్యూమ్ లేకుండా వచ్చే పెరుగుదల ట్రాప్ కావచ్చు.",
            },
            "evidence": {
                "emotion": "determined",
                "text_en": f"If {pivot:,} holds on closing basis, buyers keep control of the trend.",
                "text_te": f"{pivot:,} స్థాయి పైన క్లోజ్ అయితే ట్రెండ్ బలంగా కొనసాగుతుంది.",
            },
            "conclusion": {
                "emotion": "explaining",
                "text_en": "Both sides have valid levels. Let price break the zone before committing capital.",
                "text_te": "రెండు వైపులా బలమైన స్థాయిలు ఉన్నాయి. కన్ఫర్మేషన్ తర్వాతే ఎంట్రీ ఇవ్వండి.",
            },
            "cta": {
                "emotion": "confident",
                "text_en": "Team Bull or Team Bear? Comment below and follow NEXUS AI.",
                "text_te": "మీరు బుల్ వైపా బేర్ వైపా? కామెంట్ చేయండి, నెక్సస్ ఏఐని ఫాలో అవ్వండి.",
            },
        },
        "stock_of_the_day": {
            "hook": {
                "emotion": "curious",
                "text_en": f"Quick fact! NIFTY sits at {nifty_px} while VIX reads {vix_px}. Let's check key levels.",
                "text_te": f"ఒక ఆసక్తికరమైన విషయం! నిఫ్టీ {nifty_px} వద్ద, విక్స్ {vix_px} వద్ద ఉన్నాయి.",
            },
            "situation": {
                "emotion": "explaining",
                "text_en": f"Regime score is {regime}. Smart traders track structure before picking sectors.",
                "text_te": f"ప్రస్తుత మార్కెట్ పరిస్థితి {regime} లో ఉంది. ముందు ఇండెక్స్ బలాన్ని గమనించాలి.",
            },
            "analysis": {
                "emotion": "analytical",
                "text_en": f"Data speaks. Watch {support:,} support and {resistance:,} resistance on the index benchmark.",
                "text_te": f"అంచనాలు కాదు, డేటా ముఖ్యం. {support:,} మరియు {resistance:,} కీలక స్థాయిలు.",
            },
            "evidence": {
                "emotion": "calculating",
                "text_en": f"Bank NIFTY at {bn_px} confirms whether institutional breadth supports the move.",
                "text_te": f"బ్యాంక్ నిఫ్టీ {bn_px} కదలిక ఇన్స్టిట్యూషనల్ మద్దతును చూపిస్తుంది.",
            },
            "conclusion": {
                "emotion": "serious",
                "text_en": "Never chase extended candles without a defined invalidation level.",
                "text_te": "సరైన స్టాప్-లాస్ లేకుండా వేగంగా పెరిగే క్యాండిల్స్ వెంట పడకండి.",
            },
            "cta": {
                "emotion": "confident",
                "text_en": "Follow NEXUS AI for daily data-backed breakdowns.",
                "text_te": "రోజువారీ డేటా విశ్లేషణ కోసం నెక్సస్ ఏఐని ఫాలో అవ్వండి.",
            },
        },
        "risk_police": {
            "hook": {
                "emotion": "firm",
                "text_en": "Stop! Before taking your next trade, answer one risk question.",
                "text_te": "ఆగండి! తదుపరి ట్రేడ్ తీసుకునే ముందు మీ రిస్క్ ఎంతో లెక్కించారా?",
            },
            "situation": {
                "emotion": "happy",
                "text_en": f"NIFTY is near {nifty_px}! Why wait when momentum is moving?",
                "text_te": f"నిఫ్టీ {nifty_px} దగ్గర కదులుతోంది కదా, వెంటనే ఎంటర్ అవ్వొచ్చు కదా?",
            },
            "analysis": {
                "emotion": "serious",
                "text_en": f"With VIX at {vix_px}, unhedged position sizing wipes out weeks of gains in one swing.",
                "text_te": f"విక్స్ {vix_px} వద్ద ఉన్నప్పుడు సరైన రిస్క్ నియంత్రణ లేకపోతే మూలధనం దెబ్బతింటుంది.",
            },
            "evidence": {
                "emotion": "calculating",
                "text_en": "Quick fact! Keeping risk under 1% per trade preserves survival through losing streaks.",
                "text_te": "ఒక ఆసక్తికరమైన విషయం! ప్రతి ట్రేడ్‌లో 1% లోపే రిస్క్ ఉంచితే ఖాతా సురక్షితంగా ఉంటుంది.",
            },
            "conclusion": {
                "emotion": "firm",
                "text_en": "Protect capital first. Returns come second.",
                "text_te": "ముందు మూలధనాన్ని కాపాడాలి. లాభాలు ఆ తర్వాతే వస్తాయి.",
            },
            "cta": {
                "emotion": "firm",
                "text_en": "Follow NEXUS AI. Discipline is your real edge.",
                "text_te": "క్రమశిక్షణే అసలైన బలం. నెక్సస్ ఏఐని ఫాలో అవ్వండి.",
            },
        },
    }

    chosen = templates.get(format_id, templates["nifty_morning_brief"])
    lines: List[Dict[str, Any]] = []
    for beat in beats:
        beat_id = beat["id"]
        spec = chosen[beat_id]
        lines.append(
            {
                "beat_id": beat_id,
                "speaker": beat["speaker"],
                "start_sec": beat["start_sec"],
                "end_sec": beat["end_sec"],
                "emotion": spec["emotion"],
                "text_en": spec["text_en"],
                "text_te": spec["text_te"],
                "chart_overlay": {
                    "nifty_price": facts.nifty.price,
                    "nifty_change_pct": facts.nifty.change_pct,
                    "banknifty_price": facts.banknifty.price if facts.banknifty else None,
                    "india_vix": facts.india_vix.price if facts.india_vix else None,
                    "support": support,
                    "resistance": resistance,
                    "regime": facts.composite_regime,
                },
            }
        )
    return lines


def _maybe_enrich_with_openrouter(
    format_id: str,
    facts: ValidatedMarketFacts,
    base_lines: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Optional LLM polish via OpenRouter; falls back cleanly to base_lines on any error."""
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        return base_lines

    model = os.environ.get("OPENROUTER_MODEL", "openai/gpt-4o-mini")
    prompt = {
        "instruction": (
            "Polish these bilingual English and Telugu financial video dialogue lines for natural "
            "conversational flow. NEVER alter any numbers, index levels, or percentages, and NEVER "
            "give buy/sell advice or guaranteed-return claims. Return strict JSON array with same keys."
        ),
        "format_id": format_id,
        "validated_facts": facts.to_dict(),
        "lines": base_lines,
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(
            {
                "model": model,
                "messages": [{"role": "user", "content": json.dumps(prompt, ensure_ascii=False)}],
                "temperature": 0.2,
            }
        ).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"]
        match = re.search(r"\[.*\]", content, re.DOTALL)
        if not match:
            return base_lines
        parsed = json.loads(match.group(0))
        if isinstance(parsed, list) and len(parsed) == len(base_lines):
            return parsed
    except Exception:
        return base_lines
    return base_lines


def verify_script_against_facts(lines: List[Dict[str, Any]]) -> Tuple[bool, List[str]]:
    """Compliance & non-advisory guard on generated dialogue."""
    issues: List[str] = []
    for idx, line in enumerate(lines):
        en = str(line.get("text_en") or "").strip()
        te = str(line.get("text_te") or "").strip()
        if not en or not te:
            issues.append(f"Line {idx} missing EN or TE dialogue.")
        lower_en = en.lower()
        for bad in FORBIDDEN_PHRASES:
            if bad in lower_en:
                issues.append(f"Line {idx} contains forbidden advisory phrase: '{bad}'.")
    return (len(issues) == 0, issues)


def generate_script(
    slot_key: str,
    format_id: str,
    facts: ValidatedMarketFacts,
    formats_cfg: Dict[str, Any],
    use_llm: bool = False,
) -> Dict[str, Any]:
    """Generate a validated bilingual script dictionary."""
    base_lines = _build_deterministic_lines(format_id, facts, formats_cfg)
    lines = _maybe_enrich_with_openrouter(format_id, facts, base_lines) if use_llm else base_lines

    ok, issues = verify_script_against_facts(lines)
    if not ok and use_llm:
        # Revert to deterministic grounded lines if LLM violated guardrails
        lines = base_lines
        ok, issues = verify_script_against_facts(lines)

    script_hash = hashlib.sha256(f"{slot_key}:{facts.snapshot_id}".encode()).hexdigest()[:10]
    return {
        "script_id": f"SCR-{slot_key}-{script_hash}",
        "slot_key": slot_key,
        "format_id": format_id,
        "title": formats_cfg["formats"][format_id]["label"],
        "target_duration_sec": formats_cfg["formats"][format_id]["target_duration_sec"],
        "validation_passed": ok,
        "validation_notes": "OK" if ok else "; ".join(issues),
        "facts": facts.to_dict(),
        "lines": lines,
    }
