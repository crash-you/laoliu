#!/usr/bin/env python3
"""Create a PDFMathTranslate-compatible glossary CSV."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--target-language", required=True)
    parser.add_argument("--keep", action="append", default=[], metavar="TERM")
    parser.add_argument(
        "--map",
        action="append",
        default=[],
        metavar="SOURCE=TARGET",
        help="Add a source-to-target mapping; split only on the first equals sign",
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if args.output.exists() and not args.force:
        print(
            f"ERROR: output exists: {args.output}; pass --force to replace it",
            file=sys.stderr,
        )
        return 2

    rows: list[tuple[str, str, str]] = []
    seen: dict[str, str] = {}

    for term in args.keep:
        source = term.strip()
        if not source:
            continue
        seen[source] = source

    for mapping in args.map:
        if "=" not in mapping:
            print(f"ERROR: invalid mapping without '=': {mapping}", file=sys.stderr)
            return 2
        source, target = (part.strip() for part in mapping.split("=", 1))
        if not source or not target:
            print(f"ERROR: invalid empty mapping: {mapping}", file=sys.stderr)
            return 2
        if source in seen and seen[source] != target:
            print(f"ERROR: conflicting mappings for {source!r}", file=sys.stderr)
            return 2
        seen[source] = target

    for source, target in seen.items():
        rows.append((source, target, args.target_language))

    if not rows:
        print("ERROR: add at least one --keep or --map entry", file=sys.stderr)
        return 2

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["source", "target", "tgt_lng"])
        writer.writerows(rows)

    print(f"glossary: {args.output}")
    print(f"entries: {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
