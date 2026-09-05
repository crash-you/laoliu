#!/usr/bin/env python3
"""Render selected PDF pages to PNG and optionally build a contact sheet."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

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


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_pages(spec: str | None, page_count: int) -> list[int]:
    if not spec:
        selected = {1, page_count, max(1, (page_count + 1) // 2)}
        return sorted(selected)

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
            selected.update(range(start, end + 1))
        else:
            selected.add(int(token))
    invalid = sorted(page for page in selected if page < 1 or page > page_count)
    if invalid:
        raise ValueError(f"page numbers outside 1-{page_count}: {invalid}")
    if not selected:
        raise ValueError("--pages did not select any page")
    return sorted(selected)


def _contact_sheet(images: list[tuple[int, Path]], output: Path, force: bool) -> None:
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("Pillow is required for --contact-sheet") from exc

    if output.exists() and not force:
        raise FileExistsError(f"output exists: {output}; pass --force to replace it")

    columns = min(3, len(images))
    thumb_width = 520
    margin = 24
    label_height = 36
    prepared: list[tuple[int, Image.Image]] = []
    max_cell_height = 0
    for page_number, path in images:
        image = Image.open(path).convert("RGB")
        ratio = thumb_width / image.width
        resized = image.resize((thumb_width, max(1, round(image.height * ratio))))
        prepared.append((page_number, resized))
        max_cell_height = max(max_cell_height, resized.height + label_height)

    rows = math.ceil(len(prepared) / columns)
    canvas = Image.new(
        "RGB",
        (
            columns * thumb_width + (columns + 1) * margin,
            rows * max_cell_height + (rows + 1) * margin,
        ),
        "white",
    )
    draw = ImageDraw.Draw(canvas)
    for index, (page_number, image) in enumerate(prepared):
        row, column = divmod(index, columns)
        x = margin + column * (thumb_width + margin)
        y = margin + row * max_cell_height
        draw.text((x, y), f"p.{page_number}", fill="black")
        canvas.paste(image, (x, y + label_height))
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output)


def main() -> int:
    _safe_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--pages", help="1-based list/ranges, e.g. 1,4,8-10")
    parser.add_argument("--dpi", type=int, default=160)
    parser.add_argument("--contact-sheet", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if args.dpi < 72 or args.dpi > 400:
        print("ERROR: --dpi must be between 72 and 400", file=sys.stderr)
        return 2

    try:
        document = fitz.open(args.pdf)
        pages = _parse_pages(args.pages, document.page_count)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = args.output_dir / "render-manifest.json"
        if manifest_path.exists() and not args.force:
            raise FileExistsError(
                f"output exists: {manifest_path}; pass --force to replace it"
            )
        outputs: list[tuple[int, Path]] = []
        for page_number in pages:
            output = args.output_dir / f"page-{page_number:03d}.png"
            if output.exists() and not args.force:
                raise FileExistsError(
                    f"output exists: {output}; pass --force to replace it"
                )
            pixmap = document[page_number - 1].get_pixmap(dpi=args.dpi, alpha=False)
            pixmap.save(output)
            outputs.append((page_number, output))
        document.close()

        contact = None
        if args.contact_sheet:
            contact = args.output_dir / "contact-sheet.png"
            _contact_sheet(outputs, contact, args.force)

        manifest = {
            "pdf": args.pdf.name,
            "sha256": _sha256(args.pdf),
            "dpi": args.dpi,
            "pages": pages,
            "images": [path.name for _, path in outputs],
            "contact_sheet": contact.name if contact else None,
        }
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except Exception as exc:  # noqa: BLE001 - CLI boundary must report renderer errors
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(f"rendered_pages: {pages}")
    print(f"output_dir: {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
