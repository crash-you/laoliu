#!/usr/bin/env python3
"""Compare source and translated PDFs and write structural QA evidence."""

from __future__ import annotations

import argparse
import json
import sys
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

from pdf_probe import inspect_pdf


def _normalized_source_page(
    output_page: int, output_mode: str, source_indices: list[int]
) -> int | None:
    position = (
        (output_page - 1) // 2 if output_mode == "dual-alternating" else output_page - 1
    )
    if position < 0 or position >= len(source_indices):
        return None
    return source_indices[position] + 1


def _dual_counter_matches(source: Counter[Any], output: Counter[Any]) -> bool:
    if set(source) != set(output):
        return False
    return all(source[key] <= output[key] <= source[key] * 2 for key in source)


def _safe_console() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _full_text(path: Path, pages: list[int] | None = None) -> str:
    document = fitz.open(path)
    try:
        indices = pages if pages is not None else list(range(document.page_count))
        return "\n".join(document[index].get_text("text") for index in indices)
    finally:
        document.close()


def _parse_pages(spec: str | None, page_count: int) -> list[int] | None:
    if not spec:
        return None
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
            selected.update(range(start, end + 1))
        else:
            selected.add(int(token))
    invalid = sorted(page for page in selected if page < 1 or page > page_count)
    if invalid:
        raise ValueError(f"source pages outside 1-{page_count}: {invalid}")
    return [page - 1 for page in sorted(selected)]


def _target_ratio(document: dict[str, Any], language: str) -> float | None:
    han = int(document.get("han_characters", document.get("cjk_characters", 0)))
    kana = int(document.get("kana_characters", 0))
    hangul = int(document.get("hangul_characters", 0))
    cyrillic = int(document.get("cyrillic_characters", 0))
    latin = int(document.get("latin_characters", 0))
    total = han + kana + hangul + cyrillic + latin
    normalized = language.lower()
    if total == 0:
        return 0.0 if int(document.get("total_characters", 0)) > 0 else None
    if normalized.startswith("zh"):
        return han / total
    if normalized.startswith("ja"):
        return (han + kana) / total
    if normalized.startswith("ko"):
        return hangul / total
    if normalized.startswith(("ru", "uk", "bg", "sr", "mk")):
        return cyrillic / total
    if normalized.startswith(("en", "fr", "de", "es", "pt", "it", "nl")):
        return latin / total
    return None


def compare_pdfs(
    source_path: Path,
    output_path: Path,
    expected_language: str,
    protected_terms: list[str],
    forbidden_texts: list[str],
    allow_page_count_change: bool,
    source_pages_spec: str | None,
    require_links: bool,
    require_valid_toc: bool,
    allow_identical: bool,
    output_mode: str,
) -> dict[str, Any]:
    source = inspect_pdf(source_path)
    output = inspect_pdf(output_path)
    failures: list[str] = []
    warnings: list[str] = []

    source_total_pages = source["document"]["page_count"]
    output_pages = output["document"]["page_count"]
    selected_source_indices = _parse_pages(source_pages_spec, source_total_pages)
    source_indices = (
        selected_source_indices
        if selected_source_indices is not None
        else list(range(source_total_pages))
    )
    if output_mode == "dual-alternating":
        output_source_indices = [
            source_index for source_index in source_indices for _ in range(2)
        ]
    else:
        output_source_indices = source_indices
    expected_output_pages = len(output_source_indices)
    if expected_output_pages != output_pages and not allow_page_count_change:
        failures.append(
            f"page_count_changed: expected {expected_output_pages} -> {output_pages}"
        )

    compared_pages = min(expected_output_pages, output_pages)
    geometry_mismatches: list[dict[str, Any]] = []
    blank_output_pages: list[int] = []
    image_count_changes: list[dict[str, Any]] = []
    for index in range(compared_pages):
        source_index = output_source_indices[index]
        source_page = source["pages"][source_index]
        output_page = output["pages"][index]
        expected_width = source_page["width_pt"] * (
            2 if output_mode == "dual-side-by-side" else 1
        )
        width_delta = abs(output_page["width_pt"] - expected_width) / max(
            expected_width, 1
        )
        height_delta = abs(output_page["height_pt"] - source_page["height_pt"]) / max(
            source_page["height_pt"], 1
        )
        if width_delta > 0.01 or height_delta > 0.01:
            geometry_mismatches.append(
                {
                    "page": index + 1,
                    "source_page": source_index + 1,
                    "width_delta_ratio": round(width_delta, 5),
                    "height_delta_ratio": round(height_delta, 5),
                }
            )
        blank_threshold = max(1, min(20, round(source_page["characters"] * 0.1)))
        if (
            source_page["characters"] >= 3
            and output_page["characters"] < blank_threshold
        ):
            blank_output_pages.append(index + 1)
        acceptable_image_counts = {source_page["images"]}
        if output_mode == "dual-side-by-side":
            acceptable_image_counts.add(source_page["images"] * 2)
        if output_page["images"] not in acceptable_image_counts:
            image_count_changes.append(
                {
                    "page": index + 1,
                    "source_page": source_index + 1,
                    "source": source_page["images"],
                    "output": output_page["images"],
                }
            )

    if geometry_mismatches:
        failures.append(f"page_geometry_mismatch: {len(geometry_mismatches)} page(s)")
    if blank_output_pages:
        failures.append(f"blank_output_pages: {blank_output_pages}")
    if output["document"]["outside_spans"]:
        failures.append(
            f"text_spans_outside_page: {output['document']['outside_spans']}"
        )
    if image_count_changes:
        warnings.append(f"image_count_changed: {len(image_count_changes)} page(s)")

    source_links = sum(
        source["pages"][index]["internal_links"]
        + source["pages"][index]["safe_external_uris"]
        for index in source_indices
    )
    output_links = sum(
        item["internal_links"] + item["safe_external_uris"] for item in output["pages"]
    )
    source_external_links = sum(
        source["pages"][index]["safe_external_uris"] for index in source_indices
    )
    output_external_links = output["document"]["safe_external_uri_count"]
    unsafe_output_links = output["document"]["unsafe_external_uri_count"]
    if source_links != output_links and output_mode == "mono":
        message = f"link_count_changed: {source_links} -> {output_links}"
        (failures if require_links else warnings).append(message)
    if unsafe_output_links:
        failures.append(f"unsafe_external_uri_links: {unsafe_output_links}")
    if source_external_links != output_external_links and output_mode == "mono":
        message = (
            "external_uri_count_changed: "
            f"{source_external_links} -> {output_external_links}"
        )
        (failures if require_links else warnings).append(message)

    link_target_mismatch_pages: list[int] = []
    for source_position, source_index in enumerate(source_indices):
        output_indices = (
            [source_position * 2, source_position * 2 + 1]
            if output_mode == "dual-alternating"
            else [source_position]
        )
        output_indices = [index for index in output_indices if index < output_pages]
        source_page = source["pages"][source_index]
        source_uri_targets = Counter(source_page["safe_external_uri_hashes"])
        output_uri_targets: Counter[str] = Counter()
        output_internal_targets: Counter[int] = Counter()
        for output_index in output_indices:
            output_page = output["pages"][output_index]
            output_uri_targets.update(output_page["safe_external_uri_hashes"])
            for output_target in output_page["internal_link_target_pages"]:
                normalized_target = _normalized_source_page(
                    output_target, output_mode, source_indices
                )
                if normalized_target is not None:
                    output_internal_targets[normalized_target] += 1
        source_internal_targets = Counter(source_page["internal_link_target_pages"])
        if output_mode == "mono":
            uri_matches = source_uri_targets == output_uri_targets
            internal_matches = source_internal_targets == output_internal_targets
        else:
            uri_matches = _dual_counter_matches(source_uri_targets, output_uri_targets)
            internal_matches = _dual_counter_matches(
                source_internal_targets, output_internal_targets
            )
        if not uri_matches or not internal_matches:
            link_target_mismatch_pages.append(source_index + 1)

    if link_target_mismatch_pages:
        message = f"link_targets_changed_on_source_pages: {link_target_mismatch_pages}"
        (failures if require_links else warnings).append(message)

    source_toc = source["document"]["toc_entries"]
    output_toc = output["document"]["toc_entries"]
    selected_source_pages = {index + 1 for index in source_indices}
    expected_toc_structure = Counter(
        (int(level), int(page))
        for level, page in source["document"]["toc_structure"]
        if int(page) in selected_source_pages
    )
    output_toc_structure: Counter[tuple[int, int]] = Counter()
    for level, page in output["document"]["toc_structure"]:
        normalized_page = _normalized_source_page(page, output_mode, source_indices)
        if normalized_page is not None:
            output_toc_structure[(int(level), normalized_page)] += 1
    if output_mode == "mono":
        toc_structure_matches = expected_toc_structure == output_toc_structure
    else:
        toc_structure_matches = _dual_counter_matches(
            expected_toc_structure, output_toc_structure
        )
    if not toc_structure_matches:
        message = "toc_structure_or_targets_changed"
        (failures if require_valid_toc else warnings).append(message)
    invalid_toc = output["document"]["invalid_toc_entries"]
    if invalid_toc:
        message = f"invalid_toc_entries: {invalid_toc}"
        (failures if require_valid_toc else warnings).append(message)
    invalid_internal_links = output["document"]["invalid_internal_links"]
    if invalid_internal_links:
        message = f"invalid_internal_links: {invalid_internal_links}"
        (failures if require_links else warnings).append(message)

    source_overlap_count = sum(
        source["pages"][index]["overlapping_text_span_pairs"]
        for index in source_indices
    )
    output_overlap_count = output["document"]["overlapping_text_span_pairs"]
    new_or_worsened_overlaps: list[dict[str, Any]] = []
    for output_index in range(compared_pages):
        source_index = output_source_indices[output_index]
        source_regions = source["pages"][source_index]["span_overlap_examples"]
        for output_region in output["pages"][output_index]["span_overlap_examples"]:
            output_bbox = list(output_region["bbox"])
            comparison_bbox = list(output_bbox)
            source_width = source["pages"][source_index]["width_pt"]
            if (
                output_mode == "dual-side-by-side"
                and (comparison_bbox[0] + comparison_bbox[2]) / 2 > source_width
            ):
                comparison_bbox[0] -= source_width
                comparison_bbox[2] -= source_width
            output_center = (
                (comparison_bbox[0] + comparison_bbox[2]) / 2,
                (comparison_bbox[1] + comparison_bbox[3]) / 2,
            )
            candidates: list[dict[str, Any]] = []
            for source_region in source_regions:
                source_bbox = source_region["bbox"]
                source_center = (
                    (source_bbox[0] + source_bbox[2]) / 2,
                    (source_bbox[1] + source_bbox[3]) / 2,
                )
                if (
                    abs(output_center[0] - source_center[0]) <= 4
                    and abs(output_center[1] - source_center[1]) <= 4
                ):
                    candidates.append(source_region)
            if not candidates:
                new_or_worsened_overlaps.append(
                    {
                        "output_page": output_index + 1,
                        "source_page": source_index + 1,
                        "reason": "new_region",
                        "bbox": output_bbox,
                        "output_ratio": output_region["overlap_ratio"],
                    }
                )
                continue
            source_ratio = max(item["overlap_ratio"] for item in candidates)
            output_ratio = output_region["overlap_ratio"]
            if output_ratio > source_ratio + 0.12 and output_ratio > source_ratio * 1.2:
                new_or_worsened_overlaps.append(
                    {
                        "output_page": output_index + 1,
                        "source_page": source_index + 1,
                        "reason": "worsened_ratio",
                        "bbox": output_bbox,
                        "source_ratio": source_ratio,
                        "output_ratio": output_ratio,
                    }
                )
    if new_or_worsened_overlaps:
        failures.append(
            f"new_or_worsened_text_span_overlaps: {len(new_or_worsened_overlaps)}"
        )

    source_markup = sum(
        source["pages"][index]["literal_markup_tokens"] for index in source_indices
    )
    output_markup = output["document"]["literal_markup_tokens"]
    if output_markup > source_markup:
        failures.append(
            f"literal_markup_tokens_added: {source_markup} -> {output_markup}"
        )

    if output["document"]["unembedded_font_files"]:
        warnings.append(
            f"unembedded_font_files: {output['document']['unembedded_font_files']}"
        )

    if source["file"]["sha256"] == output["file"]["sha256"]:
        message = "source_and_output_sha256_are_identical"
        (warnings if allow_identical else failures).append(message)

    output_text = _full_text(output_path)
    source_text = _full_text(source_path, source_indices)
    terminology: list[dict[str, Any]] = []
    for term in protected_terms:
        source_count = source_text.count(term)
        output_count = output_text.count(term)
        item = {
            "term": term,
            "source_count": source_count,
            "output_count": output_count,
        }
        terminology.append(item)
        if source_count > 0 and output_count == 0:
            failures.append(f"protected_term_missing: {term}")
        elif source_count > 0 and output_count < source_count:
            failures.append(
                f"protected_term_count_reduced: {term} {source_count} -> {output_count}"
            )

    forbidden_hits: list[dict[str, Any]] = []
    for text in forbidden_texts:
        count = output_text.count(text)
        if count:
            forbidden_hits.append({"text": text, "count": count})
            failures.append(f"forbidden_text_found: {text} ({count})")

    target_ratio = _target_ratio(output["document"], expected_language)
    if target_ratio is not None:
        normalized = expected_language.lower()
        minimum = 0.15 if normalized.startswith(("zh", "ja", "ko")) else 0.45
        hard_minimum = 0.03
        if target_ratio < hard_minimum:
            failures.append(
                f"missing_target_language_signal: {target_ratio:.3f} < {hard_minimum:.3f}"
            )
        elif target_ratio < minimum:
            warnings.append(
                f"weak_target_language_signal: {target_ratio:.3f} < {minimum:.3f}"
            )

    status = "FAIL" if failures else "PASS_WITH_WARNINGS" if warnings else "PASS"
    return {
        "schema_version": 1,
        "status": status,
        "source": {
            "name": source["file"]["name"],
            "sha256": source["file"]["sha256"],
            "page_count": source_total_pages,
            "compared_pages": [index + 1 for index in source_indices],
        },
        "output": {
            "name": output["file"]["name"],
            "sha256": output["file"]["sha256"],
            "page_count": output_pages,
            "language_hint": output["document"]["language_hint"],
            "target_language_ratio": None
            if target_ratio is None
            else round(target_ratio, 4),
        },
        "checks": {
            "page_count_equal": expected_output_pages == output_pages,
            "output_mode": output_mode,
            "geometry_mismatches": geometry_mismatches,
            "blank_output_pages": blank_output_pages,
            "image_count_changes": image_count_changes,
            "link_counts": {"source": source_links, "output": output_links},
            "external_uri_counts": {
                "source": source_external_links,
                "output": output_external_links,
            },
            "unsafe_output_uri_links": unsafe_output_links,
            "link_target_mismatch_pages": link_target_mismatch_pages,
            "toc_entries": {"source": source_toc, "output": output_toc},
            "toc_structure_matches": toc_structure_matches,
            "invalid_toc_entries": invalid_toc,
            "invalid_internal_links": invalid_internal_links,
            "overlapping_text_span_pairs": {
                "source": source_overlap_count,
                "output": output_overlap_count,
            },
            "new_or_worsened_text_span_overlaps": new_or_worsened_overlaps,
            "literal_markup_tokens": {
                "source": source_markup,
                "output": output_markup,
            },
            "terminology": terminology,
            "forbidden_text_hits": forbidden_hits,
        },
        "failures": failures,
        "warnings": warnings,
        "visual_review_required": True,
    }


def _to_markdown(report: dict[str, Any]) -> str:
    failures = report["failures"] or ["None"]
    warnings = report["warnings"] or ["None"]
    lines = [
        "# PDF translation QA",
        "",
        f"- Status: `{report['status']}`",
        f"- Source: `{report['source']['name']}`",
        f"- Output: `{report['output']['name']}`",
        f"- Output mode: `{report['checks']['output_mode']}`",
        f"- Page count: {report['source']['page_count']} -> {report['output']['page_count']}",
        f"- Compared source pages: {report['source']['compared_pages']}",
        f"- Output language hint: `{report['output']['language_hint']}`",
        "- Visual review required: yes",
        "",
        "## Failures",
        "",
    ]
    lines.extend(f"- {item}" for item in failures)
    lines.extend(["", "## Warnings", ""])
    lines.extend(f"- {item}" for item in warnings)
    lines.extend(
        [
            "",
            "## Boundary",
            "",
            (
                "This report checks measurable PDF structure. It does not prove semantic "
                "translation accuracy or replace rendered-page inspection."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    _safe_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--expected-language", required=True)
    parser.add_argument("--json", dest="json_path", type=Path)
    parser.add_argument("--markdown", dest="markdown_path", type=Path)
    parser.add_argument("--protect-term", action="append", default=[])
    parser.add_argument("--forbid-text", action="append", default=[])
    parser.add_argument("--allow-page-count-change", action="store_true")
    parser.add_argument(
        "--output-mode",
        choices=("mono", "dual-side-by-side", "dual-alternating"),
        default="mono",
        help="Expected translated PDF layout mode",
    )
    parser.add_argument(
        "--source-pages",
        help="Map selected 1-based source pages to output pages in order, e.g. 8 or 1,4,8",
    )
    parser.add_argument(
        "--require-links",
        action="store_true",
        help="Fail instead of warn when link counts or targets change",
    )
    parser.add_argument(
        "--require-valid-toc",
        action="store_true",
        help="Fail instead of warn when TOC entries change or have invalid targets",
    )
    parser.add_argument(
        "--allow-identical",
        action="store_true",
        help="Allow source and output to have identical SHA-256",
    )
    args = parser.parse_args()

    try:
        report = compare_pdfs(
            args.source,
            args.output,
            args.expected_language,
            args.protect_term,
            args.forbid_text,
            args.allow_page_count_change,
            args.source_pages,
            args.require_links,
            args.require_valid_toc,
            args.allow_identical,
            args.output_mode,
        )
    except Exception as exc:  # noqa: BLE001 - CLI boundary must report PDF errors
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.json_path:
        args.json_path.parent.mkdir(parents=True, exist_ok=True)
        args.json_path.write_text(payload, encoding="utf-8")
    if args.markdown_path:
        args.markdown_path.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_path.write_text(_to_markdown(report), encoding="utf-8")

    print(f"status: {report['status']}")
    for failure in report["failures"]:
        print(f"FAIL: {failure}")
    for warning in report["warnings"]:
        print(f"WARN: {warning}")
    if args.json_path:
        print(f"json: {args.json_path}")
    if args.markdown_path:
        print(f"markdown: {args.markdown_path}")
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
