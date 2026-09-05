#!/usr/bin/env python3
"""Build a deterministic, narrowly scoped ZIP for one Agent Skill."""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import zipfile
from pathlib import Path

ALLOWED_ROOT_FILES = {
    "SKILL.md",
    "THIRD_PARTY_NOTICES.md",
    "LICENSE",
    "COPYRIGHT",
    "requirements.txt",
}
ALLOWED_DIRECTORIES = {"agents", "assets", "references", "scripts"}
EXCLUDED_NAMES = {"__pycache__", ".runtime", ".venv", "tmp", "output", "dist"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".log", ".pdf"}
ASSET_SUFFIXES = {".png", ".jpg", ".jpeg", ".ttf", ".otf"}
SENSITIVE_NAME_RE = re.compile(
    r"(?:credential|secret|token|password|private[-_]?key|auth(?:entication)?)",
    re.IGNORECASE,
)
SENSITIVE_CONTENT_PATTERNS = {
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "api_token": re.compile(
        r"(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{16,})"
    ),
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "credential_in_url": re.compile(r"https?://[^/\s:@]+:[^@\s/]+@"),
    "local_windows_absolute_path": re.compile(r"[A-Za-z]:" + r"\\(?![<%])"),
    "local_windows_user_path": re.compile(r"[A-Za-z]:\\" + r"Users\\(?!<|%)[^\\\s]+\\"),
    "local_unix_user_path": re.compile(r"/ho" + r"me/(?!<)[^/\s]+/"),
}


def _safe_console() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _included_files(skill_dir: Path) -> list[Path]:
    files: list[Path] = []
    for path in skill_dir.rglob("*"):
        if path.is_symlink():
            raise ValueError(
                f"symbolic links are not allowed in release packages: "
                f"{path.relative_to(skill_dir).as_posix()}"
            )
        if not path.is_file():
            continue
        relative = path.relative_to(skill_dir)
        if any(
            part in EXCLUDED_NAMES or part.startswith(".") for part in relative.parts
        ):
            continue
        if path.suffix.lower() in EXCLUDED_SUFFIXES:
            continue
        if len(relative.parts) == 1:
            if relative.name not in ALLOWED_ROOT_FILES:
                continue
        else:
            root = relative.parts[0]
            if root not in ALLOWED_DIRECTORIES:
                continue
            if root == "agents" and relative.as_posix() != "agents/openai.yaml":
                continue
            if root == "references" and path.suffix.lower() != ".md":
                continue
            if root == "scripts" and path.suffix.lower() != ".py":
                continue
            if root == "assets" and path.suffix.lower() not in ASSET_SUFFIXES:
                continue
        if SENSITIVE_NAME_RE.search(relative.name):
            continue
        files.append(path)
    return sorted(files, key=lambda item: item.relative_to(skill_dir).as_posix())


def main() -> int:
    _safe_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill_dir", type=Path)
    parser.add_argument("output_zip", type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    skill_dir = args.skill_dir.resolve()
    output_zip = args.output_zip.resolve()
    if not (skill_dir / "SKILL.md").is_file():
        print(f"ERROR: SKILL.md not found under {skill_dir}", file=sys.stderr)
        return 2
    if output_zip.exists() and not args.force:
        print(
            f"ERROR: output exists: {output_zip}; pass --force to replace it",
            file=sys.stderr,
        )
        return 2

    try:
        files = _included_files(skill_dir)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if not files:
        print("ERROR: no files selected for packaging", file=sys.stderr)
        return 2

    unfinished: list[str] = []
    sensitive_findings: list[str] = []
    placeholder_markers = ("[TO" + "DO", "TO" + "DO:")
    for path in files:
        if path.suffix.lower() in {".md", ".yaml", ".yml", ".py", ".txt"}:
            text = path.read_text(encoding="utf-8-sig")
            if any(marker in text for marker in placeholder_markers):
                unfinished.append(path.relative_to(skill_dir).as_posix())
            for finding_name, pattern in SENSITIVE_CONTENT_PATTERNS.items():
                if pattern.search(text):
                    sensitive_findings.append(
                        f"{path.relative_to(skill_dir).as_posix()}: {finding_name}"
                    )
    if unfinished:
        print(f"ERROR: unfinished placeholders: {unfinished}", file=sys.stderr)
        return 2
    if sensitive_findings:
        print(
            f"ERROR: possible secrets or local paths: {sensitive_findings}",
            file=sys.stderr,
        )
        return 2

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(
        output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as archive:
        for path in files:
            relative = path.relative_to(skill_dir).as_posix()
            archive_name = f"{skill_dir.name}/{relative}"
            info = zipfile.ZipInfo(archive_name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(
                info,
                path.read_bytes(),
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            )

    print(f"zip: {output_zip}")
    print(f"files: {len(files)}")
    print(f"sha256: {_sha256(output_zip)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
