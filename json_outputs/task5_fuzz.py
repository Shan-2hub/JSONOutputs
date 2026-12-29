import json

from dotenv import load_dotenv

from json_outputs.fuzz import run_fuzz


def main() -> None:
    load_dotenv()
    print(json.dumps(run_fuzz(), indent=2))


if __name__ == "__main__":
    main()
