#!/usr/bin/env bash
set -euo pipefail
TARGET_ROOT="${1:-$HOME/.agents/skills}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SOURCE_SKILL="$REPO_ROOT/skills/literature-search"
TARGET_SKILL="$TARGET_ROOT/literature-search"

[[ -d "$SOURCE_SKILL" ]] || { echo "Skill source not found: $SOURCE_SKILL" >&2; exit 1; }
[[ ! -e "$TARGET_SKILL" ]] || { echo "Target already exists: $TARGET_SKILL" >&2; exit 1; }

mkdir -p "$TARGET_ROOT"
cp -R "$SOURCE_SKILL" "$TARGET_SKILL"

if command -v paper-search >/dev/null 2>&1; then
  echo "paper-search is already available."
elif command -v uv >/dev/null 2>&1; then
  echo "Installing paper-search-mcp with uv..."
  uv tool install paper-search-mcp
else
  echo "uv was not found. Install uv, then run: uv tool install paper-search-mcp" >&2
fi

echo
echo "Installed skill to: $TARGET_SKILL"
echo "Test dependency with: paper-search sources"
echo "Then start/restart Codex and ask it to find academic papers."
