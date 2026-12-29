import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)
from pydantic import ValidationError

from json_outputs.models import Ticket

MAX_REPAIR_ATTEMPTS = 3
MAX_TRANSIENT_RETRIES = 2
MAX_INPUT_CHARS = 6000
MAX_OUTPUT_CHARS = 4000
MAX_COMPLETION_TOKENS = 500
CALL_TIMEOUT_SECONDS = 20
BACKOFF_CAP_SECONDS = 4
TRANSIENT_ERRORS = (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    RateLimitError,
)


class ExtractionError(RuntimeError):
    """Raised when no validated ticket can be extracted."""


class InputBudgetError(ValueError):
    """Raised when a request exceeds the configured input budget."""


class TraceWriter:
    def __init__(self, path: str | Path = "traces/runtime.jsonl") -> None:
        self.path = Path(path)

    def write(self, event: str, **details: Any) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            **details,
        }
        with self.path.open("a", encoding="utf-8") as trace_file:
            trace_file.write(json.dumps(record, sort_keys=True) + "\n")


def _client() -> OpenAI:
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "OPENAI_API_KEY is missing. Add it to .env or your environment."
        )
    return OpenAI(max_retries=0)


def _request(
    client: Any,
    messages: list[dict[str, str]],
    trace: TraceWriter,
    repair_attempt: int,
    sleep: Any,
) -> str:
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    for retry in range(MAX_TRANSIENT_RETRIES + 1):
        started = time.monotonic()
        try:
            response = client.chat.completions.create(
                model=model,
                temperature=0,
                timeout=CALL_TIMEOUT_SECONDS,
                max_completion_tokens=MAX_COMPLETION_TOKENS,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "Ticket",
                        "strict": True,
                        "schema": Ticket.model_json_schema(),
                    },
                },
                messages=messages,
            )
            elapsed_ms = round((time.monotonic() - started) * 1000, 2)
            trace.write(
                "model_call_succeeded",
                model=model,
                repair_attempt=repair_attempt,
                transient_retry=retry,
                latency_ms=elapsed_ms,
            )
            content = response.choices[0].message.content
            if not content or len(content) > MAX_OUTPUT_CHARS:
                trace.write(
                    "output_quarantined",
                    repair_attempt=repair_attempt,
                    reason="empty_or_over_budget",
                )
                raise ExtractionError("Model output was empty or exceeded its budget.")
            return content
        except TRANSIENT_ERRORS as error:
            elapsed_ms = round((time.monotonic() - started) * 1000, 2)
            if isinstance(error, APITimeoutError):
                trace.write(
                    "model_timeout",
                    repair_attempt=repair_attempt,
                    transient_retry=retry,
                    timeout_seconds=CALL_TIMEOUT_SECONDS,
                    latency_ms=elapsed_ms,
                )
            if retry >= MAX_TRANSIENT_RETRIES:
                trace.write(
                    "transient_retries_exhausted",
                    repair_attempt=repair_attempt,
                    retries=MAX_TRANSIENT_RETRIES,
                    error_type=type(error).__name__,
                )
                raise ExtractionError("Model request failed after bounded retries.") from error
            delay = min(0.5 * (2**retry), BACKOFF_CAP_SECONDS)
            trace.write(
                "transient_retry",
                repair_attempt=repair_attempt,
                retry=retry + 1,
                delay_seconds=delay,
                error_type=type(error).__name__,
            )
            sleep(delay)
    raise AssertionError("The bounded transient retry loop exited unexpectedly.")


def extract_ticket(
    text: str,
    *,
    client: Any | None = None,
    trace_path: str | Path = "traces/runtime.jsonl",
    sleep: Any = time.sleep,
) -> Ticket:
    trace = TraceWriter(trace_path)
    if len(text) > MAX_INPUT_CHARS:
        trace.write(
            "budget_rejected",
            input_chars=len(text),
            max_input_chars=MAX_INPUT_CHARS,
        )
        raise InputBudgetError(
            f"Input is {len(text)} characters; limit is {MAX_INPUT_CHARS}."
        )

    model_client = client if client is not None else _client()
    messages = [
        {
            "role": "system",
            "content": (
                "Extract a support ticket. Return only an object matching the "
                "provided JSON Schema. Do not infer a severity outside 1 through 5."
            ),
        },
        {"role": "user", "content": text},
    ]

    for attempt in range(1, MAX_REPAIR_ATTEMPTS + 1):
        raw = _request(model_client, messages, trace, attempt, sleep)
        try:
            ticket = Ticket.model_validate_json(raw, strict=True)
        except ValidationError as error:
            issues = error.errors(include_input=False)
            trace.write(
                "validation_failed",
                repair_attempt=attempt,
                errors=issues,
            )
            if any(issue["type"] == "int_type" for issue in issues):
                trace.write(
                    "coercion_rejected",
                    repair_attempt=attempt,
                    reason="strict_integer_validation",
                )
            if attempt == MAX_REPAIR_ATTEMPTS:
                trace.write(
                    "output_quarantined",
                    repair_attempt=attempt,
                    reason="repair_limit_reached",
                )
                trace.write(
                    "step_limit_reached",
                    max_attempts=MAX_REPAIR_ATTEMPTS,
                    limit_message="maximum_repair_attempts_reached",
                )
                raise ExtractionError(
                    f"Schema repair failed after {MAX_REPAIR_ATTEMPTS} attempts."
                ) from error
            messages.append({"role": "assistant", "content": raw})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "The previous JSON failed schema validation. Correct these "
                        f"errors: {json.dumps(issues)}. Return valid JSON only."
                    ),
                }
            )
            continue

        trace.write("validation_succeeded", repair_attempt=attempt)
        return ticket

    raise AssertionError("The bounded repair loop exited unexpectedly.")
