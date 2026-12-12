#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/HoaXQuill/lceda-layout-skill.git"
TARGET="${LCEDA_SKILL_TARGET:-claude}"

case "${TARGET}" in
  antigravity)
    DEST="${HOME}/.gemini/config/skills/lceda-layout-skill"
    ;;
  codex)
    DEST="${HOME}/.codex/skills/lceda-layout-skill"
    ;;
  local)
    DEST="$(pwd)/.agents/skills/lceda-layout-skill"
    ;;
  *)
    DEST="${HOME}/.claude/skills/lceda-layout-skill"
    ;;
esac

if ! command -v git >/dev/null 2>&1; then
  echo "[错误] 未检测到 git，请先安装 git 后重试。" >&2
  exit 1
fi

mkdir -p "$(dirname "${DEST}")"

if [ -d "${DEST}/.git" ]; then
  echo "[更新] 检测到已有安装，正在同步最新 main：${DEST}"
  git -C "${DEST}" pull --ff-only origin main
else
  echo "[安装] 正在克隆 lceda-layout-skill 到：${DEST}"
  git clone --depth 1 "${REPO_URL}" "${DEST}"
fi

echo ""
echo "[完成] Skill 已就绪：${DEST}"
echo "核心入口：${DEST}/SKILL.md"
echo "环境自检：python3 \"${DEST}/tools/cli_bridge.py\" --doctor"
