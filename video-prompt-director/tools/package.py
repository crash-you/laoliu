"""Build the two reader downloads with Python's standard library."""
import argparse
import io
import re
from pathlib import Path
from zipfile import ZipFile, ZipInfo, BadZipFile

ROOT = Path(__file__).resolve().parents[1]
NAME = "video-prompt-director"
SOURCE = ROOT / "skills" / NAME
OUT = ROOT / "downloads"


def files():
    members = {"LICENSE": (ROOT / "LICENSE").read_bytes()}
    for relative in ("SKILL.md", "agents/openai.yaml"):
        members[relative] = (SOURCE / relative).read_bytes()
    for path in sorted((SOURCE / "references").glob("*.md")):
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Expected a reference file at {path}")
        members[path.relative_to(SOURCE).as_posix()] = path.read_bytes()
    return members


def as_text(members):
    parts = members["SKILL.md"].decode("utf-8").split("---\n", 2)
    if len(parts) != 3 or parts[0] or f"name: {NAME}" not in parts[1].splitlines():
        raise ValueError("Check SKILL.md frontmatter")
    body = parts[2].strip()
    links = re.compile(r"\[([^\]]+)\]\((references/[^)]+\.md)\)")
    sections = []
    for _, path in links.findall(body):
        if path not in sections:
            sections.append(path)
    if set(sections) != {k for k in members if k.startswith("references/")}:
        raise ValueError("Check reference links in SKILL.md")
    body = links.sub(lambda match: "本文附录【" + match[1] + "】", body)
    chunks = [body] + [members[k].decode("utf-8").strip() for k in sections]
    chunks += ["# 项目许可（仅供查阅）", members["LICENSE"].decode("utf-8").strip()]
    return ("\n\n".join(chunks) + "\n").encode("utf-8")


def as_zip(members):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        for path, data in sorted(members.items()):
            info = ZipInfo(f"{NAME}/{path}", (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return stream.getvalue()


def check_archive(path, members):
    expected = {f"{NAME}/{p}": data for p, data in members.items()}
    try:
        with ZipFile(path) as archive:
            if sorted(archive.namelist()) != sorted(expected):
                return False
            return all(archive.read(k) == data for k, data in expected.items())
    except (OSError, BadZipFile, RuntimeError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare downloads with sources without writing.")
    args = parser.parse_args()
    members = files()
    text = as_text(members)
    bundle, plain = OUT / (NAME + ".zip"), OUT / (NAME + ".txt")
    if not args.check:
        OUT.mkdir(exist_ok=True)
        bundle.write_bytes(as_zip(members))
        plain.write_bytes(text)
    if not check_archive(bundle, members) or not plain.is_file() or plain.read_bytes() != text:
        raise SystemExit("Downloads differ from sources. Run tools/package.py to rebuild.")
    print(f"OK: {bundle.name} ({len(members)} files) and {plain.name}")


if __name__ == "__main__":
    main()
