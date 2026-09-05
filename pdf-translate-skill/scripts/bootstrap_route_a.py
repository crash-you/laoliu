#!/usr/bin/env python3
"""Build and audit the tested headless Route A runtime in an isolated folder."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

UPSTREAM_URL = "https://github.com/PDFMathTranslate-next/PDFMathTranslate-next.git"
UPSTREAM_COMMIT = "f8dffcf4c3a33b254391d43514439b975ce8d966"
PIP_AUDIT_VERSION = "2.10.1"
EXPECTED_VERSIONS = {
    "pdf2zh-next": "2.9.0+laoliu.1",
    "babeldoc": "0.6.4",
    "PyMuPDF": "1.28.0",
    "Pillow": "12.3.0",
    "tomlkit": "0.13.3",
}


def _safe_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run(
    command: list[str], *, cwd: Path | None = None, capture: bool = False
) -> subprocess.CompletedProcess[str]:
    print("RUN:", subprocess.list2cmdline(command))
    # Commands use argv lists, and callers resolve executables outside the task workspace.
    return subprocess.run(
        command,
        cwd=cwd,
        check=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=capture,
    )


def _resolve_executable(
    name: str, workspace: Path, explicit: Path | None = None
) -> str:
    discovered = str(explicit) if explicit else shutil.which(name)
    if not discovered:
        raise OSError(f"required executable not found on PATH: {name}")
    candidate = Path(discovered).expanduser()
    if not candidate.is_absolute():
        raise ValueError(f"refusing non-absolute executable resolution: {discovered}")
    resolved = candidate.resolve()
    if resolved == workspace or workspace in resolved.parents:
        raise ValueError(f"refusing executable from task workspace: {resolved}")
    invocation_dir = Path.cwd().resolve()
    if not explicit and (
        resolved == invocation_dir or invocation_dir in resolved.parents
    ):
        raise ValueError(
            f"refusing PATH executable from invocation directory: {resolved}"
        )
    return str(resolved)


def _replace_once(text: str, old: str, new: str) -> str:
    count = text.count(old)
    if count != 1:
        raise ValueError(f"expected exactly one upstream marker, found {count}: {old}")
    return text.replace(old, new, 1)


def patch_pyproject(path: Path) -> None:
    """Apply the reviewed compatibility and headless-only dependency patch."""
    text = path.read_text(encoding="utf-8")
    text = _replace_once(
        text,
        'current_version = "2.9.0"',
        'current_version = "2.9.0+laoliu.1"',
    )
    text = _replace_once(text, 'version = "2.9.0"', 'version = "2.9.0+laoliu.1"')
    text = _replace_once(text, '    "pymupdf<1.25.3",', '    "pymupdf==1.28.0",')
    text = _replace_once(
        text,
        '    "babeldoc>=0.6.2,<0.7.0",',
        '    "babeldoc==0.6.4",',
    )
    text = _replace_once(
        text,
        '    # 5.36 has a bug, webui starts with a white screen\n    "gradio<5.36",\n',
        "",
    )
    text = _replace_once(text, '    "gradio-pdf>=0.0.21",\n', "")
    text = _replace_once(
        text,
        '    "gradio-i18n==0.3.4", # since we have hooked it for language selection\n',
        "",
    )
    text = _replace_once(
        text,
        '    "pyyaml>=6.0.2",',
        '    "Pillow==12.3.0",\n    "tomlkit==0.13.3",\n    "pyyaml>=6.0.2",',
    )
    path.write_text(text, encoding="utf-8", newline="\n")


def patch_runtime_versions(source_dir: Path) -> None:
    for relative in (
        "pdf2zh_next/__init__.py",
        "pdf2zh_next/const.py",
        "pdf2zh_next/main.py",
    ):
        path = source_dir / relative
        text = path.read_text(encoding="utf-8")
        text = _replace_once(
            text, '__version__ = "2.9.0"', '__version__ = "2.9.0+laoliu.1"'
        )
        path.write_text(text, encoding="utf-8", newline="\n")


def _runtime_paths(runtime_dir: Path) -> tuple[Path, Path, Path]:
    if os.name == "nt":
        scripts = runtime_dir / "Scripts"
        return (
            scripts / "python.exe",
            scripts / "pdf2zh_next.exe",
            runtime_dir / "Lib" / "site-packages",
        )
    scripts = runtime_dir / "bin"
    python = scripts / "python"
    query = _run(
        [str(python), "-c", "import site; print(site.getsitepackages()[0])"],
        capture=True,
    )
    return python, scripts / "pdf2zh_next", Path(query.stdout.strip())


def _installed_versions(python: Path) -> dict[str, str]:
    code = (
        "import importlib.metadata as m,json;"
        f"names={list(EXPECTED_VERSIONS)!r};"
        "print(json.dumps({n:m.version(n) for n in names}))"
    )
    result = _run([str(python), "-c", code], capture=True)
    return json.loads(result.stdout.strip())


def main() -> int:
    _safe_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "workspace",
        type=Path,
        help="New or empty task-local folder for source, runtime, and audit evidence",
    )
    parser.add_argument("--python", default="3.13", help="Python version for uv venv")
    parser.add_argument(
        "--source-checkout",
        type=Path,
        help="Optional local Git checkout to clone instead of fetching GitHub",
    )
    parser.add_argument(
        "--skip-audit",
        action="store_true",
        help="Skip pip-audit only when the caller explicitly accepts that gap",
    )
    parser.add_argument("--git-executable", type=Path)
    parser.add_argument("--uv-executable", type=Path)
    parser.add_argument("--uvx-executable", type=Path)
    args = parser.parse_args()

    workspace = args.workspace.resolve()
    if workspace.exists() and any(workspace.iterdir()):
        print(f"ERROR: workspace must be new or empty: {workspace}", file=sys.stderr)
        return 2
    workspace.mkdir(parents=True, exist_ok=True)
    source_dir = workspace / "source"
    runtime_dir = workspace / "runtime"

    try:
        git_executable = _resolve_executable("git", workspace, args.git_executable)
        uv_executable = _resolve_executable("uv", workspace, args.uv_executable)
        uvx_executable = _resolve_executable("uvx", workspace, args.uvx_executable)
        if args.source_checkout:
            source_checkout = args.source_checkout.resolve()
            if source_checkout == workspace or workspace in source_checkout.parents:
                raise ValueError(
                    "source checkout cannot be inside the target workspace"
                )
        clone_source = str(source_checkout) if args.source_checkout else UPSTREAM_URL
        clone_command = [git_executable, "clone", "--no-checkout"]
        if not args.source_checkout:
            clone_command.extend(["--filter=blob:none"])
        else:
            clone_command.extend(["--local", "--no-hardlinks"])
        clone_command.extend([clone_source, str(source_dir)])
        _run(clone_command)
        _run(
            [git_executable, "checkout", "--detach", UPSTREAM_COMMIT],
            cwd=source_dir,
        )
        head = _run([git_executable, "rev-parse", "HEAD"], cwd=source_dir, capture=True)
        if head.stdout.strip().lower() != UPSTREAM_COMMIT:
            raise ValueError(f"unexpected upstream commit: {head.stdout.strip()}")

        pyproject = source_dir / "pyproject.toml"
        patch_pyproject(pyproject)
        patch_runtime_versions(source_dir)
        _run([uv_executable, "venv", str(runtime_dir), "--python", args.python])
        runtime_python, entrypoint, site_packages = _runtime_paths(runtime_dir)
        _run(
            [
                uv_executable,
                "pip",
                "install",
                "--python",
                str(runtime_python),
                str(source_dir),
            ]
        )
        versions = _installed_versions(runtime_python)
        if versions != EXPECTED_VERSIONS:
            raise ValueError(
                f"installed version mismatch: expected {EXPECTED_VERSIONS}, got {versions}"
            )
        _run([str(entrypoint), "--version"])
        _run(
            [
                str(runtime_python),
                "-c",
                (
                    "from pdf2zh_next.translator.translator_impl.siliconflowfree "
                    "import SiliconFlowFreeTranslator; "
                    "print(SiliconFlowFreeTranslator.__name__)"
                ),
            ]
        )

        freeze = _run(
            [uv_executable, "pip", "freeze", "--python", str(runtime_python)],
            capture=True,
        )
        (workspace / "installed-packages.txt").write_text(
            freeze.stdout, encoding="utf-8", newline="\n"
        )

        audit_status = "SKIPPED"
        audit_summary = {
            "audited_dependency_count": 0,
            "vulnerability_count": None,
            "skipped_dependencies": [],
        }
        if not args.skip_audit:
            audit_path = workspace / "pip-audit.json"
            _run(
                [
                    uvx_executable,
                    "--from",
                    f"pip-audit=={PIP_AUDIT_VERSION}",
                    "pip-audit",
                    "--path",
                    str(site_packages),
                    "--format",
                    "json",
                    "--output",
                    str(audit_path),
                ]
            )
            audit_data = json.loads(audit_path.read_text(encoding="utf-8"))
            dependencies = audit_data.get("dependencies", [])
            skipped = [
                {
                    "name": item.get("name"),
                    "reason": item.get("skip_reason"),
                }
                for item in dependencies
                if item.get("skip_reason")
            ]
            unexpected_skips = [
                item for item in skipped if item["name"] != "pdf2zh-next"
            ]
            if unexpected_skips:
                raise ValueError(f"unexpected pip-audit skips: {unexpected_skips}")
            vulnerability_count = sum(
                len(item.get("vulns", [])) for item in dependencies
            )
            if vulnerability_count:
                raise ValueError(
                    f"pip-audit reported {vulnerability_count} known vulnerabilities"
                )
            audit_summary = {
                "audited_dependency_count": sum(
                    1 for item in dependencies if "vulns" in item
                ),
                "vulnerability_count": vulnerability_count,
                "skipped_dependencies": skipped,
            }
            audit_status = "NO_KNOWN_VULNERABILITIES_IN_AUDITABLE_DEPENDENCIES"

        manifest = {
            "schema_version": 1,
            "created_at_utc": datetime.now(UTC).isoformat(),
            "route": "A-headless",
            "upstream_url": UPSTREAM_URL,
            "upstream_commit": UPSTREAM_COMMIT,
            "patched_pyproject_sha256": _sha256(pyproject),
            "versions": versions,
            "dependency_audit": audit_status,
            "dependency_audit_tool": f"pip-audit=={PIP_AUDIT_VERSION}",
            "dependency_audit_summary": audit_summary,
            "derived_package_audit_boundary": (
                "pip-audit skips the local pdf2zh-next derivative; the exact upstream "
                "commit and patched pyproject SHA-256 are recorded for source review"
            ),
            "transitive_dependencies_fully_locked": False,
            "gui_supported": False,
            "python_version": _run(
                [
                    str(runtime_python),
                    "-c",
                    "import platform; print(platform.python_version())",
                ],
                capture=True,
            ).stdout.strip(),
            "entrypoint": str(entrypoint.resolve()),
            "resolved_executables": {
                "git": git_executable,
                "uv": uv_executable,
                "uvx": uvx_executable,
            },
        }
        manifest_path = workspace / "runtime-manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(f"runtime: {runtime_dir}")
    print(f"entrypoint: {entrypoint}")
    print(f"manifest: {manifest_path}")
    print(f"dependency_audit: {audit_status}")
    print("GUI: unsupported in this headless build")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
