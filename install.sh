#!/usr/bin/env bash
# dsh-gongwen-skill 安装器（Linux / macOS）
# 用法：
#   bash install.sh [--profile default] [--workspace "$HOME/gongwen"] [--dsh-home "$HOME/.dsh"] [--no-env]
# Windows 请用 install.ps1。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
DSH_HOME="${DSH_HOME:-$HOME/.dsh}"
PROFILE=""
WORKSPACE="$HOME/gongwen"
NO_ENV=0

usage() { sed -n '2,4p' "$0"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --profile)   PROFILE="$2"; shift 2 ;;
    --workspace) WORKSPACE="$2"; shift 2 ;;
    --dsh-home)  DSH_HOME="$2"; shift 2 ;;
    --no-env)    NO_ENV=1; shift ;;
    -h|--help)   usage; exit 0 ;;
    *) echo "ERR 未知参数：$1"; usage; exit 1 ;;
  esac
done

fail() { echo "ERR $*" >&2; exit 1; }

# ---------- 1. 定位 DSH ----------
[ -d "$DSH_HOME" ] || fail "未找到 DSH 目录：$DSH_HOME（可用 --dsh-home 或环境变量 DSH_HOME 指定）"
PROFILES_ROOT="$DSH_HOME/profiles"

# ---------- 2. 选 profile ----------
if [ -z "$PROFILE" ]; then
  candidates=()
  shopt -s nullglob
  for d in "$PROFILES_ROOT"/*/; do
    base="$(basename "$d")"
    case "$base" in .*|_*) continue ;; esac
    [ -f "$d/package.json" ] && candidates+=("$base")
  done
  shopt -u nullglob
  [ ${#candidates[@]} -ge 1 ] || fail "$PROFILES_ROOT 下没有可用的 DSH profile。"
  if [ ${#candidates[@]} -eq 1 ]; then
    PROFILE="${candidates[0]}"
  else
    echo "检测到多个 profile："
    i=0; for c in "${candidates[@]}"; do i=$((i+1)); echo "  [$i] $c"; done
    read -r -p "选择要安装到的 profile 序号： " seq
    case "$seq" in ''|*[!0-9]*) fail "无效序号" ;; esac
    PROFILE="${candidates[$((seq-1))]}" || fail "序号越界"
  fi
fi
PROFILE_DIR="$PROFILES_ROOT/$PROFILE"
PKG_PATH="$PROFILE_DIR/package.json"
[ -f "$PKG_PATH" ] || fail "profile 包清单不存在：$PKG_PATH"
echo "[1/6] DSH profile：$PROFILE（$PROFILE_DIR）"

# ---------- 3. 复制插件包 ----------
PLUGIN_DST="$PROFILE_DIR/local-plugins/dsh-gongwen-skill"
rm -rf "$PLUGIN_DST"
mkdir -p "$(dirname "$PLUGIN_DST")"
cp -R "$REPO_ROOT/plugin/." "$PLUGIN_DST/"
echo "[2/6] 插件包已复制：$PLUGIN_DST"

# ---------- 4. 写 config.json + 替换占位符 ----------
DSH_HOME_PL="${DSH_HOME%/}"
WORKSPACE_ABS="$(mkdir -p "$WORKSPACE" && cd "$WORKSPACE" && pwd)"
PYTHON_BIN="$(command -v python3 2>/dev/null || command -v python 2>/dev/null || true)"
json_escape() { printf '%s' "$1" | "$PYTHON_BIN" -c 'import json,sys;print(json.dumps(sys.stdin.read()))'; }

if [ -n "$PYTHON_BIN" ]; then
  printf '{\n  "workspace": %s,\n  "dshHome": %s\n}\n' \
    "$(json_escape "$WORKSPACE_ABS")" "$(json_escape "$DSH_HOME_PL")" \
    > "$PLUGIN_DST/config.json"
else
  NODE_BIN_BOOT="$(command -v node 2>/dev/null || true)"
  [ -n "$NODE_BIN_BOOT" ] || fail "既没有 python3 也没有 node，无法生成 config.json"
  "$NODE_BIN_BOOT" - "$PLUGIN_DST/config.json" "$WORKSPACE_ABS" "$DSH_HOME_PL" <<'NODE'
const fs = require('fs');
const j = { workspace: process.argv[3], dshHome: process.argv[4] };
fs.writeFileSync(process.argv[2], JSON.stringify(j, null, 2) + '\n');
NODE
fi

perl_escape() { printf '%s' "$1" | sed 's/[\\|]/\\&/g'; }
WS_PL="$(perl_escape "$WORKSPACE_ABS")"
DH_PL="$(perl_escape "$DSH_HOME_PL")"
PD_PL="$(perl_escape "$PLUGIN_DST")"
# skills 里的 SKILL.md 会被模型按路径直接读取，必须落盘替换成真实路径；
# agent.cordis.yml 保留 {{WORKSPACE}}/{{DSH_HOME}} 占位符，由 lib/index.js 运行时按 config.json 替换。
# 注意：不要在这里替换 lib/index.js 和 presets/，否则以后改工作区没法靠改 config.json 生效。
TARGETS="$(find "$PLUGIN_DST/skills" -name 'SKILL.md')"
# shellcheck disable=SC2086
perl -pi -e "s|\\{\\{WORKSPACE\\}\\}|$WS_PL|g; s|\\{\\{DSH_HOME\\}\\}|$DH_PL|g; s|\\{\\{PLUGIN_DIR\\}\\}|$PD_PL|g" $TARGETS

if [ "$NO_ENV" -eq 0 ]; then
  shellrc="$HOME/.bashrc"
  case "${SHELL:-}" in *zsh*) shellrc="$HOME/.zshrc" ;; esac
  if ! grep -q 'GONGWEN_WORKSPACE' "$shellrc" 2>/dev/null; then
    printf '\nexport GONGWEN_WORKSPACE="%s"\n' "$WORKSPACE_ABS" >> "$shellrc"
    echo "      已写入 $shellrc（GONGWEN_WORKSPACE，Python 脚本默认路径兜底）"
  fi
fi
echo "[3/6] 占位符已替换：DSH_HOME=$DSH_HOME_PL WORKSPACE=$WORKSPACE_ABS PLUGIN_DIR=$PLUGIN_DST"

# ---------- 5. 注册到 profile package.json 并安装 ----------
NODE_BIN="$(command -v node 2>/dev/null || true)"
if [ -z "$NODE_BIN" ]; then
  for cand in "$DSH_HOME"/dsh-runtimes/*/dependencies/node/bin/node; do
    if [ -x "$cand" ]; then NODE_BIN="$cand"; break; fi
  done
fi
if [ -n "$NODE_BIN" ]; then
  "$NODE_BIN" - "$PKG_PATH" <<'NODE' || fail "package.json 补丁失败（node 退出码非 0）"
const fs = require('fs');
const p = process.argv[2];
const j = JSON.parse(fs.readFileSync(p, 'utf8'));
j.dependencies = j.dependencies || {};
j.dependencies['dsh-gongwen-skill'] = 'file:local-plugins/dsh-gongwen-skill';
j['dsh'] = j['dsh'] || {};
j.dsh.profile = j.dsh.profile || {};
const b = (j.dsh.profile.bundles = j.dsh.profile.bundles || []);
if (!b.includes('dsh-gongwen-skill')) b.push('dsh-gongwen-skill');
fs.writeFileSync(p, JSON.stringify(j, null, 2) + '\n');
NODE

  PNPM_MJS="$(find "$DSH_HOME/dsh-runtimes" -name 'pnpm.mjs' -path '*pnpm*' 2>/dev/null | head -1 || true)"
  cd "$PROFILE_DIR"
  if [ -n "$PNPM_MJS" ] && [ -n "$NODE_BIN" ]; then
    "$NODE_BIN" "$PNPM_MJS" install --prefer-offline --ignore-scripts | tail -n 3
  elif command -v pnpm >/dev/null 2>&1; then
    pnpm install --prefer-offline --ignore-scripts | tail -n 3
  else
    echo "      WARN 未找到 pnpm，请手动在 $PROFILE_DIR 执行：pnpm install --prefer-offline --ignore-scripts"
  fi
  cd "$REPO_ROOT"
else
  echo "      WARN 未找到 node，请手动把 dsh-gongwen-skill 加入 $PKG_PATH 的 dependencies 与 dsh.profile.bundles"
fi
echo "[4/6] 依赖已安装（profile：$PROFILE）"

# ---------- 6. 生成工作区 + 模式档案 ----------
TPL="$REPO_ROOT/workspace-template"
cp -R "$TPL/." "$WORKSPACE_ABS/"
GW_DIR="$DSH_HOME/.agent-presets/gongwen"
mkdir -p "$GW_DIR"
cp "$TPL/模式档案.md" "$GW_DIR/profile.md"
echo "[5/6] 工作区已生成：$WORKSPACE_ABS"

echo "[6/6] 完成。请完全退出 DSH 并重新启动，然后在新建会话的模式下拉里选择「公文写作」。"
echo "卸载：bash uninstall.sh --profile $PROFILE（不删除工作区与蒸馏数据）"
