#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
动漫共和国 (Kazumi 2.4.7 / Flutter 3.50.1) iOS 工程适配补丁
========================================================
可复跑幂等脚本，支持：

    python ios_project_patch.py apply     [--project-root D:/kazumi_toolchain/proj]
    python ios_project_patch.py rollback [--project-root ...]
    python ios_project_patch.py verify    [--project-root ...]
    python ios_project_patch.py status   [--project-root ...]

备份后缀：.pre-iosproj.bak（apply 首次执行时创建，rollback 还原后删除）

只改动以下 7 个文件，不触碰 Info.plist / lib/ / pubspec.yaml / 图标资源：
  ios/Runner.xcodeproj/project.pbxproj
  ios/Podfile
  ios/Runner.xcodeproj/xcshareddata/xcschemes/Runner.xcscheme
  ios/Flutter/AppFrameworkInfo.plist
  ios/Flutter/Debug.xcconfig
  ios/Flutter/Release.xcconfig
  ios/Runner/Runner.entitlements   (新建)

Windows Python 3.8+ / 仅标准库，无 Xcode 依赖。
"""

from __future__ import annotations

import argparse
import hashlib
import plistlib
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

DEFAULT_PROJECT_ROOT = "D:/kazumi_toolchain/proj"
BAK = ".pre-iosproj.bak"

BUNDLE_ID = "com.dongman.gongheguo"
TEAM_ID = "TEAM_ID"
DEPLOY = "15.0"
MARKETING = "2.4.7"
BUILD_NUM = "20407"
ENTITLEMENTS_REL = "Runner/Runner.entitlements"

# 新建 entitlements 文件引用所用的 24 位十六进制 ID（全工程唯一）
ENT_ID = "A1B2C3D4E5F6001122334455"

# 写入 pbxproj 的 build settings（带 OpenStep 引号）
SETTINGS_TEXT = {
    "ASSETCATALOG_COMPILER_APPICON_NAME": "AppIcon",
    "CODE_SIGN_STYLE": "Automatic",
    "CURRENT_PROJECT_VERSION": BUILD_NUM,
    "DEVELOPMENT_TEAM": TEAM_ID,
    "ENABLE_BITCODE": "NO",
    "IPHONEOS_DEPLOYMENT_TARGET": DEPLOY,
    "MARKETING_VERSION": MARKETING,
    "PRODUCT_BUNDLE_IDENTIFIER": BUNDLE_ID,
    "SWIFT_VERSION": "5.0",
    "TARGETED_DEVICE_FAMILY": '"1,2"',
}
# verify 时从 OpenStep 解析出的值（引号被剥离）
SETTINGS_PARSED = dict(SETTINGS_TEXT)
SETTINGS_PARSED["TARGETED_DEVICE_FAMILY"] = "1,2"

ENT_TEXT = {"CODE_SIGN_ENTITLEMENTS": ENTITLEMENTS_REL}
ENT_PARSED = {"CODE_SIGN_ENTITLEMENTS": ENTITLEMENTS_REL}

# 6 份 build configuration：项目级 3 份 + Runner target 3 份
CONFIGS = {
    "Project/Debug": "97C147031CF9000F007C117D",
    "Project/Release": "97C147041CF9000F007C117D",
    "Project/Profile": "249021D3217E4FDB00AE95B9",
    "Runner/Debug": "97C147061CF9000F007C117D",
    "Runner/Release": "97C147071CF9000F007C117D",
    "Runner/Profile": "249021D4217E4FDB00AE95B9",
}
RUNNER_TARGET_IDS = [
    "97C147061CF9000F007C117D",
    "97C147071CF9000F007C117D",
    "249021D4217E4FDB00AE95B9",
]
RUNNERTESTS_IDS = [
    "331C8088294A63A400263BE5",
    "331C8089294A63A400263BE5",
    "331C808A294A63A400263BE5",
]

ENTITLEMENTS_PLIST = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
    '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
    '<plist version="1.0">\n'
    "<dict>\n"
    "</dict>\n"
    "</plist>\n"
)


class PatchError(Exception):
    pass


# --------------------------------------------------------------------------
# 文件读写（保留原始换行风格、UTF-8 无 BOM）
# --------------------------------------------------------------------------
def load_text(path: Path):
    raw = path.read_bytes()
    eol = "\r\n" if b"\r\n" in raw else "\n"
    return raw.decode("utf-8"), eol


def save_text(path: Path, text: str, eol: str):
    text = text.replace("\r\n", "\n")
    if eol == "\r\n":
        text = text.replace("\n", "\r\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def sha8(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8] if path.exists() else "-"


def paths(project_root: Path):
    ios = project_root / "ios"
    return {
        "pbxproj": ios / "Runner.xcodeproj" / "project.pbxproj",
        "podfile": ios / "Podfile",
        "xcscheme": ios / "Runner.xcodeproj" / "xcshareddata" / "xcschemes" / "Runner.xcscheme",
        "appframework": ios / "Flutter" / "AppFrameworkInfo.plist",
        "debug_xcconfig": ios / "Flutter" / "Debug.xcconfig",
        "release_xcconfig": ios / "Flutter" / "Release.xcconfig",
        "entitlements": ios / "Runner" / "Runner.entitlements",
    }


# --------------------------------------------------------------------------
# OpenStep (pbxproj) 分词 + 递归下降解析：括号/分号配对、重复 ID 检测
# --------------------------------------------------------------------------
class OpenStepError(Exception):
    pass


def tokenize(text: str):
    """返回 [(kind, value, line)]，kind ∈ {STR, P}；跳过注释、正确解析引号与转义。"""
    toks, i, n, line = [], 0, len(text), 1
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
            continue
        if c in " \t\r":
            i += 1
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            if j < 0:
                raise OpenStepError("第 %d 行：未闭合的 /* 块注释" % line)
            line += text.count("\n", i, j + 2)
            i = j + 2
            continue
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == '"':
            j, buf = i + 1, []
            while j < n:
                d = text[j]
                if d == "\\":
                    if j + 1 >= n:
                        raise OpenStepError("第 %d 行：字符串末尾悬空反斜杠" % line)
                    buf.append(text[j + 1])
                    j += 2
                    continue
                if d == '"':
                    break
                if d == "\n":
                    line += 1
                buf.append(d)
                j += 1
            if j >= n:
                raise OpenStepError("第 %d 行：未闭合的双引号字符串" % line)
            toks.append(("STR", "".join(buf), line))
            i = j + 1
            continue
        if c in "=;{},()":
            toks.append(("P", c, line))
            i += 1
            continue
        j = i
        while j < n and text[j] not in ' \t\r\n=;{},()"':
            j += 1
        if j == i:
            j = i + 1
        toks.append(("STR", text[i:j], line))
        i = j
    return toks


class Parser:
    def __init__(self, toks):
        self.t = toks
        self.i = 0
        self.brace_open = self.brace_close = 0
        self.paren_open = self.paren_close = 0
        self.dict_entries = 0
        self.semicolons = 0
        self.dupes = []

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else ("EOF", "", 0)

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def expect(self, punct):
        kind, val, line = self.take()
        if kind != "P" or val != punct:
            raise OpenStepError(
                "第 %d 行：期望 %r，实际得到 %r" % (line, punct, val if kind else "<EOF>")
            )

    def scalar(self):
        kind, val, line = self.take()
        if kind != "STR":
            raise OpenStepError("第 %d 行：期望标量，实际得到 %r" % (line, val))
        return val

    def value(self):
        kind, val, _ = self.peek()
        if kind == "P" and val == "{":
            return self.dict()
        if kind == "P" and val == "(":
            return self.array()
        return self.scalar()

    def dict(self):
        self.expect("{")
        self.brace_open += 1
        out = {}
        while True:
            kind, val, line = self.peek()
            if kind == "EOF":
                raise OpenStepError("字典 { 未闭合")
            if kind == "P" and val == "}":
                self.take()
                self.brace_close += 1
                return out
            key = self.scalar()
            self.expect("=")
            item = self.value()
            self.expect(";")
            self.dict_entries += 1
            self.semicolons += 1
            if key in out:
                self.dupes.append((key, line))
            out[key] = item

    def array(self):
        self.expect("(")
        self.paren_open += 1
        out = []
        while True:
            kind, val, line = self.peek()
            if kind == "EOF":
                raise OpenStepError("数组 ( 未闭合")
            if kind == "P" and val == ")":
                self.take()
                self.paren_close += 1
                return out
            out.append(self.value())
            kind, val, _ = self.peek()
            if kind == "P" and val == ",":
                self.take()
            elif kind == "P" and val == ")":
                continue
            else:
                raise OpenStepError("第 %d 行：数组元素后缺少逗号" % line)


def parse_pbxproj(text: str):
    p = Parser(tokenize(text))
    root = p.value()
    if p.peek()[0] != "EOF":
        raise OpenStepError("根对象之后存在多余内容")
    if not isinstance(root, dict):
        raise OpenStepError("根对象不是字典")
    return root, p


# --------------------------------------------------------------------------
# pbxproj 精确文本编辑
# --------------------------------------------------------------------------
CFG_BLOCK_RE_CACHE = {}


def cfg_block_re(cid):
    if cid not in CFG_BLOCK_RE_CACHE:
        CFG_BLOCK_RE_CACHE[cid] = re.compile(
            r"(?m)^(\t\t" + re.escape(cid)
            + r"(?:[ \t]+/\*[^\n]*?\*/)?[ \t]*=[ \t]*\{\r?\n)"
            r"(.*?)"
            r"(^\t\t\};\r?\n)",
            re.S | re.M,
        )
    return CFG_BLOCK_RE_CACHE[cid]


BS_RE = re.compile(
    r"(?m)^(\t\t\tbuildSettings = \{\r?\n)(.*?)(^\t\t\t\};\r?\n)", re.S | re.M
)


def upsert_settings(text: str, cid: str, settings: dict) -> str:
    """在指定 XCBuildConfiguration 的 buildSettings 内做逐行精确替换 / 追加。"""
    m = cfg_block_re(cid).search(text)
    if not m:
        raise PatchError("找不到 XCBuildConfiguration 块：%s" % cid)
    block = m.group(2)
    bs = BS_RE.search(block)
    if not bs:
        raise PatchError("%s 内找不到 buildSettings 块" % cid)
    body = bs.group(2)
    missing = []
    for key, val in settings.items():
        line_re = re.compile(r"(?m)^(\t{4})" + re.escape(key) + r" = [^\n]*;$")
        if line_re.search(body):
            body = line_re.sub(lambda mm, k=key, v=val: "%s%s = %s;" % (mm.group(1), k, v), body, count=1)
        else:
            missing.append((key, val))
    if missing:
        body += "".join("\t\t\t\t%s = %s;\n" % (k, v) for k, v in sorted(missing))
    new_block = block[: bs.start(2)] + body + block[bs.end(2) :]
    return text[: m.start(2)] + new_block + text[m.end(2) :]


def scrub_bundle_ids(text: str) -> str:
    """把上游 kazumi 包名全部替换为动漫共和国包名，保留 .RunnerTests 后缀。"""
    pat = re.compile(r"(?m)^([ \t]*PRODUCT_BUNDLE_IDENTIFIER[ \t]*=[ \t]*)([^;\r\n]+)(;)")

    def repl(mm):
        val = mm.group(2).strip()
        if "kazumi" in val.lower():
            val = BUNDLE_ID + (".RunnerTests" if val.endswith(".RunnerTests") else "")
        return mm.group(1) + val + mm.group(3)

    return pat.sub(repl, text)


def add_entitlements_reference(text: str) -> str:
    if ENT_ID in text:
        return text
    end_marker = "/* End PBXFileReference section */"
    if end_marker not in text:
        raise PatchError("找不到 PBXFileReference 段结束标记")
    ref_line = (
        "\t\t%s /* Runner.entitlements */ = {isa = PBXFileReference; "
        'lastKnownFileType = text.plist.entitlements; path = Runner.entitlements; '
        'sourceTree = "<group>"; };\n' % ENT_ID
    )
    text = text.replace(end_marker, ref_line + end_marker, 1)
    child_re = re.compile(
        r"(?m)^([ \t]*)97C147021CF9000F007C117D /\* Info\.plist \*/,[ \t]*(\r?\n)"
    )
    m = child_re.search(text)
    if not m:
        raise PatchError("找不到 Runner group 的 Info.plist 子节点")
    child = "%s%s /* Runner.entitlements */,%s" % (m.group(1), ENT_ID, m.group(2))
    return text[: m.end()] + child + text[m.end() :]


def apply_pbxproj(text: str) -> str:
    text = scrub_bundle_ids(text)
    for cid in RUNNERTESTS_IDS:
        text = upsert_settings(text, cid, {
            "PRODUCT_BUNDLE_IDENTIFIER": BUNDLE_ID + ".RunnerTests",
            "MARKETING_VERSION": MARKETING,
            "CURRENT_PROJECT_VERSION": BUILD_NUM,
        })
    for label, cid in CONFIGS.items():
        settings = dict(SETTINGS_TEXT)
        if cid in RUNNER_TARGET_IDS:
            settings.update(ENT_TEXT)
        text = upsert_settings(text, cid, settings)
    return add_entitlements_reference(text)


# --------------------------------------------------------------------------
# Podfile / xcscheme / plist / xcconfig
# --------------------------------------------------------------------------
PODFILE_PLATFORM_OLD = (
    "# Uncomment this line to define a global platform for your project\n"
    "# platform :ios, '15.0'\n"
)
PODFILE_PLATFORM_NEW = "# Global iOS deployment target\nplatform :ios, '15.0'\n"


def apply_podfile(text: str) -> str:
    if not re.search(r"(?m)^\s*platform\s+:ios\s*,\s*'13\.0'\s*$", text):
        if PODFILE_PLATFORM_OLD in text:
            text = text.replace(PODFILE_PLATFORM_OLD, PODFILE_PLATFORM_NEW, 1)
        elif re.search(r"(?m)^#\s*platform\s*:ios", text):
            text = re.sub(r"(?m)^#\s*platform\s*:ios[^\n]*$", "platform :ios, '15.0'", text, count=1)
        else:
            text = PODFILE_PLATFORM_NEW + text
    if "CODE_SIGNING_ALLOWED" not in text:
        m = re.search(r"(?m)^([ \t]*)flutter_additional_ios_build_settings\(target\)[ \t]*\r?\n", text)
        if not m:
            raise PatchError("Podfile 中找不到 flutter_additional_ios_build_settings(target)")
        ind = m.group(1)
        eol = "\r\n" if m.group(0).endswith("\r\n") else "\n"
        add = (
            eol.join([
                ind + "target.build_configurations.each do |config|",
                ind + "  config.build_settings['CODE_SIGNING_ALLOWED'] = 'NO'",
                ind + "  config.build_settings['IPHONEOS_DEPLOYMENT_TARGET'] = '15.0'",
                ind + "end",
            ])
            + eol
        )
        text = text[: m.end()] + add + text[m.end() :]
    return text


def apply_xcscheme(text: str) -> str:
    for action in ("LaunchAction", "ProfileAction", "ArchiveAction"):
        pat = re.compile(r"(<" + action + r"\s+buildConfiguration\s*=\s*)\"[^\"]*\"")
        if not pat.search(text):
            raise PatchError("xcscheme 中找不到 <%s buildConfiguration=...>" % action)
        text = pat.sub(lambda mm: mm.group(1) + '"Release"', text, count=1)
    return text


def apply_appframework(text: str) -> str:
    if re.search(r"<key>MinimumOSVersion</key>", text):
        return re.sub(
            r"(<key>MinimumOSVersion</key>\s*<string>)[^<]*(</string>)",
            lambda mm: mm.group(1) + DEPLOY + mm.group(2),
            text,
            count=1,
        )
    if "</dict>" not in text:
        raise PatchError("AppFrameworkInfo.plist 中找不到 </dict>")
    ins = "  <key>MinimumOSVersion</key>\n  <string>%s</string>\n" % DEPLOY
    return text.replace("</dict>", ins + "</dict>", 1)


XCCONFIG_FALLBACK = [
    ("PRODUCT_BUNDLE_IDENTIFIER", BUNDLE_ID),
    ("DEVELOPMENT_TEAM", TEAM_ID),
]


def apply_xcconfig(text: str) -> str:
    if '#include "Generated.xcconfig"' not in text:
        raise PatchError("xcconfig 缺少 #include \"Generated.xcconfig\"，拒绝修改")
    eol = "\r\n" if "\r\n" in text else "\n"
    for key, val in XCCONFIG_FALLBACK:
        pat = re.compile(r"(?m)^\s*" + re.escape(key) + r"\s*=[^\r\n]*$")
        if pat.search(text):
            text = pat.sub(lambda mm, k=key, v=val: "%s=%s" % (k, v), text, count=1)
        else:
            text = text.rstrip("\r\n") + eol + "%s=%s" % (key, val) + eol
    return text


# --------------------------------------------------------------------------
# apply / rollback / status
# --------------------------------------------------------------------------
def backup_once(p: Path, absent_marker=False):
    """首次 apply 时建立备份。absent_marker=True 时，若文件原本不存在则写 0 字节
    哨兵备份（表示"原本不存在，rollback 时删除"），从而保证重复 apply 不破坏原始状态。"""
    bak = Path(str(p) + BAK)
    if bak.exists():
        return
    if p.exists():
        shutil.copy2(str(p), str(bak))
    elif absent_marker:
        bak.write_bytes(b"")


def cmd_apply(project_root: Path):
    P = paths(project_root)
    for key in ("pbxproj", "podfile", "xcscheme", "appframework", "debug_xcconfig", "release_xcconfig"):
        if not P[key].exists():
            raise PatchError("缺少目标文件：%s" % P[key])
    for key, p in P.items():
        backup_once(p, absent_marker=(key == "entitlements"))

    jobs = [
        ("pbxproj", apply_pbxproj),
        ("podfile", apply_podfile),
        ("xcscheme", apply_xcscheme),
        ("appframework", apply_appframework),
        ("debug_xcconfig", apply_xcconfig),
        ("release_xcconfig", apply_xcconfig),
    ]
    for key, fn in jobs:
        text, eol = load_text(P[key])
        save_text(P[key], fn(text), eol)

    # 新建 entitlements（空能力集，不引入任何 capability）
    if not P["entitlements"].exists():
        save_text(P["entitlements"], ENTITLEMENTS_PLIST, "\n")

    print("apply 完成：%d 个文件已处理；备份后缀 %s" % (len(P), BAK))
    print("运行  python ios_project_patch.py verify  进行断言检查")


def cmd_rollback(project_root: Path):
    P = paths(project_root)
    restored = 0
    for key, p in P.items():
        bak = Path(str(p) + BAK)
        if not bak.exists():
            continue
        if bak.stat().st_size == 0:
            # 0 字节哨兵：该文件原本不存在，由 apply 新建
            if p.exists():
                p.unlink()
            print("删除新建文件 %s" % p)
        else:
            shutil.copy2(str(bak), str(p))
            restored += 1
            print("还原 %s" % p)
        bak.unlink()
    print("rollback 完成：还原 %d 个文件" % restored)


def cmd_status(project_root: Path):
    P = paths(project_root)
    print("工程根目录: %s" % project_root)
    print("%-20s %-8s %-8s %-8s %s" % ("文件", "存在", "备份", "sha256", "路径"))
    all_bak = True
    for key, p in P.items():
        bak = Path(str(p) + BAK)
        if not bak.exists():
            all_bak = False
        print(
            "%-20s %-8s %-8s %-8s %s"
            % (key, "是" if p.exists() else "否", "是" if bak.exists() else "否", sha8(p), p)
        )
    pbx = P["pbxproj"].read_bytes().decode("utf-8") if P["pbxproj"].exists() else ""
    print("\n补丁状态: %s" % ("已应用(备份齐全)" if all_bak and BUNDLE_ID in pbx else "未应用 / 部分应用"))


# --------------------------------------------------------------------------
# verify
# --------------------------------------------------------------------------
def cmd_verify(project_root: Path):
    P = paths(project_root)
    checks = []

    def chk(name, cond, detail=""):
        checks.append((name, bool(cond), detail))

    print("=" * 74)
    print("动漫共和国 iOS 工程适配 · verify")
    print("工程根目录: %s" % project_root)
    print("=" * 74)

    # --- 文件存在 ---
    for key, p in P.items():
        chk("[文件] %s 存在" % key, p.exists(), str(p))

    # --- 0. pbxproj 语法自检 ---
    pbx_text = P["pbxproj"].read_bytes().decode("utf-8") if P["pbxproj"].exists() else ""
    root = None
    parser = None
    try:
        root, parser = parse_pbxproj(pbx_text)
        chk("[语法] OpenStep 解析成功", True)
    except OpenStepError as e:
        chk("[语法] OpenStep 解析成功", False, str(e))
    if parser is not None:
        chk(
            "[语法] 花括号配对 { }",
            parser.brace_open == parser.brace_close and parser.brace_open > 0,
            "open=%d close=%d" % (parser.brace_open, parser.brace_close),
        )
        chk(
            "[语法] 圆括号配对 ( )",
            parser.paren_open == parser.paren_close,
            "open=%d close=%d" % (parser.paren_open, parser.paren_close),
        )
        chk(
            "[语法] 字典条目分号配对",
            parser.dict_entries == parser.semicolons,
            "entries=%d semicolons=%d" % (parser.dict_entries, parser.semicolons),
        )
        chk("[语法] 无重复 ID / 重复键", not parser.dupes, str(parser.dupes[:3]))
        chk(
            "[语法] PBXNativeTarget 段存在",
            "/* Begin PBXNativeTarget section */" in pbx_text
            and "/* End PBXNativeTarget section */" in pbx_text,
        )
        objects = root.get("objects", {}) if isinstance(root, dict) else {}
        natives = [v for v in objects.values() if isinstance(v, dict) and v.get("isa") == "PBXNativeTarget"]
        chk("[语法] PBXNativeTarget 对象 >= 1", len(natives) >= 1, "count=%d" % len(natives))
        bad_ids = [k for k in objects if not re.fullmatch(r"[0-9A-F]{24}", k)]
        chk("[语法] objects 键均为 24 位十六进制 ID", not bad_ids, str(bad_ids[:3]))

    # --- 1. build settings ---
    objects = root.get("objects", {}) if isinstance(root, dict) else {}
    matrix = {}
    for label, cid in CONFIGS.items():
        obj = objects.get(cid)
        bs = obj.get("buildSettings") if isinstance(obj, dict) else None
        chk("[配置] %s 块存在" % label, isinstance(bs, dict), cid)
        if not isinstance(bs, dict):
            continue
        expected = dict(SETTINGS_PARSED)
        if cid in RUNNER_TARGET_IDS:
            expected.update(ENT_PARSED)
        matrix[label] = bs
        for key, want in expected.items():
            got = bs.get(key)
            chk(
                "[设置] %s / %s = %s" % (label, key, want),
                got == want,
                "实际=%r" % got,
            )
    for cid in RUNNERTESTS_IDS:
        bs = objects.get(cid, {}).get("buildSettings", {})
        chk(
            "[设置] RunnerTests %s 包名" % cid,
            bs.get("PRODUCT_BUNDLE_IDENTIFIER") == BUNDLE_ID + ".RunnerTests",
            "实际=%r" % bs.get("PRODUCT_BUNDLE_IDENTIFIER"),
        )
        chk(
            "[设置] RunnerTests %s MARKETING_VERSION" % cid,
            bs.get("MARKETING_VERSION") == MARKETING,
            "实际=%r" % bs.get("MARKETING_VERSION"),
        )
        chk(
            "[设置] RunnerTests %s CURRENT_PROJECT_VERSION" % cid,
            bs.get("CURRENT_PROJECT_VERSION") == BUILD_NUM,
            "实际=%r" % bs.get("CURRENT_PROJECT_VERSION"),
        )
    chk("[设置] pbxproj 无残留 kazumi 包名", "kazumi" not in pbx_text.lower())
    for key in ("PRODUCT_NAME", "INFOPLIST_FILE", "SUPPORTED_PLATFORMS", "SDKROOT"):
        chk("[保留] 仍有 %s" % key, key in pbx_text)
    chk(
        "[保留] CODE_SIGN_ENTITLEMENTS 文件引用存在",
        ENT_ID in pbx_text and pbx_text.count(ENT_ID) == 2,
        "出现次数=%d" % pbx_text.count(ENT_ID),
    )

    # --- 2. EXCLUDED_ARCHS ---
    arch_lines = [
        ln for ln in pbx_text.splitlines() if "EXCLUDED_ARCHS" in ln
    ]
    gen = project_root / "ios" / "Flutter" / "Generated.xcconfig"
    gen_lines = []
    if gen.exists():
        gen_lines = [ln for ln in gen.read_bytes().decode("utf-8", "replace").splitlines() if "EXCLUDED_ARCHS" in ln]
    chk(
        "[架构] pbxproj 未排除 arm64 (真机/模拟器)",
        not any("arm64" in ln for ln in arch_lines),
        "EXCLUDED_ARCHS 行数=%d" % len(arch_lines),
    )
    chk(
        "[架构] Generated.xcconfig 未排除 arm64",
        not any("arm64" in ln for ln in gen_lines),
        "; ".join(gen_lines) if gen_lines else "无 EXCLUDED_ARCHS 行",
    )

    # --- 3. Podfile ---
    pod = P["podfile"].read_bytes().decode("utf-8") if P["podfile"].exists() else ""
    chk("[Podfile] platform :ios, '15.0' 生效", bool(re.search(r"(?m)^\s*platform\s+:ios\s*,\s*'13\.0'\s*$", pod)))
    post = pod[pod.find("post_install do |installer|") :] if "post_install do |installer|" in pod else ""
    chk("[Podfile] post_install 设置 CODE_SIGNING_ALLOWED = NO", "config.build_settings['CODE_SIGNING_ALLOWED'] = 'NO'" in post)
    chk("[Podfile] post_install 设置 IPHONEOS_DEPLOYMENT_TARGET = 15.0", "config.build_settings['IPHONEOS_DEPLOYMENT_TARGET'] = '15.0'" in post)
    chk("[Podfile] post_install 遍历 target.build_configurations", "target.build_configurations.each do |config|" in post)
    for token in ("flutter_ios_podfile_setup", "require File.expand_path", "podhelper",
                  "flutter_install_all_ios_pods", "use_frameworks!", "target 'Runner' do",
                  "flutter_additional_ios_build_settings(target)"):
        chk("[Podfile] 保留 %s" % token, token in pod)

    # --- 4. Runner.xcscheme ---
    try:
        scheme = ET.fromstring(P["xcscheme"].read_bytes())
        for action in ("LaunchAction", "ArchiveAction", "ProfileAction"):
            el = scheme.find(action)
            chk(
                "[Scheme] %s.buildConfiguration = Release" % action,
                el is not None and el.get("buildConfiguration") == "Release",
                "实际=%r" % (el.get("buildConfiguration") if el is not None else None),
            )
        aa = scheme.find("ArchiveAction")
        chk("[Scheme] ArchiveAction.revealArchiveInOrganizer 保留", aa is not None and aa.get("revealArchiveInOrganizer") == "YES")
        chk("[Scheme] BuildActionEntry 指向 Runner.app", scheme.find("BuildAction/BuildActionEntries/BuildActionEntry") is not None)
    except Exception as e:
        chk("[Scheme] XML 解析成功", False, str(e))

    # --- 5. AppFrameworkInfo.plist ---
    try:
        d = plistlib.loads(P["appframework"].read_bytes())
        chk("[AppFramework] XML plist 解析成功", True)
        chk("[AppFramework] MinimumOSVersion = 15.0", d.get("MinimumOSVersion") == DEPLOY, "实际=%r" % d.get("MinimumOSVersion"))
        chk("[AppFramework] CFBundleIdentifier 保留", d.get("CFBundleIdentifier") == "io.flutter.flutter.app", "实际=%r" % d.get("CFBundleIdentifier"))
        for key in ("CFBundleExecutable", "CFBundleName", "CFBundlePackageType",
                    "CFBundleShortVersionString", "CFBundleVersion", "CFBundleInfoDictionaryVersion"):
            chk("[AppFramework] 保留键 %s" % key, key in d)
    except Exception as e:
        chk("[AppFramework] XML plist 解析成功", False, str(e))

    # --- 6. xcconfig 兜底 ---
    for key in ("debug_xcconfig", "release_xcconfig"):
        t = P[key].read_bytes().decode("utf-8") if P[key].exists() else ""
        chk("[xcconfig] %s 保留 #include \"Generated.xcconfig\"" % key, '#include "Generated.xcconfig"' in t)
        for k, v in XCCONFIG_FALLBACK:
            chk("[xcconfig] %s 含 %s=%s" % (key, k, v), re.search(r"(?m)^\s*%s\s*=\s*%s\s*$" % (re.escape(k), re.escape(v)), t) is not None)

    # --- 7. entitlements ---
    try:
        ed = plistlib.loads(P["entitlements"].read_bytes())
        chk("[entitlements] 文件存在且为合法 plist", isinstance(ed, dict))
    except Exception as e:
        chk("[entitlements] 文件存在且为合法 plist", False, str(e))

    # --- 输出 ---
    print()
    print("-" * 74)
    print("逐项断言：")
    for name, ok, detail in checks:
        print("  %s %-62s %s" % ("[PASS]" if ok else "[FAIL]", name, detail if (detail and not ok) else ""))
    print("-" * 74)

    print("\nRunner target 三套配置最终值（Debug / Release / Profile）：")
    keys = sorted(set(SETTINGS_PARSED) | set(ENT_PARSED))
    print("  %-42s %-24s %-24s %-24s" % ("SETTING", "Debug", "Release", "Profile"))
    for k in keys:
        vals = [str(matrix.get("Runner/%s" % c, {}).get(k, "<缺失>")) for c in ("Debug", "Release", "Profile")]
        print("  %-42s %-24s %-24s %-24s" % (k, vals[0], vals[1], vals[2]))

    n_pass = sum(1 for _, ok, _ in checks if ok)
    print("\nRESULT: %s  (%d/%d)" % ("PASS" if n_pass == len(checks) else "FAIL", n_pass, len(checks)))
    return 0 if n_pass == len(checks) else 1


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="动漫共和国 iOS 工程适配补丁")
    ap.add_argument("command", choices=["apply", "rollback", "verify", "status"])
    ap.add_argument("--project-root", default=DEFAULT_PROJECT_ROOT,
                    help="Flutter 工程根目录（默认 %s）" % DEFAULT_PROJECT_ROOT)
    args = ap.parse_args()
    root = Path(args.project_root)
    if not (root / "ios" / "Runner.xcodeproj").is_dir():
        print("错误：找不到 iOS 工程目录 %s" % (root / "ios" / "Runner.xcodeproj"), file=sys.stderr)
        return 2
    try:
        if args.command == "apply":
            cmd_apply(root)
            return 0
        if args.command == "rollback":
            cmd_rollback(root)
            return 0
        if args.command == "status":
            cmd_status(root)
            return 0
        return cmd_verify(root)
    except (PatchError, OpenStepError, OSError, UnicodeDecodeError) as e:
        print("错误：%s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
