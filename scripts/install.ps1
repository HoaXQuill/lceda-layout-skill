#Requires -Version 5.1
<#
.SYNOPSIS
    一键安装或更新「立创 EDA 工程级绘板 Skill（lceda-layout-skill）」。
.DESCRIPTION
    默认安装至 Claude Code 全局 Skill 目录 (~/.claude/skills/lceda-layout-skill)。
    可通过环境变量 LCEDA_SKILL_TARGET 切换目标：
      - claude (默认) : ~/.claude/skills/lceda-layout-skill
      - antigravity   : ~/.gemini/config/skills/lceda-layout-skill
      - codex         : ~/.codex/skills/lceda-layout-skill
      - local         : ./.agents/skills/lceda-layout-skill
#>

$ErrorActionPreference = "Stop"
$RepoUrl = "https://github.com/HoaXQuill/lceda-layout-skill.git"
$Target = if ($env:LCEDA_SKILL_TARGET) { $env:LCEDA_SKILL_TARGET.ToLower() } else { "claude" }

switch ($Target) {
    "antigravity" { $Dest = Join-Path $HOME ".gemini\config\skills\lceda-layout-skill" }
    "codex"       { $Dest = Join-Path $HOME ".codex\skills\lceda-layout-skill" }
    "local"       { $Dest = Join-Path (Get-Location) ".agents\skills\lceda-layout-skill" }
    default       { $Dest = Join-Path $HOME ".claude\skills\lceda-layout-skill" }
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "未检测到 git，请先安装 Git for Windows 后重试。"
}

$Parent = Split-Path -Parent $Dest
if (-not (Test-Path $Parent)) {
    New-Item -ItemType Directory -Path $Parent -Force | Out-Null
}

if (Test-Path (Join-Path $Dest ".git")) {
    Write-Host "[更新] 检测到已有安装，正在同步最新 main：$Dest" -ForegroundColor Cyan
    git -C $Dest pull --ff-only origin main
} else {
    Write-Host "[安装] 正在克隆 lceda-layout-skill 到：$Dest" -ForegroundColor Cyan
    git clone --depth 1 $RepoUrl $Dest
}

Write-Host ""
Write-Host "[完成] Skill 已就绪：$Dest" -ForegroundColor Green
Write-Host "核心入口：$(Join-Path $Dest 'SKILL.md')"
Write-Host "环境自检：python `"$(Join-Path $Dest 'tools\cli_bridge.py')`" --doctor"
