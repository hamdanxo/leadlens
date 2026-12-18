"""Command line: `leadlens "message"`, `leadlens -f enquiries.txt`, or `leadlens serve`."""

from __future__ import annotations

import argparse
import json
import sys

from .api import DEFAULT_CATALOGUE
from .extract import extract_lead


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="leadlens", description="Extract structured leads from enquiries.")
    parser.add_argument("text", nargs="?", help='message to parse, or "serve" to start the API')
    parser.add_argument("-f", "--file", help="file with one enquiry per block, blocks separated by a blank line")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    if args.text == "serve":
        import uvicorn
        uvicorn.run("leadlens.api:app", host="0.0.0.0", port=args.port)
        return 0

    if args.file:
        with open(args.file, encoding="utf-8") as handle:
            texts = [block.strip() for block in handle.read().split("\n\n") if block.strip()]
    elif args.text:
        texts = [args.text]
    elif not sys.stdin.isatty():
        texts = [sys.stdin.read()]
    else:
        parser.print_help()
        return 1

    for text in texts:
        lead, engine = extract_lead(text, DEFAULT_CATALOGUE)
        print(json.dumps({"engine": engine, **lead.model_dump(mode="json")}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
