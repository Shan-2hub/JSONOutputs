import argparse

from dotenv import load_dotenv

from json_outputs.service import extract_ticket


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Extract a ticket using strict JSON Schema.")
    parser.add_argument(
        "--text",
        default="The checkout page returns an error for every customer. Mark it urgent.",
    )
    args = parser.parse_args()
    ticket = extract_ticket(args.text)
    print(ticket.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
