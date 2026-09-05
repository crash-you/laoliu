#!/usr/bin/env python3
"""Plan and apply reviewed, coordinate-specific PDF text-span repairs."""

from __future__ import annotations

import argparse
import hashlib
import json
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


def _parse_pages(spec: str | None, page_count: int) -> set[int]:
    if not spec:
        return set(range(page_count))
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
                raise ValueError(f"invalid page range: {token}")
            selected.update(range(start - 1, end))
        else:
            selected.add(int(token) - 1)
    invalid = sorted(
        index + 1 for index in selected if index < 0 or index >= page_count
    )
    if invalid:
        raise ValueError(f"pages outside 1-{page_count}: {invalid}")
    return selected


def _color_tuple(color: int) -> tuple[float, float, float]:
    red, green, blue = fitz.sRGB_to_rgb(color)
    return red / 255.0, green / 255.0, blue / 255.0


def _load_replacements(path: Path) -> dict[str, str]:
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict) or not payload:
        raise ValueError("replacement file must be a non-empty JSON object")
    replacements: dict[str, str] = {}
    for source, target in payload.items():
        if not isinstance(source, str) or not isinstance(target, str):
            raise TypeError("every replacement key and value must be a string")
        source = source.strip()
        target = target.strip()
        if not source or not target:
            raise ValueError("replacement keys and values must not be empty")
        replacements[source] = target
    return replacements


def _iter_spans(page: fitz.Page) -> list[dict[str, Any]]:
    spans: list[dict[str, Any]] = []
    for block in page.get_text("dict").get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = str(span.get("text", "")).strip()
                if not text:
                    continue
                spans.append(
                    {
                        "source": text,
                        "bbox": [round(float(value), 3) for value in span["bbox"]],
                        "font_size": round(float(span.get("size", 9.0)), 3),
                        "color": int(span.get("color", 0)),
                    }
                )
    return spans


def create_plan(
    source: Path,
    replacements_path: Path,
    pages_spec: str | None,
    require_all: bool,
    target_language: str,
) -> dict[str, Any]:
    replacements = _load_replacements(replacements_path)
    document = fitz.open(source)
    selected_pages = _parse_pages(pages_spec, document.page_count)
    patches: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    patch_number = 0
    for page_index in sorted(selected_pages):
        for span in _iter_spans(document[page_index]):
            source_text = span["source"]
            if source_text not in replacements:
                continue
            patch_number += 1
            counts[source_text] += 1
            patches.append(
                {
                    "id": f"patch-{patch_number:04d}",
                    "page": page_index + 1,
                    "bbox": span["bbox"],
                    "source": source_text,
                    "target": replacements[source_text],
                    "font_size": span["font_size"],
                    "color": span["color"],
                }
            )
    missing = [source_text for source_text in replacements if counts[source_text] == 0]
    if missing and require_all:
        document.close()
        raise ValueError(f"replacement sources not found: {missing}")
    if not patches:
        document.close()
        raise ValueError("no exact text spans matched the replacement map")
    plan = {
        "schema_version": 1,
        "source": {
            "name": source.name,
            "sha256": _sha256(source),
            "page_count": document.page_count,
        },
        "selected_pages": sorted(index + 1 for index in selected_pages),
        "target_language": target_language,
        "expected_counts": dict(sorted(counts.items())),
        "missing_sources": missing,
        "patches": patches,
    }
    document.close()
    return plan


def _resolve_font_file(requested: Path | None) -> Path | None:
    if requested:
        if not requested.is_file():
            raise FileNotFoundError(f"font file not found: {requested}")
        return requested
    candidate = Path.home() / ".cache" / "babeldoc" / "fonts" / "NotoSans-Regular.ttf"
    return candidate if candidate.is_file() else None


def _select_font(
    patches: list[dict[str, Any]], requested: Path | None, target_language: str
) -> tuple[str, Path | None]:
    characters = {
        character
        for patch in patches
        for character in str(patch["target"])
        if not character.isspace() and ord(character) >= 32
    }
    resolved = _resolve_font_file(requested)
    if resolved:
        font = fitz.Font(fontfile=str(resolved))
        missing = [
            character for character in characters if not font.has_glyph(ord(character))
        ]
        if not missing:
            return "pdftranslatepatch", resolved
        if requested:
            raise ValueError(
                f"selected font cannot encode: {''.join(sorted(missing)[:20])!r}"
            )

    normalized_language = target_language.lower()
    if normalized_language.startswith(("ru", "uk", "bg", "sr", "mk")):
        raise ValueError(
            "Cyrillic patch text requires --font-file with matching glyphs"
        )
    if normalized_language.startswith("ja"):
        font_name = "japan"
    elif normalized_language.startswith("ko"):
        font_name = "korea"
    elif normalized_language.startswith("zh"):
        font_name = "china-s"
    else:
        font_name = "helv"
    font = fitz.Font(fontname=font_name)
    missing = [
        character for character in characters if not font.has_glyph(ord(character))
    ]
    if missing:
        raise ValueError(
            "patch text requires --font-file with matching Unicode coverage: "
            f"{''.join(sorted(missing)[:20])!r}"
        )
    return font_name, None


def _same_bbox(left: list[float], right: list[float], tolerance: float = 0.75) -> bool:
    return all(abs(float(a) - float(b)) <= tolerance for a, b in zip(left, right))


def apply_plan(
    source: Path,
    plan_path: Path,
    output: Path,
    force: bool,
    font_file: Path | None,
) -> dict[str, Any]:
    if source.resolve() == output.resolve():
        raise ValueError("output must not overwrite the source PDF")
    if output.exists() and not force:
        raise FileExistsError(f"output exists: {output}; pass --force to replace it")

    plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
    if plan.get("schema_version") != 1:
        raise ValueError("unsupported patch plan schema_version")
    if plan.get("source", {}).get("sha256") != _sha256(source):
        raise ValueError("source SHA-256 does not match the reviewed patch plan")
    patches = plan.get("patches")
    if not isinstance(patches, list) or not patches:
        raise ValueError("reviewed patch plan contains no patches")
    target_language = str(plan.get("target_language", "")).strip()
    if not target_language:
        raise ValueError("reviewed patch plan is missing target_language")

    actual_counts = Counter(str(patch.get("source", "")) for patch in patches)
    expected_counts = {
        str(key): int(value) for key, value in plan.get("expected_counts", {}).items()
    }
    if dict(sorted(actual_counts.items())) != dict(sorted(expected_counts.items())):
        raise ValueError(
            "patch count does not match expected_counts in the reviewed plan"
        )

    document = fitz.open(source)
    if document.page_count != int(plan.get("source", {}).get("page_count", -1)):
        document.close()
        raise ValueError("source page count does not match the reviewed patch plan")

    seen_ids: set[str] = set()
    seen_locations: set[tuple[Any, ...]] = set()
    by_page: dict[int, list[dict[str, Any]]] = {}
    spans_by_page: dict[int, list[dict[str, Any]]] = {}
    for patch in patches:
        patch_id = str(patch.get("id", ""))
        if not patch_id or patch_id in seen_ids:
            document.close()
            raise ValueError(f"missing or duplicate patch id: {patch_id!r}")
        seen_ids.add(patch_id)
        page_number = int(patch.get("page", 0))
        bbox = patch.get("bbox")
        source_text = str(patch.get("source", ""))
        target_text = str(patch.get("target", ""))
        if page_number < 1 or page_number > document.page_count:
            document.close()
            raise ValueError(f"invalid page for {patch_id}: {page_number}")
        if (
            not isinstance(bbox, list)
            or len(bbox) != 4
            or not source_text
            or not target_text
        ):
            document.close()
            raise ValueError(f"invalid patch fields for {patch_id}")
        location = (page_number, *[round(float(value), 3) for value in bbox])
        if location in seen_locations:
            document.close()
            raise ValueError(f"duplicate patch location for {patch_id}")
        seen_locations.add(location)
        spans = spans_by_page.setdefault(
            page_number, _iter_spans(document[page_number - 1])
        )
        if not any(
            span["source"] == source_text and _same_bbox(span["bbox"], bbox)
            for span in spans
        ):
            document.close()
            raise ValueError(
                f"source span no longer matches reviewed page/bbox for {patch_id}"
            )
        by_page.setdefault(page_number, []).append(patch)

    font_name, resolved_font_file = _select_font(patches, font_file, target_language)
    image_none = getattr(fitz, "PDF_REDACT_IMAGE_NONE", 0)
    graphics_none = getattr(fitz, "PDF_REDACT_LINE_ART_NONE", 0)
    for page_number, page_patches in by_page.items():
        page = document[page_number - 1]
        for patch in page_patches:
            page.add_redact_annot(fitz.Rect(patch["bbox"]), fill=(1, 1, 1))
        page.apply_redactions(images=image_none, graphics=graphics_none)

    overflows: list[dict[str, Any]] = []
    for page_number, page_patches in by_page.items():
        page = document[page_number - 1]
        if resolved_font_file:
            page.insert_font(fontname=font_name, fontfile=str(resolved_font_file))
        for patch in page_patches:
            rect = fitz.Rect(patch["bbox"])
            rect.x0 = max(page.rect.x0, rect.x0 - 0.75)
            rect.y0 = max(page.rect.y0, rect.y0 - 0.75)
            rect.x1 = min(page.rect.x1, rect.x1 + 2.0)
            rect.y1 = min(page.rect.y1, rect.y1 + 1.5)
            original_size = float(patch.get("font_size", 9.0))
            minimum_size = max(3.5, original_size * 0.48)
            size = original_size
            inserted = False
            while size >= minimum_size - 0.01:
                result = page.insert_textbox(
                    rect,
                    str(patch["target"]),
                    fontname=font_name,
                    fontfile=str(resolved_font_file) if resolved_font_file else None,
                    fontsize=size,
                    color=_color_tuple(int(patch.get("color", 0))),
                    align=fitz.TEXT_ALIGN_LEFT,
                    overlay=True,
                )
                if result >= 0:
                    inserted = True
                    patch["applied_font_size"] = round(size, 2)
                    break
                size -= 0.25
            if not inserted:
                overflows.append(
                    {
                        "id": patch["id"],
                        "page": page_number,
                        "bbox": patch["bbox"],
                    }
                )

    if overflows:
        document.close()
        raise ValueError(
            f"{len(overflows)} replacement span(s) overflow. First: {overflows[0]}"
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_output = output.with_name(f".{output.name}.{uuid.uuid4().hex}.partial")
    document.save(temporary_output, garbage=4, deflate=True)
    document.close()
    verification = fitz.open(temporary_output)
    missing_targets: list[dict[str, Any]] = []
    for page_number, page_patches in by_page.items():
        page = verification[page_number - 1]
        for patch in page_patches:
            rect = fitz.Rect(patch["bbox"])
            rect.x0 = max(page.rect.x0, rect.x0 - 0.75)
            rect.y0 = max(page.rect.y0, rect.y0 - 0.75)
            rect.x1 = min(page.rect.x1, rect.x1 + 2.0)
            rect.y1 = min(page.rect.y1, rect.y1 + 1.5)
            target = str(patch["target"])
            if target not in page.get_textbox(rect):
                missing_targets.append(
                    {"id": patch["id"], "page": page_number, "target": target}
                )
    verification.close()
    if missing_targets:
        temporary_output.unlink(missing_ok=True)
        raise ValueError(
            "patched text failed output readback; choose a compatible font. "
            f"First: {missing_targets[0]}"
        )
    temporary_output.replace(output)
    return {
        "source": source.name,
        "source_sha256": _sha256(source),
        "plan": plan_path.name,
        "output": output.name,
        "output_sha256": _sha256(output),
        "pages": sorted(by_page),
        "replacements_applied": len(patches),
        "font_file": resolved_font_file.name if resolved_font_file else None,
    }


def main() -> int:
    _safe_console()
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    plan_parser = subparsers.add_parser("plan")
    plan_parser.add_argument("source", type=Path)
    plan_parser.add_argument("replacements", type=Path)
    plan_parser.add_argument("plan", type=Path)
    plan_parser.add_argument("--pages", help="1-based page list/ranges")
    plan_parser.add_argument("--target-language", required=True)
    plan_parser.add_argument("--require-all", action="store_true")
    plan_parser.add_argument("--force", action="store_true")

    apply_parser = subparsers.add_parser("apply")
    apply_parser.add_argument("source", type=Path)
    apply_parser.add_argument("plan", type=Path)
    apply_parser.add_argument("output", type=Path)
    apply_parser.add_argument("--report", type=Path)
    apply_parser.add_argument("--font-file", type=Path)
    apply_parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    try:
        if args.command == "plan":
            if args.plan.exists() and not args.force:
                raise FileExistsError(
                    f"output exists: {args.plan}; pass --force to replace it"
                )
            plan = create_plan(
                args.source,
                args.replacements,
                args.pages,
                args.require_all,
                args.target_language,
            )
            args.plan.parent.mkdir(parents=True, exist_ok=True)
            args.plan.write_text(
                json.dumps(plan, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            print(f"plan: {args.plan}")
            print(f"patches: {len(plan['patches'])}")
            if plan["missing_sources"]:
                print(f"WARN: replacement sources not found: {plan['missing_sources']}")
            return 0

        report = apply_plan(
            args.source, args.plan, args.output, args.force, args.font_file
        )
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        print(f"output: {args.output}")
        print(f"replacements_applied: {report['replacements_applied']}")
        print(f"output_sha256: {report['output_sha256']}")
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI boundary must report PDF/font errors
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
