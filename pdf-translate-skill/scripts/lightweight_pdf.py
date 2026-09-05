#!/usr/bin/env python3
"""Extract positioned PDF text for Agent translation and apply the filled map."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import sys
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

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


def _dominant(values: list[Any], default: Any) -> Any:
    return Counter(values).most_common(1)[0][0] if values else default


def extract_map(source: Path, target_language: str) -> dict[str, Any]:
    document = fitz.open(source)
    if document.needs_pass:
        document.close()
        raise ValueError("PDF is encrypted and requires a password")

    blocks_out: list[dict[str, Any]] = []
    for page_index, page in enumerate(document):
        page_dict = page.get_text("dict")
        block_index = 0
        for block in page_dict.get("blocks", []):
            if block.get("type") != 0:
                continue
            lines: list[str] = []
            sizes: list[float] = []
            colors: list[int] = []
            fonts: list[str] = []
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                line_text = "".join(str(span.get("text", "")) for span in spans)
                if line_text:
                    lines.append(line_text)
                for span in spans:
                    text = str(span.get("text", ""))
                    weight = max(1, len(text.strip()))
                    sizes.extend([float(span.get("size", 10.0))] * weight)
                    colors.extend([int(span.get("color", 0))] * weight)
                    fonts.extend([str(span.get("font", ""))] * weight)
            source_text = "\n".join(lines).strip()
            if not source_text:
                continue
            block_index += 1
            bbox = [round(float(value), 3) for value in block.get("bbox", (0, 0, 0, 0))]
            blocks_out.append(
                {
                    "id": f"p{page_index + 1:04d}-b{block_index:04d}",
                    "page": page_index + 1,
                    "bbox": bbox,
                    "source_text": source_text,
                    "translation": "",
                    "style_hint": {
                        "font_size": round(statistics.median(sizes), 2)
                        if sizes
                        else 10.0,
                        "font_name": _dominant(fonts, ""),
                        "color": _dominant(colors, 0),
                    },
                }
            )

    result = {
        "schema_version": 1,
        "source": {
            "name": source.name,
            "sha256": _sha256(source),
            "page_count": document.page_count,
        },
        "target_language": target_language,
        "route_contract": {
            "plain_background_required": True,
            "simple_layout_required": True,
            "agent_must_fill_every_translation": True,
        },
        "items": blocks_out,
    }
    document.close()
    return result


def _font_name(target_language: str) -> str:
    normalized = target_language.lower()
    if normalized.startswith("zh"):
        return "china-s"
    if normalized.startswith("ja"):
        return "japan"
    if normalized.startswith("ko"):
        return "korea"
    return "helv"


def _resolve_font_file(requested: Path | None) -> Path | None:
    if requested:
        if not requested.is_file():
            raise FileNotFoundError(f"font file not found: {requested}")
        return requested
    candidate = Path.home() / ".cache" / "babeldoc" / "fonts" / "NotoSans-Regular.ttf"
    return candidate if candidate.is_file() else None


def _validate_glyph_coverage(font: fitz.Font, items: list[dict[str, Any]]) -> None:
    characters = {
        character
        for item in items
        for character in str(item["translation"])
        if not character.isspace() and not ord(character) < 32
    }
    missing = sorted(
        character for character in characters if not font.has_glyph(ord(character))
    )
    if missing:
        preview = "".join(missing[:20])
        raise ValueError(
            f"selected font cannot encode {len(missing)} translated character(s): "
            f"{preview!r}; pass --font-file with suitable Unicode coverage"
        )


def _color_tuple(color: int) -> tuple[float, float, float]:
    red, green, blue = fitz.sRGB_to_rgb(color)
    return red / 255.0, green / 255.0, blue / 255.0


def apply_map(
    source: Path,
    map_path: Path,
    output: Path,
    force: bool,
    font_file: Path | None,
) -> dict[str, Any]:
    if output.resolve() == source.resolve():
        raise ValueError("output must not overwrite the source PDF")
    if output.exists() and not force:
        raise FileExistsError(f"output exists: {output}; pass --force to replace it")

    payload = json.loads(map_path.read_text(encoding="utf-8-sig"))
    if payload.get("schema_version") != 1:
        raise ValueError("unsupported map schema_version")
    expected_hash = payload.get("source", {}).get("sha256")
    actual_hash = _sha256(source)
    if expected_hash != actual_hash:
        raise ValueError("source SHA-256 does not match the extraction map")

    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("translation map contains no items")

    missing = [
        item.get("id", "<unknown>")
        for item in items
        if not str(item.get("translation", "")).strip()
    ]
    if missing:
        preview = ", ".join(missing[:10])
        suffix = " ..." if len(missing) > 10 else ""
        raise ValueError(
            f"translation is empty for {len(missing)} item(s): {preview}{suffix}"
        )

    target_language = str(payload.get("target_language", ""))
    resolved_font_file = _resolve_font_file(font_file)
    if resolved_font_file:
        font_name = "agenttranslation"
        coverage_font = fitz.Font(fontfile=str(resolved_font_file))
        try:
            _validate_glyph_coverage(coverage_font, items)
        except ValueError:
            if font_file:
                raise
            resolved_font_file = None
    else:
        coverage_font = None
    if not resolved_font_file:
        font_name = _font_name(target_language)
        coverage_font = fitz.Font(fontname=font_name)
    _validate_glyph_coverage(coverage_font, items)

    document = fitz.open(source)
    if document.page_count != payload.get("source", {}).get("page_count"):
        document.close()
        raise ValueError("source page count does not match the extraction map")

    by_page: dict[int, list[dict[str, Any]]] = {}
    seen_ids: set[str] = set()
    for item in items:
        item_id = str(item.get("id", ""))
        if not item_id or item_id in seen_ids:
            document.close()
            raise ValueError(f"missing or duplicate item id: {item_id!r}")
        seen_ids.add(item_id)
        page_number = int(item.get("page", 0))
        if page_number < 1 or page_number > document.page_count:
            document.close()
            raise ValueError(f"invalid page for {item_id}: {page_number}")
        bbox = item.get("bbox")
        if not isinstance(bbox, list) or len(bbox) != 4:
            document.close()
            raise ValueError(f"invalid bbox for {item_id}")
        by_page.setdefault(page_number, []).append(item)

    image_none = getattr(fitz, "PDF_REDACT_IMAGE_NONE", 0)
    graphics_none = getattr(fitz, "PDF_REDACT_LINE_ART_NONE", 0)
    for page_number, page_items in by_page.items():
        page = document[page_number - 1]
        for item in page_items:
            rect = fitz.Rect(item["bbox"]) & page.rect
            page.add_redact_annot(rect, fill=(1, 1, 1))
        page.apply_redactions(images=image_none, graphics=graphics_none)

    overflows: list[dict[str, Any]] = []
    for page_number, page_items in by_page.items():
        page = document[page_number - 1]
        if resolved_font_file:
            page.insert_font(fontname=font_name, fontfile=str(resolved_font_file))
        for item in page_items:
            rect = fitz.Rect(item["bbox"])
            rect.y0 = max(page.rect.y0, rect.y0 - 1)
            rect.y1 = min(page.rect.y1, rect.y1 + 2)
            start_size = float(item.get("style_hint", {}).get("font_size", 10.0))
            minimum_size = max(4.0, start_size * 0.45)
            color = _color_tuple(int(item.get("style_hint", {}).get("color", 0)))
            inserted = False
            chosen_size = start_size
            size = start_size
            while size >= minimum_size - 0.01:
                result = page.insert_textbox(
                    rect,
                    str(item["translation"]),
                    fontname=font_name,
                    fontfile=str(resolved_font_file) if resolved_font_file else None,
                    fontsize=size,
                    color=color,
                    align=fitz.TEXT_ALIGN_LEFT,
                    overlay=True,
                )
                if result >= 0:
                    inserted = True
                    chosen_size = size
                    break
                size -= 0.5
            if not inserted:
                overflows.append(
                    {
                        "id": item["id"],
                        "page": page_number,
                        "bbox": item["bbox"],
                        "minimum_font_size": round(minimum_size, 2),
                    }
                )
            item["applied_font_size"] = round(chosen_size, 2) if inserted else None

    if overflows:
        document.close()
        raise ValueError(
            f"{len(overflows)} translated block(s) overflow; switch to the BabelDOC route. "
            f"First: {overflows[0]}"
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_output = output.with_name(f".{output.name}.{uuid.uuid4().hex}.partial")
    document.save(temporary_output, garbage=4, deflate=True)
    document.close()
    verification = fitz.open(temporary_output)
    page_count = verification.page_count
    failed_readback: list[str] = []
    for item in items:
        page = verification[int(item["page"]) - 1]
        rect = fitz.Rect(item["bbox"])
        rect.y0 = max(page.rect.y0, rect.y0 - 1)
        rect.y1 = min(page.rect.y1, rect.y1 + 2)
        target = re.sub(r"\s+", "", str(item["translation"]))
        observed = re.sub(r"\s+", "", page.get_textbox(rect))
        if target not in observed or "�" in observed:
            failed_readback.append(str(item["id"]))
    verification.close()
    if failed_readback:
        temporary_output.unlink(missing_ok=True)
        raise ValueError(
            "translated text failed output readback for item(s): "
            f"{failed_readback[:10]}; choose a compatible font or Route A"
        )
    temporary_output.replace(output)
    return {
        "output": str(output),
        "sha256": _sha256(output),
        "page_count": page_count,
        "items_applied": len(items),
        "overflows": overflows,
        "font_file": str(resolved_font_file) if resolved_font_file else None,
    }


def main() -> int:
    _safe_console()
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    extract_parser = subparsers.add_parser("extract")
    extract_parser.add_argument("source", type=Path)
    extract_parser.add_argument("map", type=Path)
    extract_parser.add_argument("--target-language", required=True)
    extract_parser.add_argument("--force", action="store_true")

    apply_parser = subparsers.add_parser("apply")
    apply_parser.add_argument("source", type=Path)
    apply_parser.add_argument("map", type=Path)
    apply_parser.add_argument("output", type=Path)
    apply_parser.add_argument("--force", action="store_true")
    apply_parser.add_argument(
        "--font-file",
        type=Path,
        help="Use and embed this font; auto-detects BabelDOC Noto Sans cache",
    )
    args = parser.parse_args()

    try:
        if args.command == "extract":
            if args.map.exists() and not args.force:
                raise FileExistsError(
                    f"output exists: {args.map}; pass --force to replace it"
                )
            payload = extract_map(args.source, args.target_language)
            args.map.parent.mkdir(parents=True, exist_ok=True)
            args.map.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            print(f"map: {args.map}")
            print(f"items: {len(payload['items'])}")
            return 0

        report = apply_map(
            args.source, args.map, args.output, args.force, args.font_file
        )
        print(f"output: {report['output']}")
        print(f"sha256: {report['sha256']}")
        print(f"items_applied: {report['items_applied']}")
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI boundary must report library errors
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
