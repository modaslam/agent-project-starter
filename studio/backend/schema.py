"""Emit OpenAPI JSON to stdout for checked-in client generation."""

import argparse
import json
from pathlib import Path

from .app import create_app

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    text = json.dumps(create_app(serve_frontend=False).openapi(), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
