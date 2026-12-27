param(
    [string]$TargetRoot = "$HOME\.agents\skills",
    [switch]$SkipDependency
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$SourceSkill = Join-Path $RepoRoot "skills\literature-search"
$TargetSkill = Join-Path $TargetRoot "literature-search"

if (-not (Test-Path $SourceSkill)) { throw "Skill source not found: $SourceSkill" }
if (Test-Path $TargetSkill) { throw "Target already exists: $TargetSkill`nDelete or rename the existing skill first if you want to replace it." }

New-Item -ItemType Directory -Force -Path $TargetRoot | Out-Null
Copy-Item -Recurse -Path $SourceSkill -Destination $TargetSkill

if (-not $SkipDependency) {
    if (Get-Command paper-search -ErrorAction SilentlyContinue) {
        Write-Host "paper-search is already available."
    } elseif (Get-Command uv -ErrorAction SilentlyContinue) {
        Write-Host "Installing paper-search-mcp with uv..."
        uv tool install paper-search-mcp
    } else {
        Write-Warning "uv was not found. Install uv, then run: uv tool install paper-search-mcp"
    }
}

Write-Host ""
Write-Host "Installed skill to: $TargetSkill"
Write-Host "Test dependency with: paper-search sources"
Write-Host "Then start/restart Codex and ask it to find academic papers."
