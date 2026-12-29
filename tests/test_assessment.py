import json
from types import SimpleNamespace

import pytest
from openai import APITimeoutError
from pydantic import ValidationError

from json_outputs.fuzz import run_fuzz
from json_outputs.models import Ticket
from json_outputs.service import (
    ExtractionError,
    InputBudgetError,
    MAX_REPAIR_ATTEMPTS,
    extract_ticket,
)


def fake_client(*responses: str) -> SimpleNamespace:
    iterator = iter(responses)
    calls: list[dict] = []

    def create(**kwargs: dict) -> SimpleNamespace:
        calls.append(kwargs)
        return SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content=next(iterator)))
            ]
        )

    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create)),
        calls=calls,
    )
    return client


def test_task1_schema_is_derived_and_rejects_bad_severity() -> None:
    schema = Ticket.model_json_schema()
    assert schema["properties"]["severity"]["minimum"] == 1
    assert Ticket.model_validate(
        {"title": "valid", "severity": 2, "tags": []}, strict=True
    ).severity == 2
    with pytest.raises(ValidationError):
        Ticket.model_validate(
            {"title": "invalid", "severity": "2", "tags": []}, strict=True
        )


def test_task2_sends_strict_json_schema_and_returns_validated_ticket(tmp_path) -> None:
    client = fake_client('{"title":"Issue","severity":3,"tags":["ui"]}')
    result = extract_ticket("Button is missing.", client=client, trace_path=tmp_path / "trace.jsonl")
    assert result == Ticket(title="Issue", severity=3, tags=["ui"])
    assert client.calls[0]["response_format"]["json_schema"]["strict"] is True
    assert client.calls[0]["timeout"] > 0


def test_task3_repairs_invalid_output_and_never_exceeds_three_attempts(tmp_path) -> None:
    repaired_client = fake_client(
        '{"title":"Issue","severity":"3","tags":[]}',
        '{"title":"Issue","severity":3,"tags":[]}',
    )
    result = extract_ticket(
        "Issue details",
        client=repaired_client,
        trace_path=tmp_path / "repair.jsonl",
        sleep=lambda _: None,
    )
    assert result.severity == 3
    assert len(repaired_client.calls) == 2

    broken_client = fake_client(*(['{"bad":true}'] * MAX_REPAIR_ATTEMPTS))
    with pytest.raises(ExtractionError, match="repair failed"):
        extract_ticket(
            "Issue details",
            client=broken_client,
            trace_path=tmp_path / "failure.jsonl",
            sleep=lambda _: None,
        )
    assert len(broken_client.calls) == MAX_REPAIR_ATTEMPTS
    events = [
        json.loads(line)
        for line in (tmp_path / "failure.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert any(event["event"] == "output_quarantined" for event in events)
    assert events[-1]["event"] == "step_limit_reached"
    assert events[-1]["limit_message"] == "maximum_repair_attempts_reached"


def test_task3_times_out_and_retries_with_bounded_backoff(tmp_path) -> None:
    import httpx

    attempts = 0
    delays: list[float] = []

    def create(**kwargs: dict) -> SimpleNamespace:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise APITimeoutError(request=httpx.Request("POST", "https://api.openai.com"))
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content='{"title":"Issue","severity":3,"tags":[]}'
                    )
                )
            ]
        )

    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    result = extract_ticket(
        "Issue details",
        client=client,
        trace_path=tmp_path / "timeout.jsonl",
        sleep=delays.append,
    )
    assert result.severity == 3
    assert delays == [0.5, 1.0]
    events = [
        json.loads(line)
        for line in (tmp_path / "timeout.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert sum(event["event"] == "model_timeout" for event in events) == 2
    assert sum(event["event"] == "transient_retry" for event in events) == 2


def test_task4_rejects_string_integer_without_coercion() -> None:
    with pytest.raises(ValidationError):
        Ticket.model_validate(
            {"title": "Issue", "severity": "5", "tags": []}, strict=True
        )


def test_task5_measures_100_noisy_inputs_and_improves_after_syntax_repair(tmp_path) -> None:
    results = run_fuzz(trace_path=tmp_path / "fuzz.jsonl")
    assert results["inputs"] == 100
    assert results["success_rate_before_percent"] == 20
    assert results["success_rate_after_percent"] == 80


def test_input_budget_is_rejected_and_traced(tmp_path) -> None:
    with pytest.raises(InputBudgetError):
        extract_ticket("x" * 6001, client=fake_client(), trace_path=tmp_path / "budget.jsonl")
    event = json.loads((tmp_path / "budget.jsonl").read_text(encoding="utf-8"))
    assert event["event"] == "budget_rejected"
