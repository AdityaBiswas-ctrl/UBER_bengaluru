"""Provider-agnostic GenAI Copilot for Bengaluru natural-language booking and MLOps diagnostics.

Runs 100% locally with zero API keys by combining Bengaluru zone entity resolution,
live XGBoost feature contributions, and structured drift narration. Automatically upgrades
to live Gemini / OpenAI / Anthropic LLM synthesis when an API key is configured.
"""

from __future__ import annotations

import re
from typing import Any

import httpx
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.services.bengaluru_zones import BENGALURU_ZONES, BengaluruZoneSpec, ZONES_BY_CODE
from backend.app.services.pricing_service import pricing_service

ZONE_ALIASES: list[tuple[str, str]] = [
    ("kempegowda", "BLR-KIA"),
    ("airport", "BLR-KIA"),
    ("kia", "BLR-KIA"),
    ("koramangala", "BLR-KOR"),
    ("indiranagar", "BLR-IND"),
    ("100ft", "BLR-IND"),
    ("whitefield", "BLR-WFD"),
    ("itpl", "BLR-WFD"),
    ("mg road", "BLR-MGR"),
    ("brigade", "BLR-MGR"),
    ("electronic city", "BLR-ECY"),
    ("ecity", "BLR-ECY"),
    ("hsr", "BLR-HSR"),
    ("silk board", "BLR-SLK"),
    ("hebbal", "BLR-HBL"),
    ("yeshwanthpur", "BLR-YPR"),
]

VEHICLE_ALIASES: list[tuple[str, str]] = [
    ("suv", "xl"),
    ("xl", "xl"),
    ("6 seater", "xl"),
    ("sedan", "sedan"),
    ("premier", "sedan"),
    ("auto", "auto"),
    ("rickshaw", "auto"),
    ("mini", "mini"),
    ("cab", "mini"),
    ("go", "mini"),
]


def parse_bengaluru_prompt(prompt: str) -> dict[str, Any]:
    """Extract pickup zone, dropoff zone, vehicle preference, and intent from natural text."""
    text = prompt.lower()
    matched_zones: list[tuple[int, str]] = []
    seen_codes: set[str] = set()

    for alias, code in ZONE_ALIASES:
        pos = text.find(alias)
        if pos != -1 and code not in seen_codes:
            matched_zones.append((pos, code))
            seen_codes.add(code)

    matched_zones.sort(key=lambda item: item[0])

    pickup_code = matched_zones[0][1] if len(matched_zones) >= 1 else None
    dropoff_code = matched_zones[1][1] if len(matched_zones) >= 2 else None

    vehicle_type = "mini"
    for alias, vtype in VEHICLE_ALIASES:
        if re.search(rf"\b{re.escape(alias)}\b", text):
            vehicle_type = vtype
            break

    intent = "quote_and_explain"
    if any(word in text for word in ("why", "surge", "expensive", "high", "reason", "explain")):
        intent = "explain_surge"
    elif any(word in text for word in ("cheap", "save", "budget", "auto", "cheapest")):
        intent = "cheapest_option"

    return {
        "intent": intent,
        "pickup_zone_code": pickup_code,
        "dropoff_zone_code": dropoff_code,
        "vehicle_type": vehicle_type,
    }


def _zone_obj(code: str | None, fallback_code: str) -> BengaluruZoneSpec:
    if code and code in ZONES_BY_CODE:
        return ZONES_BY_CODE[code]
    return ZONES_BY_CODE[fallback_code]


def _compose_local_rider_answer(
    prompt: str,
    parsed: dict[str, Any],
    quote_data: dict[str, Any],
) -> str:
    pickup_name = quote_data["pickup_zone"].name
    dropoff_name = quote_data["dropoff_zone"].name
    surge = quote_data["surge_multiplier"]
    tiers = {t["vehicle_type"]: t for t in quote_data["tiers"]}
    chosen = tiers.get(parsed["vehicle_type"], tiers["mini"])
    cheapest = min(quote_data["tiers"], key=lambda t: t["final_fare_inr"])

    top_drivers = quote_data["feature_contributions"][:3]
    driver_summary = ", ".join(
        f"{item['label']} ({'+' if item['contribution'] >= 0 else ''}{item['contribution']:.2f})"
        for item in top_drivers
    )

    surge_note = (
        f"Dynamic surge is currently **{surge:.2f}x** in {pickup_name} "
        f"(supply/demand ratio `{quote_data['supply_demand_ratio']:.2f}`, "
        f"weather severity `{quote_data['weather_severity']:.2f}`)."
        if surge > 1.05
        else f"Pricing is currently near baseline (**{surge:.2f}x**) in {pickup_name} with healthy driver availability."
    )

    return (
        f"**Route Quote ({pickup_name} -> {dropoff_name})**\n"
        f"- **Estimated Trip**: {quote_data['distance_km']:.1f} km · ~{quote_data['duration_min']:.0f} min\n"
        f"- **{chosen['display_name']}**: **₹{chosen['final_fare_inr']:.0f}** "
        f"(Base ₹{chosen['base_fare_inr']:.0f} × {surge:.2f}x surge, ETA {chosen['eta_min']} min)\n"
        f"- **Why this price?** {surge_note} Top XGBoost feature drivers: {driver_summary}.\n"
        f"- **Budget Tip**: Switch to **{cheapest['display_name']}** for **₹{cheapest['final_fare_inr']:.0f}** "
        f"to save ₹{max(0.0, chosen['final_fare_inr'] - cheapest['final_fare_inr']):.0f}."
    )


async def _call_optional_llm(system_prompt: str, user_prompt: str) -> tuple[str | None, str]:
    """Call configured external LLM if an API key exists; otherwise return None."""
    settings = get_settings()
    provider = settings.llm_provider.lower().strip()

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            if provider == "gemini" and settings.gemini_api_key:
                model = settings.llm_model or "gemini-2.0-flash"
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                    f"?key={settings.gemini_api_key}"
                )
                resp = await client.post(
                    url,
                    json={
                        "contents": [
                            {"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}
                        ]
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return text, f"gemini:{model}"

            if provider == "openai" and settings.openai_api_key:
                model = settings.llm_model or "gpt-4o-mini"
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"], f"openai:{model}"

            if provider == "anthropic" and settings.anthropic_api_key:
                model = settings.llm_model or "claude-3-5-haiku-latest"
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": settings.anthropic_api_key,
                        "anthropic-version": "2023-06-01",
                    },
                    json={
                        "model": model,
                        "max_tokens": 350,
                        "system": system_prompt,
                        "messages": [{"role": "user", "content": user_prompt}],
                    },
                )
                resp.raise_for_status()
                return resp.json()["content"][0]["text"], f"anthropic:{model}"
    except Exception:
        return None, "local-xgboost-explainer"

    return None, "local-xgboost-explainer"


class GenAICopilotService:
    """Orchestrates grounded Bengaluru rider assistance and MLOps drift insights."""

    async def answer_rider(
        self,
        db: Session,
        *,
        prompt: str,
        pickup_zone_code: str | None = None,
        dropoff_zone_code: str | None = None,
        vehicle_type: str | None = None,
    ) -> dict[str, Any]:
        parsed = parse_bengaluru_prompt(prompt)
        resolved_pickup = _zone_obj(
            parsed["pickup_zone_code"] or pickup_zone_code, "BLR-KOR"
        )
        fallback_drop = "BLR-WFD" if resolved_pickup.code != "BLR-WFD" else "BLR-IND"
        resolved_dropoff = _zone_obj(
            parsed["dropoff_zone_code"] or dropoff_zone_code, fallback_drop
        )
        if resolved_dropoff.code == resolved_pickup.code:
            other = next(z for z in BENGALURU_ZONES if z.code != resolved_pickup.code)
            resolved_dropoff = other

        if vehicle_type:
            parsed["vehicle_type"] = vehicle_type

        quote_data = pricing_service.quote(
            db,
            pickup_lat=resolved_pickup.lat,
            pickup_lng=resolved_pickup.lng,
            dropoff_lat=resolved_dropoff.lat,
            dropoff_lng=resolved_dropoff.lng,
            log_prediction=False,
        )

        local_answer = _compose_local_rider_answer(prompt, parsed, quote_data)
        system_prompt = (
            "You are the Bengaluru Uber Ride & Dynamic Pricing Copilot. "
            "Answer concisely in markdown using ONLY the grounded quote metrics provided."
        )
        llm_text, provider_used = await _call_optional_llm(
            system_prompt, f"User prompt: {prompt}\n\nGrounded Context:\n{local_answer}"
        )

        return {
            "answer": llm_text or local_answer,
            "provider_used": provider_used,
            "parsed_intent": {
                **parsed,
                "pickup_zone_code": resolved_pickup.code,
                "dropoff_zone_code": resolved_dropoff.code,
            },
            "suggested_quote": quote_data,
        }

    async def summarize_drift(self, drift_report: dict[str, Any]) -> str:
        drifted_cols = drift_report.get("drifted_columns", [])
        share = drift_report.get("drift_share", 0.0)
        sample_size = drift_report.get("sample_size", 0)

        if drift_report.get("dataset_drifted"):
            local_summary = (
                f"Evidently AI detected distribution drift across {len(drifted_cols)} feature(s) "
                f"({share * 100:.1f}% of monitored columns over {sample_size} live Bengaluru trips): "
                f"{', '.join(drifted_cols)}. "
                "Recommended action: trigger an MLflow retraining run on recent traffic/weather windows "
                "or verify Bengaluru peak-hour congestion spikes."
            )
        else:
            local_summary = (
                f"Evidently AI verified feature distributions are stable ({share * 100:.1f}% drift share "
                f"across {sample_size} live Bengaluru trips). No model retraining required."
            )

        llm_text, _ = await _call_optional_llm(
            "You are an MLOps Engineer summarizing an Evidently AI drift report concisely in 2-3 sentences.",
            local_summary,
        )
        return llm_text or local_summary


copilot_service = GenAICopilotService()
