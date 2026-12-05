#!/usr/bin/env bash
# 动漫共和国 iOS .ipa 产出脚本
# 运行环境: macOS + Xcode + CocoaPods + Flutter + python3
# 运行目录: Flutter 工程根目录, 或通过 PROJECT_DIR 指定
# 用法: TEAM_ID=XXXXXXXXXX PROFILE_NAME=xxx ./build_ipa.sh A
# 位置参数 1 选流程: A 默认, B 手动归档, C 免签名 sideload
# 环境变量: TEAM_ID BUNDLE_ID PROFILE_NAME EXPORT_METHOD SCHEME WORKSPACE OUT_DIR
#           PROJECT_DIR VERSION BUILD_NUMBER EXPORT_OPTIONS PYTHON_BIN
# EXPORT_METHOD 取值: development 默认, ad-hoc, app-store, enterprise
# 流程 A: flutter build ipa 一条命令导出, 推荐
# 流程 B: xcodebuild archive 加 exportArchive, 供自定义签名
# 流程 C: Python 组装未签名 IPA, 供 AltStore / Sideloadly / TrollStore 安装
# 本文件为 LF 换行, 引号一律使用 ASCII 直引号
set -euo pipefail

usage() {
  cat <<'EOF'
用法: ./build_ipa.sh [A|B|C]

流程:
  A  flutter build ipa 一条命令导出, 默认流程
  B  flutter build ios --no-codesign 后 xcodebuild archive 加 exportArchive
  C  flutter build ios --no-codesign 后 Python 组装未签名 IPA

必填环境变量 (流程 A 与 B):
  TEAM_ID         Apple Developer Team ID, 对应 ExportOptions 中的 teamID
  PROFILE_NAME    描述文件名称, 对应 provisioningProfiles

可选环境变量:
  BUNDLE_ID       默认 com.dongman.gongheguo
  EXPORT_METHOD   默认 development, 可选 development / ad-hoc / app-store / enterprise
  SCHEME          默认 Runner
  WORKSPACE       默认 Runner.xcworkspace
  OUT_DIR         默认 当前目录/ipa_out
  PROJECT_DIR     默认 当前目录, 需指向 Flutter 工程根
  VERSION         默认 2.4.7
  BUILD_NUMBER    默认 20407
  EXPORT_OPTIONS  显式指定 ExportOptions.plist, 覆盖按 EXPORT_METHOD 的自动选择
  PYTHON_BIN      默认 python3
EOF
}

require_cmd() {
  local c="$1"
  if command -v "$c" >/dev/null 2>&1; then
    echo "[PASS] $c -> $(command -v "$c")"
  else
    echo "[FAIL] 缺少命令: $c" >&2
    exit 1
  fi
}

# 把 plist 中的占位符替换为实际值, 生成一份渲染后的导出配置
render_export_options() {
  local src="$1" dst="$2"
  "$PYTHON_BIN" - "$src" "$dst" "$TEAM_ID" "$PROFILE_NAME" "$BUNDLE_ID" <<'PY'
import sys
src, dst, team, profile, bundle = sys.argv[1:6]
with open(src, 'r', encoding='utf-8') as f:
    text = f.read()
if team:
    text = text.replace('TEAM_ID', team)
if profile:
    text = text.replace('PROFILE_NAME', profile)
if bundle:
    text = text.replace('com.dongman.gongheguo', bundle)
with open(dst, 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)
print('[PASS] ExportOptions 已渲染 -> ' + dst)
print('       teamID=' + team + ' bundleID=' + bundle + ' profile=' + profile)
PY
}

collect_ipa() {
  local src="$1" dst="$2"
  if [ -z "$src" ] || [ ! -f "$src" ]; then
    echo "[FAIL] 未找到源 ipa, 无法收集产物" >&2
    exit 1
  fi
  cp -f "$src" "$dst"
  echo "[PASS] 产物已收集: $dst"
}

flow_a() {
  echo "========== 流程 A: flutter build ipa =========="
  ( cd "$PROJECT_DIR" && flutter clean )
  ( cd "$PROJECT_DIR" && flutter pub get )
  ( cd "$PROJECT_DIR" && flutter precache --ios )
  ( cd "$PROJECT_DIR/ios" && pod install --repo-update )
  ( cd "$PROJECT_DIR" && flutter build ipa --release --export-options-plist="$EXPORT_OPTIONS_RENDERED" )
  local src=""
  local f
  for f in "$PROJECT_DIR"/build/ios/ipa/*.ipa; do
    if [ -f "$f" ]; then src="$f"; break; fi
  done
  collect_ipa "$src" "$IPA_PATH"
}

flow_b() {
  echo "========== 流程 B: 手动归档 =========="
  ( cd "$PROJECT_DIR" && flutter build ios --release --no-codesign )
  ( cd "$PROJECT_DIR" && xcodebuild -workspace "ios/$WORKSPACE" -scheme "$SCHEME" -configuration Release -archivePath build/Runner.xcarchive -destination 'generic/platform=iOS' archive )
  ( cd "$PROJECT_DIR" && xcodebuild -exportArchive -archivePath build/Runner.xcarchive -exportPath "$OUT_DIR" -exportOptionsPlist "$EXPORT_OPTIONS_RENDERED" )
  local src=""
  if [ -f "$OUT_DIR/Runner.ipa" ]; then
    src="$OUT_DIR/Runner.ipa"
  else
    local f
    for f in "$OUT_DIR"/*.ipa; do
      if [ -f "$f" ] && [ "$f" != "$IPA_PATH" ]; then src="$f"; break; fi
    done
  fi
  collect_ipa "$src" "$IPA_PATH"
}

flow_c() {
  echo "========== 流程 C: 免签名 sideload =========="
  ( cd "$PROJECT_DIR" && flutter build ios --release --no-codesign )
  local app="$PROJECT_DIR/build/ios/iphoneos/Runner.app"
  if [ ! -d "$app" ]; then
    echo "[FAIL] 未找到 Runner.app: $app" >&2
    exit 1
  fi
  # macOS 原生等价写法, 递归静默打包:
  #   mkdir -p "$OUT_DIR/stage/Payload"
  #   cp -a "$app" "$OUT_DIR/stage/Payload/Runner.app"
  #   ( cd "$OUT_DIR/stage" && zip -qry "$IPA_PATH" Payload )
  # 这里调用 Python 实现, 跨平台保留可执行位, 并自带 zip 完整性自检
  "$PYTHON_BIN" "$SCRIPT_DIR/make_unsigned_ipa.py" --app "$app" --out "$IPA_PATH" --name Runner.app
}

sha256_line() {
  if command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1"
  elif command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1"
  else
    echo "[WARN] 本机无 shasum 与 sha256sum, 改用 python3 计算" >&2
    "$PYTHON_BIN" - "$1" <<'PY'
import hashlib, sys
p = sys.argv[1]
h = hashlib.sha256()
with open(p, 'rb') as f:
    for chunk in iter(lambda: f.read(1024 * 1024), b''):
        h.update(chunk)
print(h.hexdigest() + '  ' + p)
PY
  fi
}

FLOW="${1:-A}"
case "$FLOW" in
  A|a|B|b|C|c)
    FLOW="$(printf '%s' "$FLOW" | tr '[:lower:]' '[:upper:]')"
    ;;
  -h|--help|help)
    usage
    exit 0
    ;;
  *)
    echo "[FAIL] 未知流程参数: $FLOW" >&2
    usage
    exit 1
    ;;
esac

TEAM_ID="${TEAM_ID:-}"
BUNDLE_ID="${BUNDLE_ID:-com.dongman.gongheguo}"
PROFILE_NAME="${PROFILE_NAME:-}"
EXPORT_METHOD="${EXPORT_METHOD:-development}"
SCHEME="${SCHEME:-Runner}"
WORKSPACE="${WORKSPACE:-Runner.xcworkspace}"
PROJECT_DIR="${PROJECT_DIR:-$PWD}"
OUT_DIR="${OUT_DIR:-$PWD/ipa_out}"
VERSION="${VERSION:-2.4.7}"
BUILD_NUMBER="${BUILD_NUMBER:-20407}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

case "$EXPORT_METHOD" in
  development|ad-hoc|app-store|enterprise) ;;
  *)
    echo "[FAIL] EXPORT_METHOD 取值非法: $EXPORT_METHOD" >&2
    echo "[INFO] 可用值: development / ad-hoc / app-store / enterprise" >&2
    exit 1
    ;;
esac

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$PROJECT_DIR" && pwd)"
mkdir -p "$OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

if [ ! -f "$PROJECT_DIR/pubspec.yaml" ]; then
  echo "[FAIL] PROJECT_DIR 下未找到 pubspec.yaml: $PROJECT_DIR" >&2
  exit 1
fi

if [ -n "${EXPORT_OPTIONS:-}" ]; then
  PLIST_SRC="$EXPORT_OPTIONS"
else
  case "$EXPORT_METHOD" in
    development) PLIST_SRC="$SCRIPT_DIR/ExportOptions.plist" ;;
    ad-hoc)      PLIST_SRC="$SCRIPT_DIR/ExportOptions-adhoc.plist" ;;
    app-store)   PLIST_SRC="$SCRIPT_DIR/ExportOptions-appstore.plist" ;;
    enterprise)  PLIST_SRC="$SCRIPT_DIR/ExportOptions-enterprise.plist" ;;
  esac
fi
EXPORT_OPTIONS_RENDERED="$OUT_DIR/ExportOptions.rendered.plist"

if [ "$FLOW" = "C" ]; then
  IPA_NAME="动漫共和国-unsigned.ipa"
else
  IPA_NAME="动漫共和国-${VERSION}-${BUILD_NUMBER}-${EXPORT_METHOD}.ipa"
fi
IPA_PATH="$OUT_DIR/$IPA_NAME"

echo "========== 前置检查 =========="
echo "[INFO] 流程=$FLOW EXPORT_METHOD=$EXPORT_METHOD BUNDLE_ID=$BUNDLE_ID"
echo "[INFO] PROJECT_DIR=$PROJECT_DIR"
echo "[INFO] OUT_DIR=$OUT_DIR"
echo "[INFO] IPA_PATH=$IPA_PATH"
require_cmd xcodebuild
require_cmd xcrun
require_cmd pod
require_cmd flutter
require_cmd "$PYTHON_BIN"
[ -f "$SCRIPT_DIR/make_unsigned_ipa.py" ] || { echo "[FAIL] 缺少 make_unsigned_ipa.py" >&2; exit 1; }
[ -f "$SCRIPT_DIR/verify_ipa.py" ] || { echo "[FAIL] 缺少 verify_ipa.py" >&2; exit 1; }
echo "---------- flutter --version ----------"
flutter --version || true
echo "---------- flutter doctor 只打印不阻断 ----------"
flutter doctor || true

if [ "$FLOW" != "C" ]; then
  [ -f "$PLIST_SRC" ] || { echo "[FAIL] 缺少 ExportOptions: $PLIST_SRC" >&2; exit 1; }
  if [ -z "$TEAM_ID" ]; then
    echo "[WARN] TEAM_ID 未设置, plist 中 TEAM_ID 占位符将原样保留"
  fi
  if [ -z "$PROFILE_NAME" ]; then
    echo "[WARN] PROFILE_NAME 未设置, plist 中 PROFILE_NAME 占位符将原样保留"
  fi
  render_export_options "$PLIST_SRC" "$EXPORT_OPTIONS_RENDERED"
fi

case "$FLOW" in
  A) flow_a ;;
  B) flow_b ;;
  C) flow_c ;;
esac

echo "========== 产物汇总 =========="
if [ ! -f "$IPA_PATH" ]; then
  echo "[FAIL] 产物不存在: $IPA_PATH" >&2
  exit 1
fi
BYTES="$(wc -c < "$IPA_PATH" | tr -d '[:space:]')"
echo "[PATH]  $IPA_PATH"
echo "[NAME]  $IPA_NAME"
echo "[BYTES] $BYTES"
HASH_LINE="$(sha256_line "$IPA_PATH")"
echo "[SHA256] $HASH_LINE"
printf '%s\n' "$HASH_LINE" > "$IPA_PATH.sha256.txt"
echo "[PASS] 哈希已写入: $IPA_PATH.sha256.txt"

echo "========== 调用 verify_ipa.py =========="
if "$PYTHON_BIN" "$SCRIPT_DIR/verify_ipa.py" --ipa "$IPA_PATH"; then
  VERIFY_RESULT="PASS"
else
  VERIFY_RESULT="FAIL"
fi
echo "[VERIFY] $VERIFY_RESULT"
echo "RESULT = $VERIFY_RESULT"
if [ "$VERIFY_RESULT" != "PASS" ]; then
  exit 1
fi
