#!/usr/bin/env python3
"""Restore missing external URI links when source/output page geometry matches."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

try:
    import fitz  # type: ignore
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "PyMuPDF is required. Install it in an isolated environment with "
        "`python -m pip install PyMuPDF`."
    ) from exc


def _safe_console() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_pages(spec: str | None, page_count: int) -> list[int]:
    if not spec:
        return list(range(page_count))
    selected: set[int] = set()
    for token in spec.split(","):
        token = token.strip()
        if not token:
            continue
        if "-" in token:
            start_text, end_text = token.split("-", 1)
            start = int(start_text) if start_text else 1
            end = int(end_text) if end_text else page_count
            if start > end:
                raise ValueError(f"invalid source page range: {token}")
            selected.update(range(start - 1, end))
        else:
            selected.add(int(token) - 1)
    invalid = sorted(
        index + 1 for index in selected if index < 0 or index >= page_count
    )
    if invalid:
        raise ValueError(f"source pages outside 1-{page_count}: {invalid}")
    return sorted(selected)


def _link_key(rect: fitz.Rect, uri: str) -> tuple[float, float, float, float, str]:
    return (
        round(rect.x0, 2),
        round(rect.y0, 2),
        round(rect.x1, 2),
        round(rect.y1, 2),
        uri,
    )


def restore_links(
    source_path: Path,
    translated_path: Path,
    output_path: Path,
    source_pages_spec: str | None,
    force: bool,
    confirmed_coordinate_match: bool,
) -> dict[str, Any]:
    if output_path.resolve() in {source_path.resolve(), translated_path.resolve()}:
        raise ValueError("output must not overwrite either input PDF")
    if output_path.exists() and not force:
        raise FileExistsError(
            f"output exists: {output_path}; pass --force to replace it"
        )
    if not confirmed_coordinate_match:
        raise ValueError(
            "link rectangles may move during translation; visually compare source/output "
            "coordinates, then pass --confirm-coordinate-match"
        )

    source = fitz.open(source_path)
    translated = fitz.open(translated_path)
    source_indices = _parse_pages(source_pages_spec, source.page_count)
    if len(source_indices) != translated.page_count:
        source.close()
        translated.close()
        raise ValueError(
            "translated page count must equal the selected source page count"
        )

    restored = 0
    already_present = 0
    source_uri_links = 0
    skipped_unsafe_links = 0
    skipped_empty_rectangles = 0
    skipped_schemes: dict[str, int] = {}
    per_page: list[dict[str, int]] = []
    for output_index, source_index in enumerate(source_indices):
        source_page = source[source_index]
        output_page = translated[output_index]
        width_delta = abs(source_page.rect.width - output_page.rect.width) / max(
            source_page.rect.width, 1
        )
        height_delta = abs(source_page.rect.height - output_page.rect.height) / max(
            source_page.rect.height, 1
        )
        if width_delta > 0.01 or height_delta > 0.01:
            source.close()
            translated.close()
            raise ValueError(
                f"page geometry differs for source page {source_index + 1}"
            )

        existing = {
            _link_key(fitz.Rect(link["from"]), str(link["uri"]))
            for link in output_page.get_links()
            if link.get("uri")
        }
        page_restored = 0
        for link in source_page.get_links():
            uri = link.get("uri")
            if not uri:
                continue
            source_uri_links += 1
            scheme = urlsplit(str(uri)).scheme.lower()
            if scheme not in {"http", "https", "mailto"}:
                skipped_unsafe_links += 1
                skipped_schemes[scheme or "missing"] = (
                    skipped_schemes.get(scheme or "missing", 0) + 1
                )
                continue
            rect = fitz.Rect(link["from"])
            if not output_page.get_textbox(rect).strip():
                skipped_empty_rectangles += 1
                continue
            key = _link_key(rect, str(uri))
            if key in existing:
                already_present += 1
                continue
            output_page.insert_link(
                {"kind": fitz.LINK_URI, "from": rect, "uri": str(uri)}
            )
            existing.add(key)
            restored += 1
            page_restored += 1
        per_page.append(
            {
                "source_page": source_index + 1,
                "output_page": output_index + 1,
                "restored": page_restored,
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    translated.save(output_path, garbage=4, deflate=True)
    source.close()
    translated.close()
    return {
        "source": source_path.name,
        "translated": translated_path.name,
        "output": output_path.name,
        "source_sha256": _sha256(source_path),
        "translated_sha256": _sha256(translated_path),
        "output_sha256": _sha256(output_path),
        "source_uri_links": source_uri_links,
        "already_present": already_present,
        "restored": restored,
        "skipped_unsafe_links": skipped_unsafe_links,
        "skipped_empty_rectangles": skipped_empty_rectangles,
        "skipped_schemes": dict(sorted(skipped_schemes.items())),
        "pages": per_page,
    }


def main() -> int:
    _safe_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("translated", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source-pages", help="1-based source pages mapped in order")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--force", action="store_true")
    parser.add_argument(
        "--confirm-coordinate-match",
        action="store_true",
        help="Confirm rendered source/output link rectangles still align with text",
    )
    args = parser.parse_args()

    try:
        report = restore_links(
            args.source,
            args.translated,
            args.output,
            args.source_pages,
            args.force,
            args.confirm_coordinate_match,
        )
    except Exception as exc:  # noqa: BLE001 - CLI boundary must report PDF errors
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(f"output: {args.output}")
    print(f"source_uri_links: {report['source_uri_links']}")
    print(f"already_present: {report['already_present']}")
    print(f"restored: {report['restored']}")
    print(f"skipped_unsafe_links: {report['skipped_unsafe_links']}")
    print(f"skipped_empty_rectangles: {report['skipped_empty_rectangles']}")
    print(f"output_sha256: {report['output_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
