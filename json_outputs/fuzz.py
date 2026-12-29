import json
import re
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from json_outputs.models import Ticket
from json_outputs.service import TraceWriter

FUZZ_CASES = 100


def make_noisy_outputs() -> list[str]:
    cases: list[str] = []
    for index in range(FUZZ_CASES):
        payload: dict[str, Any] = {
            "title": f"Sample issue {index}",
            "severity": 3,
            "tags": ["generated"],
        }
        rendered = json.dumps(payload)
        group = index % 5
        if group == 1:
            rendered = f"```json\n{rendered}\n```"
        elif group == 2:
            rendered = rendered[:-1] + ",}"
        elif group == 3:
            rendered = f"```json\n{rendered[:-1]},}}\n```"
        elif group == 4:
            payload["severity"] = "3"
            rendered = json.dumps(payload)
        cases.append(rendered)
    return cases


def normalize_json_syntax(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    return re.sub(r",\s*([}\]])", r"\1", cleaned)


def _is_valid(raw: str) -> bool:
    try:
        Ticket.model_validate_json(raw, strict=True)
    except ValidationError:
        return False
    return True


def run_fuzz(
    *,
    trace_path: str | Path = "traces/fuzz_results.jsonl",
) -> dict[str, int | float]:
    cases = make_noisy_outputs()
    before_count = sum(_is_valid(raw) for raw in cases)
    after_count = sum(_is_valid(normalize_json_syntax(raw)) for raw in cases)
    results: dict[str, int | float] = {
        "inputs": len(cases),
        "valid_before_repair": before_count,
        "success_rate_before_percent": round(before_count / len(cases) * 100, 2),
        "valid_after_repair": after_count,
        "success_rate_after_percent": round(after_count / len(cases) * 100, 2),
    }
    TraceWriter(trace_path).write("fuzz_measurement", **results)
    return results
