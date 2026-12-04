#!/usr/bin/env bash
# dsh-gongwen-skill 卸载器（Linux / macOS）
# 语义：只移除插件与注册项，**不删除工作区、范文库与蒸馏数据**。
# 用法：bash uninstall.sh [--profile default] [--dsh-home "$HOME/.dsh"]
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
DSH_HOME="${DSH_HOME:-$HOME/.dsh}"
PROFILE=""

while [ $# -gt 0 ]; do
  case "$1" in
    --profile)  PROFILE="$2"; shift 2 ;;
    --dsh-home) DSH_HOME="$2"; shift 2 ;;
    *) echo "ERR 未知参数：$1"; exit 1 ;;
  esac
done

fail() { echo "ERR $*" >&2; exit 1; }

PROFILES_ROOT="$DSH_HOME/profiles"
if [ -z "$PROFILE" ]; then
  echo "ERR 请指定 --profile（运行 bash uninstall.sh --help？无，请新建会话询问）。可选项："
  ls -1 "$PROFILES_ROOT" 2>/dev/null | sed 's/^/  /' || true
  exit 1
fi

PROFILE_DIR="$PROFILES_ROOT/$PROFILE"
PKG_PATH="$PROFILE_DIR/package.json"
[ -f "$PKG_PATH" ] || fail "profile 包清单不存在：$PKG_PATH"

NODE_BIN="$(command -v node 2>/dev/null || true)"
if [ -z "$NODE_BIN" ]; then
  for cand in "$DSH_HOME"/dsh-runtimes/*/dependencies/node/bin/node; do
    if [ -x "$cand" ]; then NODE_BIN="$cand"; break; fi
  done
fi

# 1. 从 package.json 移除依赖与 bundle
if [ -n "$NODE_BIN" ]; then
  "$NODE_BIN" - "$PKG_PATH" <<'NODE'
const fs = require('fs');
const p = process.argv[2];
const j = JSON.parse(fs.readFileSync(p, 'utf8'));
if (j.dependencies) delete j.dependencies['dsh-gongwen-skill'];
if (j['dsh'] && j.dsh.profile && Array.isArray(j.dsh.profile.bundles)) {
  j.dsh.profile.bundles = j.dsh.profile.bundles.filter((x) => x !== 'dsh-gongwen-skill');
}
fs.writeFileSync(p, JSON.stringify(j, null, 2) + '\n');
NODE
  PNPM_MJS="$(find "$DSH_HOME/dsh-runtimes" -name 'pnpm.mjs' -path '*pnpm*' 2>/dev/null | head -1 || true)"
  ( cd "$PROFILE_DIR" && \
    if [ -n "$PNPM_MJS" ] && [ -n "$NODE_BIN" ]; then
      "$NODE_BIN" "$PNPM_MJS" install --prefer-offline --ignore-scripts >/dev/null 2>&1 || true
    elif command -v pnpm >/dev/null 2>&1; then
      pnpm install --prefer-offline --ignore-scripts >/dev/null 2>&1 || true
    fi )
else
  echo "      WARN 未找到 node，请手动从 $PKG_PATH 移除 dsh-gongwen-skill 相关条目"
fi

# 2. 删除插件目录（config.json 在其中，含本机路径）
rm -rf "$PROFILE_DIR/local-plugins/dsh-gongwen-skill"

# 3. 清理 shellrc 环境变量
for rc in "$HOME/.bashrc" "$HOME/.zshrc"; do
  if [ -f "$rc" ] && grep -q 'GONGWEN_WORKSPACE' "$rc" 2>/dev/null; then
    sed -i '/GONGWEN_WORKSPACE/d' "$rc"
    echo "已从 $rc 移除 GONGWEN_WORKSPACE"
  fi
done

echo "完成。工作区、范文库、蒸馏库均未动。请重启 DSH。"
