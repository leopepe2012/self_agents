# Install Microsoft's Playwright CLI and its official Agent Skill for OMP.
# Default: global Skill in ~/.agents/skills/playwright-cli (all projects).
# Use -ProjectSkill to install the official Skill into this repository instead.
[CmdletBinding()]
param(
    [switch]$ProjectSkill,
    [switch]$SkipBrowserInstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Assert-ExitCode([string]$Step) {
    if ($LASTEXITCODE -ne 0) { throw "$Step failed (exit code $LASTEXITCODE)." }
}

$node = Get-Command 'node' -ErrorAction SilentlyContinue
$npm = Get-Command 'npm.cmd' -ErrorAction SilentlyContinue
if (-not $node -or -not $npm) {
    throw 'Node.js 20+ and npm are required. Install them and reopen the terminal.'
}
$nodeVersion = (& $node.Source --version).Trim()
Assert-ExitCode 'Node.js version check'
$match = [regex]::Match($nodeVersion, '^v(?<major>\d+)\.')
if (-not $match.Success -or [int]$match.Groups['major'].Value -lt 20) {
    throw "Playwright CLI requires Node.js 20+ (found $nodeVersion)."
}

Write-Host 'Installing official @playwright/cli globally...'
& $npm.Source install -g '@playwright/cli@latest'
Assert-ExitCode 'Playwright CLI installation'

$cli = Get-Command 'playwright-cli.cmd' -ErrorAction SilentlyContinue
if ($cli) {
    $cliPath = $cli.Source
} else {
    $prefix = (& $npm.Source prefix -g).Trim()
    Assert-ExitCode 'npm global prefix lookup'
    $cliPath = Join-Path $prefix 'playwright-cli.cmd'
    if (-not (Test-Path -LiteralPath $cliPath -PathType Leaf)) {
        throw 'playwright-cli.cmd was not found. Check the npm global prefix/PATH.'
    }
}

& $cliPath --help
Assert-ExitCode 'Playwright CLI smoke check'
if (-not $SkipBrowserInstall) {
    Write-Host 'Installing the browser required by Playwright CLI...'
    & $cliPath install-browser
    Assert-ExitCode 'Playwright browser installation'
}

if ($ProjectSkill) {
    $repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
    Push-Location $repoRoot
    try {
        & $cliPath install --skills=agents
        Assert-ExitCode 'Project Playwright Skill installation'
        $skillFile = Join-Path $repoRoot '.agents/skills/playwright-cli/SKILL.md'
    } finally {
        Pop-Location
    }
} else {
    & $cliPath install --skills=agents --global
    Assert-ExitCode 'Global Playwright Skill installation'
    $skillFile = Join-Path $HOME '.agents/skills/playwright-cli/SKILL.md'
}

if (-not (Test-Path -LiteralPath $skillFile -PathType Leaf)) {
    throw "Playwright CLI finished but its official SKILL.md was not found: $skillFile"
}
Write-Host "Playwright CLI and official Skill installed: $skillFile"
Write-Host 'Restart OMP, then run: omp skill list'
