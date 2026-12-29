from pydantic import ValidationError

from json_outputs.models import Ticket
from json_outputs.service import TraceWriter


def main() -> None:
    trace = TraceWriter("traces/coercion_validation.jsonl")
    ticket = Ticket.model_validate(
        {"title": "Correct type", "severity": 5, "tags": ["validation"]},
        strict=True,
    )
    trace.write("strict_validation_succeeded")
    print(f"Accepted integer severity: {ticket.severity}")

    try:
        Ticket.model_validate(
            {"title": "String severity", "severity": "5", "tags": []},
            strict=True,
        )
    except ValidationError as error:
        trace.write(
            "coercion_rejected",
            field="severity",
            value_type="string",
            failure_type=error.errors(include_input=False)[0]["type"],
        )
        print('Rejected severity "5" rather than silently coercing it to 5.')


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    main()
