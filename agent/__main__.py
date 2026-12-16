"""Try tools by hand, without an AI.

PYTHONPATH=engine:api:. python -m agent list
PYTHONPATH=engine:api:. python -m agent run search_location '{"query": "Grove"}'
"""
import json
import logging
import os
import sys

from services import LocalServices

from .tools import build_registry


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.DEBUG if os.getenv("FIELD_DEBUG") == "1" else logging.INFO, stream=sys.stderr)
    registry = build_registry(LocalServices())
    if argv == ["list"]:
        for t in registry.describe():
            print(f"{t['name']}: {t['description']}")
        return 0
    if len(argv) == 3 and argv[0] == "run":
        try:
            arguments = json.loads(argv[2])
        except json.JSONDecodeError as exc:
            print(f"The input is not valid JSON: {exc}", file=sys.stderr)
            return 2
        result = registry.run(argv[1], arguments)
        print(result.model_dump_json(indent=2))
        return 0 if result.status != "error" else 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
