#!/usr/bin/env python3
"""Inspect a PDF and emit route-selection evidence as JSON."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

try:
    import fitz  # type: ignore
except ImportError as exc:  # pragma: no cover - exercised by users without deps
    raise SystemExit(
        "PyMuPDF is required. Install it in an isolated environment with "
        "`python -m pip install PyMuPDF`."
    ) from exc


HAN_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
KANA_RE = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff]")
HANGUL_RE = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7af]")
CYRILLIC_RE = re.compile(r"[\u0400-\u052f]")
LATIN_RE = re.compile(r"[A-Za-z]")
MATH_FONT_RE = re.compile(r"math|symbol|cmmi|cmsy|cmex|tex|italic", re.IGNORECASE)
REFERENCE_HEADINGS = {
    "references",
    "bibliography",
    "works cited",
    "参考文献",
    "参考资料",
}
MARKUP_RE = re.compile(r"<\s*/?\s*(?:sup|sub|style)\b[^>]*>", re.IGNORECASE)
SAFE_URI_SCHEMES = {"http", "https", "mailto"}
LIGHTWEIGHT_MAX_PAGES = 12
LIGHTWEIGHT_MAX_CHARACTERS = 30000


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="surrogatepass")).hexdigest()


def _safe_console() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _rect_area(rect: fitz.Rect) -> float:
    return max(0.0, rect.width) * max(0.0, rect.height)


def _inside_page(
    bbox: list[float], page_rect: fitz.Rect, tolerance: float = 2.0
) -> bool:
    x0, y0, x1, y1 = bbox
    return (
        x0 >= page_rect.x0 - tolerance
        and y0 >= page_rect.y0 - tolerance
        and x1 <= page_rect.x1 + tolerance
        and y1 <= page_rect.y1 + tolerance
    )


def _likely_two_columns(
    blocks: list[dict[str, Any]],
    words: list[tuple[Any, ...]],
    width: float,
    height: float,
) -> bool:
    candidates: list[tuple[float, float, float, float, int]] = []
    for block in blocks:
        if block.get("type") != 0:
            continue
        bbox = block.get("bbox")
        text = "".join(
            span.get("text", "")
            for line in block.get("lines", [])
            for span in line.get("spans", [])
        ).strip()
        if not bbox or len(text) < 20:
            continue
        x0, y0, x1, y1 = map(float, bbox)
        if x1 - x0 > width * 0.72:
            continue
        candidates.append((x0, y0, x1, y1, len(text)))

    left = [item for item in candidates if item[2] <= width * 0.59]
    right = [item for item in candidates if item[0] >= width * 0.41]
    if len(left) >= 2 and len(right) >= 2:
        for l_item in left:
            for r_item in right:
                overlap = min(l_item[3], r_item[3]) - max(l_item[1], r_item[1])
                if overlap > 10:
                    return True

    left_words = 0
    right_words = 0
    gutter_words = 0
    for word in words:
        x0, y0, x1, y1 = map(float, word[:4])
        if y1 < height * 0.08 or y0 > height * 0.94:
            continue
        center = (x0 + x1) / 2
        if center < width * 0.45:
            left_words += 1
        elif center > width * 0.55:
            right_words += 1
        else:
            gutter_words += 1
    word_total = left_words + right_words + gutter_words
    return (
        left_words >= 30
        and right_words >= 30
        and word_total > 0
        and gutter_words / word_total <= 0.12
    )


def _text_block_overlaps(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rectangles: list[tuple[int, fitz.Rect, int]] = []
    for block_index, block in enumerate(blocks):
        if block.get("type") != 0:
            continue
        text = "".join(
            str(span.get("text", ""))
            for line in block.get("lines", [])
            for span in line.get("spans", [])
        ).strip()
        rect = fitz.Rect(block.get("bbox", (0, 0, 0, 0)))
        if len(text) < 3 or rect.is_empty or _rect_area(rect) < 4:
            continue
        rectangles.append((block_index, rect, len(text)))

    overlaps: list[dict[str, Any]] = []
    for left_index in range(len(rectangles)):
        left_id, left_rect, left_chars = rectangles[left_index]
        for right_id, right_rect, right_chars in rectangles[left_index + 1 :]:
            intersection = left_rect & right_rect
            if (
                intersection.is_empty
                or intersection.width < 1
                or intersection.height < 1
            ):
                continue
            ratio = _rect_area(intersection) / max(
                1.0, min(_rect_area(left_rect), _rect_area(right_rect))
            )
            if ratio < 0.12:
                continue
            overlaps.append(
                {
                    "left_block": left_id,
                    "right_block": right_id,
                    "overlap_ratio": round(ratio, 4),
                    "bbox": [round(value, 3) for value in intersection],
                    "left_characters": left_chars,
                    "right_characters": right_chars,
                }
            )
    return overlaps


def _text_span_overlaps(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    spans: list[tuple[int, int, int, fitz.Rect, int]] = []
    for block_index, block in enumerate(blocks):
        if block.get("type") != 0:
            continue
        for line_index, line in enumerate(block.get("lines", [])):
            for span_index, span in enumerate(line.get("spans", [])):
                text = str(span.get("text", "")).strip()
                rect = fitz.Rect(span.get("bbox", (0, 0, 0, 0)))
                if not text or rect.is_empty or _rect_area(rect) < 1:
                    continue
                spans.append((block_index, line_index, span_index, rect, len(text)))

    spans.sort(key=lambda item: (item[3].y0, item[3].x0))
    overlaps: list[dict[str, Any]] = []
    for left_index, left in enumerate(spans):
        left_block, left_line, left_span, left_rect, left_chars = left
        for right in spans[left_index + 1 :]:
            right_block, right_line, right_span, right_rect, right_chars = right
            if right_rect.y0 >= left_rect.y1:
                break
            if left_block == right_block and left_line == right_line:
                continue
            intersection = left_rect & right_rect
            if (
                intersection.is_empty
                or intersection.width < 0.75
                or intersection.height < 0.75
            ):
                continue
            ratio = _rect_area(intersection) / max(
                1.0, min(_rect_area(left_rect), _rect_area(right_rect))
            )
            if ratio < 0.2:
                continue
            overlaps.append(
                {
                    "left": [left_block, left_line, left_span],
                    "right": [right_block, right_line, right_span],
                    "overlap_ratio": round(ratio, 4),
                    "bbox": [round(value, 3) for value in intersection],
                    "left_characters": left_chars,
                    "right_characters": right_chars,
                }
            )
    return overlaps


def _language_counts(text: str) -> tuple[int, int, int, int, int]:
    return (
        len(HAN_RE.findall(text)),
        len(KANA_RE.findall(text)),
        len(HANGUL_RE.findall(text)),
        len(CYRILLIC_RE.findall(text)),
        len(LATIN_RE.findall(text)),
    )


def _language_hint(han: int, kana: int, hangul: int, cyrillic: int, latin: int) -> str:
    total = han + kana + hangul + cyrillic + latin
    if total == 0:
        return "unknown"
    if kana / total >= 0.08:
        return "ja-like"
    if hangul / total >= 0.15:
        return "ko-like"
    if cyrillic / total >= 0.35:
        return "cyrillic-like"
    if han / total >= 0.35:
        return "zh-like"
    if (han + kana + hangul + cyrillic) / total <= 0.08 and latin >= 100:
        return "latin-like"
    return "mixed"


def _normalize_heading(text: str) -> str:
    return re.sub(r"[\s:：.。]+", " ", text).strip().lower()


def inspect_pdf(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(path)

    raw_head = path.read_bytes()[:1024]
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - 4096))
        raw_tail = stream.read()

    document = fitz.open(path)
    if document.needs_pass:
        document.close()
        raise ValueError("PDF is encrypted and requires a password")

    pages: list[dict[str, Any]] = []
    font_xrefs: set[int] = set()
    font_names: set[str] = set()
    unique_image_xrefs: set[int] = set()
    all_uris: list[str] = []
    total_chars = 0
    total_han = 0
    total_kana = 0
    total_hangul = 0
    total_cyrillic = 0
    total_latin = 0
    total_outside_spans = 0
    total_literal_markup = 0
    total_internal_links = 0
    total_invalid_internal_links = 0
    reference_candidates: list[dict[str, Any]] = []

    for page_index, page in enumerate(document):
        page_dict = page.get_text("dict")
        blocks = page_dict.get("blocks", [])
        words = page.get_text("words")
        text_parts: list[str] = []
        text_blocks = 0
        spans = 0
        outside_spans = 0
        math_font_spans = 0
        headings_on_page: list[dict[str, Any]] = []

        for block in blocks:
            if block.get("type") != 0:
                continue
            text_blocks += 1
            block_lines: list[str] = []
            for line in block.get("lines", []):
                line_text = "".join(
                    span.get("text", "") for span in line.get("spans", [])
                )
                if line_text:
                    block_lines.append(line_text)
                for span in line.get("spans", []):
                    spans += 1
                    font = str(span.get("font", ""))
                    if MATH_FONT_RE.search(font):
                        math_font_spans += 1
                    bbox = list(map(float, span.get("bbox", (0, 0, 0, 0))))
                    if not _inside_page(bbox, page.rect):
                        outside_spans += 1
            block_text = "\n".join(block_lines).strip()
            if block_text:
                text_parts.append(block_text)
                bbox = list(map(float, block.get("bbox", (0, 0, 0, 0))))
                if bbox[1] <= page.rect.height * 0.35:
                    for line in block_lines:
                        normalized = _normalize_heading(line)
                        if normalized in REFERENCE_HEADINGS:
                            candidate = {
                                "page": page_index + 1,
                                "heading": line.strip(),
                                "y_ratio": round(bbox[1] / max(page.rect.height, 1), 4),
                            }
                            headings_on_page.append(candidate)
                            reference_candidates.append(candidate)

        page_text = "\n".join(text_parts)
        chars = len(re.sub(r"\s", "", page_text))
        han, kana, hangul, cyrillic, latin = _language_counts(page_text)
        cjk = han + kana + hangul
        formula_chars = len(re.findall(r"[=∑√±×÷≤≥≈∞∫∂∆∇^_]", page_text))
        literal_markup = len(MARKUP_RE.findall(page_text))
        overlaps = _text_block_overlaps(blocks)
        span_overlaps = _text_span_overlaps(blocks)
        text_span_rects = [
            fitz.Rect(span.get("bbox", (0, 0, 0, 0)))
            for block in blocks
            if block.get("type") == 0
            for line in block.get("lines", [])
            for span in line.get("spans", [])
            if str(span.get("text", "")).strip()
        ]

        image_area = 0.0
        image_text_overlap = False
        image_infos = page.get_image_info(xrefs=True)
        for image_info in image_infos:
            bbox = fitz.Rect(image_info.get("bbox", (0, 0, 0, 0))) & page.rect
            image_area += _rect_area(bbox)
            if any(
                not (intersection := (bbox & text_rect)).is_empty
                and _rect_area(intersection)
                / max(1.0, min(_rect_area(bbox), _rect_area(text_rect)))
                >= 0.2
                for text_rect in text_span_rects
            ):
                image_text_overlap = True
            xref = int(image_info.get("xref", 0) or 0)
            if xref > 0:
                unique_image_xrefs.add(xref)
        image_area_ratio = min(1.0, image_area / max(_rect_area(page.rect), 1.0))

        links = page.get_links()
        uris = [str(item.get("uri")) for item in links if item.get("uri")]
        safe_uris = [
            uri for uri in uris if urlsplit(uri).scheme.lower() in SAFE_URI_SCHEMES
        ]
        unsafe_uris = [uri for uri in uris if uri not in safe_uris]
        internal_links = [
            item
            for item in links
            if not item.get("uri") and isinstance(item.get("page"), int)
        ]
        invalid_internal_links = [
            item
            for item in internal_links
            if int(item.get("page", -1)) < 0
            or int(item.get("page", -1)) >= document.page_count
        ]
        all_uris.extend(uris)
        annotation_count = sum(1 for _ in (page.annots() or []))
        drawings = page.get_drawings()
        drawings_count = len(drawings)
        nonwhite_vector_background = False
        for drawing in drawings:
            fill = drawing.get("fill")
            rect_value = drawing.get("rect")
            if not fill or not rect_value:
                continue
            drawing_rect = fitz.Rect(rect_value) & page.rect
            coverage = _rect_area(drawing_rect) / max(_rect_area(page.rect), 1.0)
            red, green, blue = (float(value) for value in fill[:3])
            color_distance_from_white = max(1 - red, 1 - green, 1 - blue)
            overlaps_text = any(
                not (intersection := (drawing_rect & text_rect)).is_empty
                and _rect_area(intersection)
                / max(1.0, min(_rect_area(drawing_rect), _rect_area(text_rect)))
                >= 0.2
                for text_rect in text_span_rects
            )
            if color_distance_from_white >= 0.04 and (
                coverage >= 0.75 or overlaps_text
            ):
                nonwhite_vector_background = True
                break

        for font in document.get_page_fonts(page_index, full=True):
            xref = int(font[0])
            if xref > 0:
                font_xrefs.add(xref)
            if len(font) > 3 and font[3]:
                font_names.add(str(font[3]))

        likely_columns = _likely_two_columns(
            blocks, words, page.rect.width, page.rect.height
        )
        scanned = chars < 80 and image_area_ratio >= 0.55
        image_heavy = image_area_ratio >= 0.35
        formula_signal = formula_chars + math_font_spans
        risk_score = (
            (4 if scanned else 0)
            + (4 if nonwhite_vector_background else 0)
            + (4 if image_text_overlap else 0)
            + (2 if likely_columns else 0)
            + min(4, formula_signal / 8)
            + min(3, drawings_count / 80)
            + min(3, image_area_ratio * 4)
            + min(2, text_blocks / 30)
        )

        pages.append(
            {
                "page": page_index + 1,
                "width_pt": round(page.rect.width, 3),
                "height_pt": round(page.rect.height, 3),
                "characters": chars,
                "cjk_characters": cjk,
                "han_characters": han,
                "kana_characters": kana,
                "hangul_characters": hangul,
                "cyrillic_characters": cyrillic,
                "latin_characters": latin,
                "text_blocks": text_blocks,
                "spans": spans,
                "outside_spans": outside_spans,
                "images": len(image_infos),
                "image_area_ratio": round(image_area_ratio, 4),
                "image_text_overlap": image_text_overlap,
                "drawings": drawings_count,
                "nonwhite_vector_background": nonwhite_vector_background,
                "links": len(links),
                "annotations": annotation_count,
                "external_uris": len(uris),
                "safe_external_uris": len(safe_uris),
                "unsafe_external_uris": len(unsafe_uris),
                "safe_external_uri_hashes": sorted(
                    _sha256_text(uri) for uri in safe_uris
                ),
                "unsafe_external_uri_hashes": sorted(
                    _sha256_text(uri) for uri in unsafe_uris
                ),
                "internal_link_target_pages": sorted(
                    int(item.get("page", -1)) + 1 for item in internal_links
                ),
                "internal_links": len(internal_links),
                "invalid_internal_links": len(invalid_internal_links),
                "likely_two_columns": likely_columns,
                "formula_signal": formula_signal,
                "literal_markup_tokens": literal_markup,
                "overlapping_text_block_pairs": len(overlaps),
                "overlap_examples": overlaps[:50],
                "overlapping_text_span_pairs": len(span_overlaps),
                "span_overlap_examples": span_overlaps[:100],
                "scanned_candidate": scanned,
                "image_heavy": image_heavy,
                "reference_headings": headings_on_page,
                "risk_score": round(risk_score, 3),
            }
        )
        total_chars += chars
        total_han += han
        total_kana += kana
        total_hangul += hangul
        total_cyrillic += cyrillic
        total_latin += latin
        total_outside_spans += outside_spans
        total_literal_markup += literal_markup
        total_internal_links += len(internal_links)
        total_invalid_internal_links += len(invalid_internal_links)

    embedded_fonts = 0
    unembedded_fonts = 0
    for xref in font_xrefs:
        try:
            extracted = document.extract_font(xref)
            if len(extracted) >= 4 and extracted[3]:
                embedded_fonts += 1
            else:
                unembedded_fonts += 1
        except Exception:  # noqa: BLE001 - malformed PDF font metadata varies by backend
            unembedded_fonts += 1

    page_count = len(pages)
    scanned_pages = [item["page"] for item in pages if item["scanned_candidate"]]
    multicolumn_pages = [item["page"] for item in pages if item["likely_two_columns"]]
    formula_pages = [item["page"] for item in pages if item["formula_signal"] >= 3]
    image_heavy_pages = [item["page"] for item in pages if item["image_heavy"]]
    page_covering_image_pages = [
        item["page"] for item in pages if item["image_area_ratio"] >= 0.8
    ]
    nonwhite_vector_background_pages = [
        item["page"] for item in pages if item["nonwhite_vector_background"]
    ]
    image_text_overlap_pages = [
        item["page"] for item in pages if item["image_text_overlap"]
    ]
    risk_pages = [
        item["page"]
        for item in sorted(pages, key=lambda value: value["risk_score"], reverse=True)[
            :5
        ]
    ]

    lightweight_disqualifiers: list[str] = []
    if page_count > LIGHTWEIGHT_MAX_PAGES:
        lightweight_disqualifiers.append(f"page_count>{LIGHTWEIGHT_MAX_PAGES}")
    if total_chars > LIGHTWEIGHT_MAX_CHARACTERS:
        lightweight_disqualifiers.append(
            f"text_characters>{LIGHTWEIGHT_MAX_CHARACTERS}"
        )
    for condition, label in (
        (bool(multicolumn_pages), "multi_column_layout"),
        (bool(formula_pages), "formula_signal"),
        (bool(image_heavy_pages), "image_heavy_pages"),
        (bool(image_text_overlap_pages), "text_over_image"),
        (bool(nonwhite_vector_background_pages), "text_over_nonwhite_vector_fill"),
        (any(item["drawings"] >= 60 for item in pages), "dense_vector_graphics"),
    ):
        if condition:
            lightweight_disqualifiers.append(label)

    if scanned_pages or (
        page_count and len(page_covering_image_pages) * 2 >= page_count
    ):
        route = "scanned_or_hybrid"
    elif lightweight_disqualifiers:
        route = "babeldoc_layout"
    else:
        route = "lightweight_candidate"

    first_reference = reference_candidates[0] if reference_candidates else None
    toc = document.get_toc(simple=True)
    invalid_toc_entries = [
        {"level": int(item[0]), "title": str(item[1]), "page": int(item[2])}
        for item in toc
        if int(item[2]) < 1 or int(item[2]) > document.page_count
    ]
    report = {
        "schema_version": 1,
        "file": {
            "name": path.name,
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "has_pdf_header": raw_head.startswith(b"%PDF-"),
            "has_eof_marker": b"%%EOF" in raw_tail,
            "linearized": b"/Linearized" in raw_head,
        },
        "document": {
            "pdf_version": document.metadata.get("format", ""),
            "page_count": page_count,
            "title": document.metadata.get("title", ""),
            "author": document.metadata.get("author", ""),
            "toc_entries": len(toc),
            "invalid_toc_entries": len(invalid_toc_entries),
            "invalid_toc_examples": invalid_toc_entries[:10],
            "toc_structure": [
                [int(item[0]), int(item[2])] for item in toc if int(item[2]) >= 1
            ],
            "total_characters": total_chars,
            "cjk_characters": total_han + total_kana + total_hangul,
            "han_characters": total_han,
            "kana_characters": total_kana,
            "hangul_characters": total_hangul,
            "cyrillic_characters": total_cyrillic,
            "latin_characters": total_latin,
            "language_hint": _language_hint(
                total_han,
                total_kana,
                total_hangul,
                total_cyrillic,
                total_latin,
            ),
            "unique_fonts": len(font_names),
            "embedded_font_files": embedded_fonts,
            "unembedded_font_files": unembedded_fonts,
            "unique_images": len(unique_image_xrefs),
            "annotation_count": sum(item["links"] for item in pages)
            + sum(item["annotations"] for item in pages),
            "external_uri_count": len(all_uris),
            "unique_external_uris": len(set(all_uris)),
            "safe_external_uri_count": sum(
                item["safe_external_uris"] for item in pages
            ),
            "unsafe_external_uri_count": sum(
                item["unsafe_external_uris"] for item in pages
            ),
            "internal_link_count": total_internal_links,
            "invalid_internal_links": total_invalid_internal_links,
            "outside_spans": total_outside_spans,
            "literal_markup_tokens": total_literal_markup,
            "overlapping_text_block_pairs": sum(
                item["overlapping_text_block_pairs"] for item in pages
            ),
            "overlapping_text_span_pairs": sum(
                item["overlapping_text_span_pairs"] for item in pages
            ),
        },
        "routing": {
            "recommended_route": route,
            "scanned_pages": scanned_pages,
            "likely_two_column_pages": multicolumn_pages,
            "formula_pages": formula_pages,
            "image_heavy_pages": image_heavy_pages,
            "page_covering_image_pages": page_covering_image_pages,
            "nonwhite_vector_background_pages": nonwhite_vector_background_pages,
            "image_text_overlap_pages": image_text_overlap_pages,
            "lightweight_disqualifiers": lightweight_disqualifiers,
            "risk_pages_for_preview": risk_pages,
            "first_reference_heading": first_reference,
        },
        "pages": pages,
    }
    document.close()
    return report


def main() -> int:
    _safe_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help="PDF to inspect")
    parser.add_argument("--json", dest="json_path", type=Path, help="Write JSON report")
    args = parser.parse_args()

    try:
        report = inspect_pdf(args.pdf)
    except Exception as exc:  # noqa: BLE001 - CLI boundary must report parser errors
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json_path:
        args.json_path.parent.mkdir(parents=True, exist_ok=True)
        args.json_path.write_text(payload + "\n", encoding="utf-8")

    routing = report["routing"]
    document = report["document"]
    print(f"file: {report['file']['name']}")
    print(f"sha256: {report['file']['sha256']}")
    print(f"pages: {document['page_count']}")
    print(f"language_hint: {document['language_hint']}")
    print(f"recommended_route: {routing['recommended_route']}")
    print(f"risk_pages_for_preview: {routing['risk_pages_for_preview']}")
    if args.json_path:
        print(f"json: {args.json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
