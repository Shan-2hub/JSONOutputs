import json

from pydantic import ValidationError

from json_outputs.models import Ticket
from json_outputs.service import TraceWriter


def main() -> None:
    schema = Ticket.model_json_schema()
    ticket = Ticket.model_validate(
        {"title": "Login fails", "severity": 4, "tags": ["auth"]},
        strict=True,
    )
    TraceWriter("traces/schema_validation.jsonl").write(
        "schema_validation_succeeded", schema_name="Ticket"
    )
    print("Derived JSON Schema from Ticket:")
    print(json.dumps(schema, indent=2))
    print(f"Validated ticket: {ticket.model_dump_json()}")
    try:
        Ticket.model_validate(
            {"title": "Bad severity", "severity": "5", "tags": []}, strict=True
        )
    except ValidationError as error:
        TraceWriter("traces/schema_validation.jsonl").write(
            "schema_validation_failure",
            failure_type=error.errors(include_input=False)[0]["type"],
        )
        print("Rejected invalid ticket: severity must be an integer.")


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    main()
