#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""动漫共和国 · iOS Runner 资源补丁（幂等）

用法:
  python ios_plist_patch.py apply    [--root PATH]...
  python ios_plist_patch.py rollback [--root PATH]...
  python ios_plist_patch.py verify   [--root PATH]...
  python ios_plist_patch.py status   [--root PATH]...

默认 root: D:/kazumi_toolchain/proj
--root 可重复指定，用于把同一组改动复现到任意工程副本。

只读/只写清单（相对 root）:
  ios/Runner/Info.plist
  ios/Runner/Base.lproj/LaunchScreen.storyboard
  ios/Runner/Base.lproj/Main.storyboard                       (只读校验)
  ios/Runner/Assets.xcassets/LaunchImage.imageset/           (Contents.json 只读校验)
  ios/Runner/Assets.xcassets/LaunchBackground.imageset/      (Contents.json 只读校验 + 两张图片)
  ios/Runner.xcodeproj/project.pbxproj                       (只读校验部署目标)

备份: 原文件同目录下 <文件名>.pre-ios.bak
"""

import argparse
import binascii
import json
import plistlib
import re
import struct
import sys
import zlib
import xml.etree.ElementTree as ET
from pathlib import Path

# ----------------------------------------------------------------------------
# 常量
# ----------------------------------------------------------------------------
BRAND = "动漫共和国"
DEFAULT_ROOT = Path("D:/kazumi_toolchain/proj")
BAK_SUFFIX = ".pre-ios.bak"

# 影视风蓝 #0083FF
BRAND_BLUE = (0x00, 0x83, 0xFF)
BRAND_DARK_BLUE = (0x0A, 0x1A, 0x2F)
BRAND_BLUE_FLOATS = (0.0, 131.0 / 255.0, 1.0)  # red, green, blue (sRGB)

INFO_PLIST_REL = "ios/Runner/Info.plist"
LAUNCH_SB_REL = "ios/Runner/Base.lproj/LaunchScreen.storyboard"
MAIN_SB_REL = "ios/Runner/Base.lproj/Main.storyboard"
LAUNCH_IMG_JSON_REL = "ios/Runner/Assets.xcassets/LaunchImage.imageset/Contents.json"
LAUNCH_BG_JSON_REL = "ios/Runner/Assets.xcassets/LaunchBackground.imageset/Contents.json"
BG_PNG_REL = "ios/Runner/Assets.xcassets/LaunchBackground.imageset/background.png"
DARK_BG_PNG_REL = "ios/Runner/Assets.xcassets/LaunchBackground.imageset/darkbackground.png"
PBXPROJ_REL = "ios/Runner.xcodeproj/project.pbxproj"

# 会被 apply 改动的文件（备份/回滚只覆盖这些）
WRITABLE_RELS = (INFO_PLIST_REL, LAUNCH_SB_REL, BG_PNG_REL, DARK_BG_PNG_REL)
MANAGED_RELS = (
    INFO_PLIST_REL, LAUNCH_SB_REL, MAIN_SB_REL,
    LAUNCH_IMG_JSON_REL, LAUNCH_BG_JSON_REL, BG_PNG_REL, DARK_BG_PNG_REL,
)

USAGE_DESCRIPTIONS = {
    "NSPhotoLibraryUsageDescription": "用于读取相册里的图片，方便你选取番剧封面、头像或分享截图。",
    "NSPhotoLibraryAddUsageDescription": "用于将番剧封面、剧照和播放截图保存到相册。",
    "NSCameraUsageDescription": "用于拍摄照片，方便你添加番剧封面或扫描二维码导入番剧源。",
    "NSMicrophoneUsageDescription": "用于在播放视频、语音搜索或本地投屏时录入声音。",
    "NSLocalNetworkUsageDescription": "用于发现并连接同一局域网内的投屏设备，把番剧视频投放到电视上播放。",
    "NSUserTrackingUsageDescription": "用于了解你的番剧偏好，为你推荐更感兴趣的内容。",
}
USAGE_TOPIC_WORDS = ("保存", "图片", "相册", "播放", "视频", "投屏", "局域网",
                     "封面", "截图", "番剧", "声音", "照片", "内容")
USAGE_FORBIDDEN_WORDS = ("合规", "法律", "法规", "风险", "免责", "隐私政策", "声明")

ATS_KEYS = ("NSAllowsArbitraryLoads", "NSAllowsArbitraryLoadsInWebContent",
            "NSAllowsLocalNetworking")

IPHONE_ORIENTATIONS = (
    "UIInterfaceOrientationPortrait",
    "UIInterfaceOrientationLandscapeLeft",
    "UIInterfaceOrientationLandscapeRight",
)
IPAD_ORIENTATIONS = (
    "UIInterfaceOrientationPortrait",
    "UIInterfaceOrientationPortraitUpsideDown",
    "UIInterfaceOrientationLandscapeLeft",
    "UIInterfaceOrientationLandscapeRight",
)
VALID_STATUS_BAR_STYLES = ("UIStatusBarStyleDefault", "UIStatusBarStyleLightContent",
                           "UIStatusBarStyleDarkContent")

# LaunchScreen.storyboard 原始 Auto Layout 约束 id（改动后必须原样保留）
ORIGINAL_CONSTRAINT_IDS = {
    "3T2-ad-Qdv", "RPx-PI-7Xg", "SdS-ul-q2q", "Swv-Gf-Rwn",
    "TQA-XW-tRk", "duK-uY-Gun", "kV7-tw-vXt", "xPn-NY-SIU",
}
# 技术标识符 / URL scheme / 查询 scheme 中允许保留 kazumi 的路径前缀
TECH_KAZUMI_PATH_PREFIXES = ("CFBundleURLTypes", "LSApplicationQueriesSchemes")

OLD_BRAND_TOKENS = re.compile(r"kazumi|囧次元", re.IGNORECASE)

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass


# ----------------------------------------------------------------------------
# 纯标准库 PNG（1x1 RGB）生成与解析，避免第三方依赖
# ----------------------------------------------------------------------------
def _png_chunk(tag, payload):
    return (struct.pack(">I", len(payload)) + tag + payload
            + struct.pack(">I", binascii.crc32(tag + payload) & 0xFFFFFFFF))


def make_1x1_rgb_png(rgb):
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)  # 1x1, 8bit, RGB
    raw = b"\x00" + bytes(rgb)  # filter type 0 + 一个像素
    return (b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"IDAT", zlib.compress(raw, 9))
            + _png_chunk(b"IEND", b""))


def read_1x1_rgb_pixel(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("不是合法 PNG")
    pos, idat, color_type = 8, b"", None
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            color_type = struct.unpack(">IIBBBBB", payload)[3]
        elif tag == b"IDAT":
            idat += payload
        elif tag == b"IEND":
            break
    raw = zlib.decompress(idat)
    if raw[0] != 0:
        raise ValueError("不支持的 PNG filter")
    if color_type not in (2, 6):
        raise ValueError("仅支持 RGB / RGBA PNG")
    return (raw[1], raw[2], raw[3])


# ----------------------------------------------------------------------------
# 目标内容构造
# ----------------------------------------------------------------------------
def build_info_plist_bytes(original_bytes):
    """以现有 plist 为基底（保留全部原有键与顺序），只覆盖/补齐目标键。"""
    data = plistlib.loads(original_bytes)
    if not isinstance(data, dict):
        raise ValueError("Info.plist 根节点不是 dict")

    # [1] 品牌与 Bundle 标识
    data["CFBundleDisplayName"] = BRAND
    data["CFBundleName"] = BRAND
    data["CFBundleIdentifier"] = "$(PRODUCT_BUNDLE_IDENTIFIER)"

    # [2] 部署目标由 pbxproj 的 IPHONEOS_DEPLOYMENT_TARGET = 15.0 控制，plist 不重复硬写
    data.pop("MinimumOSVersion", None)
    data.pop("LSMinimumSystemVersion", None)
    data.setdefault("CFBundleInfoDictionaryVersion", "6.0")
    data.setdefault("CFBundlePackageType", "APPL")

    # [3] ATS：番剧源 / B 站弹幕接口 / 图片 CDN（含 http）与本地投屏
    ats = data.get("NSAppTransportSecurity")
    if not isinstance(ats, dict):
        ats = {}
    for key in ATS_KEYS:
        ats[key] = True
    data["NSAppTransportSecurity"] = ats

    # [4] 权限用途描述（中文）
    for key, text in USAGE_DESCRIPTIONS.items():
        data[key] = text
    data.pop("NSFileProviderDomainUsageDescription", None)

    # [5] 本地化 / 加密声明 / 方向 / 状态栏与启动屏
    data["CFBundleDevelopmentRegion"] = "zh-Hans"
    loc = data.get("CFBundleLocalizations")
    if not isinstance(loc, list):
        loc = []
    if "zh-Hans" not in loc:
        loc.append("zh-Hans")
    data["CFBundleLocalizations"] = loc
    data["ITSAppUsesNonExemptEncryption"] = False
    data["UISupportedInterfaceOrientations"] = list(IPHONE_ORIENTATIONS)
    data["UISupportedInterfaceOrientations~ipad"] = list(IPAD_ORIENTATIONS)
    data["UIViewControllerBasedStatusBarAppearance"] = False
    data["UIStatusBarStyle"] = "UIStatusBarStyleDefault"
    data["UILaunchStoryboardName"] = "LaunchScreen"
    data.setdefault("UIStatusBarHidden", False)

    # [6] 技术键（URL scheme / URLName / 查询 scheme / 后台任务 id）原样保留，不动

    return plistlib.dumps(data, fmt=plistlib.FMT_XML, sort_keys=False)


def build_launch_screen_bytes(original_bytes):
    """只改 backgroundColor 属性与可见文字，其余 XML 结构 / Auto Layout 约束原样保留。"""
    text = original_bytes.decode("utf-8")

    color_re = re.compile(r'<color\s+key="backgroundColor"[^>]*/>')
    match = color_re.search(text)
    if match is None:
        raise ValueError("LaunchScreen.storyboard 缺少 backgroundColor 定义")
    tag = match.group(0)
    red, green, blue = BRAND_BLUE_FLOATS
    new_tag = re.sub(r'\bred="[^"]*"', 'red="%s"' % ("%g" % red), tag)
    new_tag = re.sub(r'\bgreen="[^"]*"', 'green="%s"' % ("%.16g" % green), new_tag)
    new_tag = re.sub(r'\bblue="[^"]*"', 'blue="%s"' % ("%g" % blue), new_tag)
    if "red=" not in new_tag:  # 原本用 white=1 之类写法时补齐
        new_tag = new_tag[:-2] + (' red="%s" green="%s" blue="%s"/>' % ("%g" % red, "%.16g" % green, "%g" % blue))
    text = text[:match.start()] + new_tag + text[match.end():]

    # 可见文字：只改 <label text="..."> / <string key="text">，不触碰 id、image 等技术属性
    label_re = re.compile(r'(<label\b[^>]*?\btext=")([^"]*)(")')
    text = label_re.sub(lambda m: m.group(1) + BRAND + m.group(3), text)
    text = re.sub(r'(<string\s+key="text">)([^<]*)(</string>)',
                  lambda m: m.group(1) + BRAND + m.group(3), text)

    ET.fromstring(text)  # 保证写回前仍是合法 XML
    return text.encode("utf-8")


def build_targets(root):
    """返回 {相对路径: 目标字节}；读取失败由调用方报错。"""
    targets = {}
    targets[INFO_PLIST_REL] = build_info_plist_bytes((root / INFO_PLIST_REL).read_bytes())
    targets[LAUNCH_SB_REL] = build_launch_screen_bytes((root / LAUNCH_SB_REL).read_bytes())
    targets[BG_PNG_REL] = make_1x1_rgb_png(BRAND_BLUE)
    targets[DARK_BG_PNG_REL] = make_1x1_rgb_png(BRAND_DARK_BLUE)
    return targets


def bak_path(root, rel):
    p = root / rel
    return p.with_name(p.name + BAK_SUFFIX)


# ----------------------------------------------------------------------------
# 命令实现
# ----------------------------------------------------------------------------
def cmd_apply(root):
    targets = build_targets(root)  # 先全部构造成功再落盘，避免半途状态
    changed, skipped = [], []
    for rel, payload in targets.items():
        path, bak = root / rel, bak_path(root, rel)
        current = path.read_bytes()
        if not bak.exists():
            bak.write_bytes(current)  # 备份只创建一次，保证 rollback 回到最初状态
        if current != payload:
            path.write_bytes(payload)
            changed.append(rel)
        else:
            skipped.append(rel)
    for rel in changed:
        print("  [写入] %s" % rel)
    for rel in skipped:
        print("  [已是目标] %s" % rel)
    print("  apply: %d 个文件写入, %d 个文件无需改动" % (len(changed), len(skipped)))
    return True


def cmd_rollback(root):
    restored, absent = 0, 0
    for rel in WRITABLE_RELS:
        path, bak = root / rel, bak_path(root, rel)
        if bak.exists():
            path.write_bytes(bak.read_bytes())
            bak.unlink()
            print("  [恢复] %s" % rel)
            restored += 1
        else:
            absent += 1
    print("  rollback: 恢复 %d 个文件, 无备份 %d 个文件（已是未打补丁状态）" % (restored, absent))
    return True


def cmd_status(root):
    print("root: %s" % root)
    try:
        data = plistlib.loads((root / INFO_PLIST_REL).read_bytes())
    except Exception as exc:
        print("  Info.plist 读取失败: %s" % exc)
        data = {}
    print("  %-62s %-12s %s" % ("文件", "补丁状态", "备份"))
    for rel in MANAGED_RELS:
        path, bak = root / rel, bak_path(root, rel)
        exists = "存在" if path.exists() else "缺失"
        has_bak = "有" if bak.exists() else "无"
        state = "只读/未改动" if rel not in WRITABLE_RELS else "—"
        if rel in WRITABLE_RELS and path.exists():
            try:
                target = build_targets(root)[rel]
                state = "已打补丁" if path.read_bytes() == target else "未打补丁"
            except Exception as exc:
                state = "目标构造失败(%s)" % exc
        print("  %-62s %-12s %s / %s" % (rel, state, exists, has_bak))
    print("  Info.plist 关键键:")
    for key in ("CFBundleDisplayName", "CFBundleName", "CFBundleIdentifier",
                "CFBundleDevelopmentRegion", "CFBundleLocalizations",
                "ITSAppUsesNonExemptEncryption", "NSAppTransportSecurity",
                "UIViewControllerBasedStatusBarAppearance", "UIStatusBarStyle",
                "UILaunchStoryboardName", "UISupportedInterfaceOrientations",
                "UISupportedInterfaceOrientations~ipad"):
        print("    %s = %r" % (key, data.get(key, "<缺失>")))
    for key in USAGE_DESCRIPTIONS:
        print("    %s = %r" % (key, data.get(key, "<缺失>")))
    return True


# ----------------------------------------------------------------------------
# verify：7 大项逐项断言，plist 一律用 plistlib 解析
# ----------------------------------------------------------------------------
class Checker:
    def __init__(self):
        self.total = 0
        self.failed = 0

    def ok(self, cond, desc, detail=""):
        self.total += 1
        if not cond:
            self.failed += 1
        suffix = (" | " + detail) if detail else ""
        print("  %s %s%s" % ("PASS" if cond else "FAIL", desc, suffix))
        return bool(cond)


def _walk_strings(node, path=""):
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from _walk_strings(value, (path + "." if path else "") + str(key))
    elif isinstance(node, list):
        for idx, value in enumerate(node):
            yield from _walk_strings(value, "%s[%d]" % (path, idx))


def _has_cjk(text):
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def _pbx_deployment_targets(root):
    path = root / PBXPROJ_REL
    if not path.exists():
        return []
    source = path.read_text(encoding="utf-8", errors="replace")
    return [v.strip().strip('"') for v in
            re.findall(r"IPHONEOS_DEPLOYMENT_TARGET\s*=\s*([^;]+);", source)]


def cmd_verify(root):
    print("=" * 72)
    print("动漫共和国 iOS Runner 补丁 · verify")
    print("root: %s" % root)
    print("=" * 72)
    ck = Checker()

    # 解析 plist（不靠字符串匹配）
    try:
        plist = plistlib.loads((root / INFO_PLIST_REL).read_bytes())
        plist_ok = isinstance(plist, dict)
    except Exception as exc:
        plist, plist_ok = {}, False
        print("  Info.plist 解析异常: %s" % exc)
    ck.ok(plist_ok, "Info.plist 可被 plistlib 解析且根节点为 dict")

    # ---- [1] 品牌名与 Bundle 标识 -------------------------------------------
    print("[1] CFBundleDisplayName / CFBundleName / CFBundleIdentifier")
    ck.ok(plist.get("CFBundleDisplayName") == BRAND,
          "CFBundleDisplayName == 动漫共和国", repr(plist.get("CFBundleDisplayName")))
    ck.ok(plist.get("CFBundleName") == BRAND,
          "CFBundleName == 动漫共和国", repr(plist.get("CFBundleName")))
    ck.ok(plist.get("CFBundleIdentifier") == "$(PRODUCT_BUNDLE_IDENTIFIER)",
          "CFBundleIdentifier == $(PRODUCT_BUNDLE_IDENTIFIER)",
          repr(plist.get("CFBundleIdentifier")))

    # ---- [2] 最低系统版本 15.0 ----------------------------------------------
    print("[2] 最低系统版本 15.0（pbxproj 控制，plist 不重复硬写）")
    targets = _pbx_deployment_targets(root)
    ck.ok(bool(targets) and set(targets) == {"15.0"},
          "pbxproj 所有 IPHONEOS_DEPLOYMENT_TARGET == 15.0",
          "共 %d 处, 取值 %s" % (len(targets), sorted(set(targets))))
    ck.ok("MinimumOSVersion" not in plist and "LSMinimumSystemVersion" not in plist,
          "plist 未硬写 MinimumOSVersion / LSMinimumSystemVersion")
    ck.ok(plist.get("CFBundleInfoDictionaryVersion") == "6.0"
          and plist.get("CFBundlePackageType") == "APPL",
          "保留 CFBundleInfoDictionaryVersion=6.0 / CFBundlePackageType=APPL",
          "%r / %r" % (plist.get("CFBundleInfoDictionaryVersion"),
                       plist.get("CFBundlePackageType")))

    # ---- [3] ATS -------------------------------------------------------------
    print("[3] NSAppTransportSecurity 放行 http 源与本地网络")
    ats = plist.get("NSAppTransportSecurity")
    ck.ok(isinstance(ats, dict), "NSAppTransportSecurity 为 dict")
    for key in ATS_KEYS:
        ck.ok(isinstance(ats, dict) and ats.get(key) is True,
              "%s == true" % key, repr(ats.get(key) if isinstance(ats, dict) else None))

    # ---- [4] 权限用途描述 ----------------------------------------------------
    print("[4] 权限用途描述（中文）")
    for key in USAGE_DESCRIPTIONS:
        value = plist.get(key)
        cond = (isinstance(value, str) and bool(value.strip()) and _has_cjk(value)
                and not OLD_BRAND_TOKENS.search(value)
                and not any(w in value for w in USAGE_FORBIDDEN_WORDS)
                and any(w in value for w in USAGE_TOPIC_WORDS))
        ck.ok(cond, "%s 为贴题中文文案" % key, repr(value))
    ck.ok("NSFileProviderDomainUsageDescription" not in plist,
          "未添加 NSFileProviderDomainUsageDescription")

    # ---- [5] 本地化 / 加密 / 方向 / 状态栏与启动屏 ---------------------------
    print("[5] 本地化、加密声明、方向、状态栏与启动屏")
    ck.ok(plist.get("ITSAppUsesNonExemptEncryption") is False,
          "ITSAppUsesNonExemptEncryption == false",
          repr(plist.get("ITSAppUsesNonExemptEncryption")))
    loc = plist.get("CFBundleLocalizations")
    ck.ok(isinstance(loc, list) and "zh-Hans" in loc,
          "CFBundleLocalizations 含 zh-Hans", repr(loc))
    ck.ok(plist.get("CFBundleDevelopmentRegion") == "zh-Hans",
          "CFBundleDevelopmentRegion == zh-Hans",
          repr(plist.get("CFBundleDevelopmentRegion")))
    iphone = plist.get("UISupportedInterfaceOrientations")
    ck.ok(isinstance(iphone, list) and all(o in iphone for o in IPHONE_ORIENTATIONS),
          "iPhone 方向含竖屏（及左右横屏）", repr(iphone))
    ipad = plist.get("UISupportedInterfaceOrientations~ipad")
    ck.ok(isinstance(ipad, list) and all(o in ipad for o in IPAD_ORIENTATIONS),
          "iPad ~ipad 变体覆盖全 4 方向", repr(ipad))
    ck.ok(isinstance(plist.get("UIViewControllerBasedStatusBarAppearance"), bool),
          "UIViewControllerBasedStatusBarAppearance 存在且可用",
          repr(plist.get("UIViewControllerBasedStatusBarAppearance")))
    ck.ok(plist.get("UIStatusBarStyle") in VALID_STATUS_BAR_STYLES,
          "UIStatusBarStyle 为合法值", repr(plist.get("UIStatusBarStyle")))
    ck.ok(plist.get("UILaunchStoryboardName") == "LaunchScreen"
          and isinstance(plist.get("UIStatusBarHidden"), bool),
          "UILaunchStoryboardName=LaunchScreen / UIStatusBarHidden 可用",
          "%r / %r" % (plist.get("UILaunchStoryboardName"),
                       plist.get("UIStatusBarHidden")))

    # ---- [6] 可见文案去 Kazumi/囧次元，技术键保留 -----------------------------
    print("[6] 去除可见 Kazumi/囧次元 文案，技术标识符保留")
    bad = [(p, v) for p, v in _walk_strings(plist)
           if OLD_BRAND_TOKENS.search(v)
           and not any(p.startswith(pref) for pref in TECH_KAZUMI_PATH_PREFIXES)]
    ck.ok(not bad, "plist 非技术路径无 Kazumi/囧次元 可见文案", repr(bad[:3]))
    url_types = plist.get("CFBundleURLTypes")
    scheme_kept = (isinstance(url_types, list) and len(url_types) > 0
                   and isinstance(url_types[0], dict)
                   and url_types[0].get("CFBundleURLName") == "com.predidit.kazumi.navigation"
                   and "kazumi" in (url_types[0].get("CFBundleURLSchemes") or []))
    ck.ok(scheme_kept, "CFBundleURLTypes 的 URLName / kazumi URL scheme 原样保留",
          repr(url_types))
    queries = plist.get("LSApplicationQueriesSchemes")
    ck.ok(isinstance(queries, list) and "vlc-x-callback" in queries,
          "LSApplicationQueriesSchemes 技术键保留", repr(queries))
    ck.ok(isinstance(plist.get("BGTaskSchedulerPermittedIdentifiers"), list),
          "BGTaskSchedulerPermittedIdentifiers 后台任务 id 保留",
          repr(plist.get("BGTaskSchedulerPermittedIdentifiers")))

    # ---- [7] LaunchScreen.storyboard 与启动背景资源 ---------------------------
    print("[7] LaunchScreen.storyboard 品牌化与资源完整性")
    sb_bytes = (root / LAUNCH_SB_REL).read_bytes()
    sb_text = sb_bytes.decode("utf-8")
    try:
        sb = ET.fromstring(sb_bytes)
        sb_parsed = True
    except ET.ParseError as exc:
        sb, sb_parsed = None, False
        print("  LaunchScreen.storyboard 解析异常: %s" % exc)
    ck.ok(sb_parsed, "LaunchScreen.storyboard 是合法 XML")
    if sb_parsed:
        ck.ok(sb.tag == "document" and sb.get("launchScreen") == "YES"
              and sb.get("useAutolayout") == "YES"
              and sb.get("initialViewController") == "01J-lp-oVM",
              "document 根属性 / launchScreen / Auto Layout / initialViewController 保留")
        colors = sb.findall(".//color[@key='backgroundColor']")
        bg = colors[0] if colors else None
        try:
            r, g, b = (float(bg.get("red")), float(bg.get("green")), float(bg.get("blue"))) if bg is not None else (None, None, None)
        except (TypeError, ValueError):
            r, g, b = None, None, None
        expect = BRAND_BLUE_FLOATS
        color_ok = (r is not None and abs(r - expect[0]) < 1e-3
                    and abs(g - expect[1]) < 1e-3 and abs(b - expect[2]) < 1e-3)
        ck.ok(color_ok, "backgroundColor 对齐影视风蓝 #0083FF",
              "red=%s green=%s blue=%s" % (r, g, b) if bg is not None else "缺失")
        labels = sb.findall(".//label")
        label_ok = all((lbl.get("text") or "") == BRAND for lbl in labels)
        ck.ok(label_ok, "所有可见 <label> 文字均为 动漫共和国（本工程原有 0 个）",
              "label 数=%d" % len(labels))
        cs = sb.findall(".//constraint")
        ids = {c.get("id") for c in cs}
        ck.ok(len(cs) == len(ORIGINAL_CONSTRAINT_IDS) and ids == ORIGINAL_CONSTRAINT_IDS,
              "Auto Layout 约束集合原样保留（%d 条）" % len(ORIGINAL_CONSTRAINT_IDS),
              "实际 %d 条" % len(cs))
        images = {iv.get("image") for iv in sb.findall(".//imageView")}
        ck.ok(images == {"LaunchImage", "LaunchBackground"},
              "LaunchImage / LaunchBackground 两个 imageView 引用保留", repr(images))
        ck.ok(not OLD_BRAND_TOKENS.search(sb_text),
              "storyboard 全文无 Kazumi/囧次元 可见文案")

    # Main.storyboard：只读校验，保持原结构可用
    try:
        main = ET.fromstring((root / MAIN_SB_REL).read_bytes())
        main_ok = main.get("initialViewController") == "BYZ-38-t0r"
    except Exception:
        main_ok = False
    ck.ok(main_ok, "Main.storyboard 合法且 FlutterViewController 入口可用")

    # 两个 Contents.json：合法 JSON、文件引用完整
    for rel, required in ((LAUNCH_IMG_JSON_REL, "LaunchImage.png"),
                          (LAUNCH_BG_JSON_REL, "background.png")):
        try:
            obj = json.loads((root / rel).read_text(encoding="utf-8"))
            names = [i.get("filename") for i in obj.get("images", [])]
            ok = bool(names) and required in names and obj.get("info", {}).get("version") == 1
        except Exception:
            ok = False
        ck.ok(ok, "%s/Contents.json 合法且引用完整" % rel.split("/")[-2])

    # 启动背景图片：真实像素对齐影视风蓝
    for rel, expect in ((BG_PNG_REL, BRAND_BLUE), (DARK_BG_PNG_REL, BRAND_DARK_BLUE)):
        try:
            pixel = read_1x1_rgb_pixel((root / rel).read_bytes())
        except Exception as exc:
            pixel = None
            print("  %s 解析异常: %s" % (rel, exc))
        ck.ok(pixel == tuple(expect), "%s 像素 = %s" % (rel.split("/")[-1], expect),
              repr(pixel))

    print("-" * 72)
    print("汇总: 7 大项 / %d 条断言, 失败 %d 条 -> %s"
          % (ck.total, ck.failed, "PASS" if ck.failed == 0 else "FAIL"))
    return ck.failed == 0


# ----------------------------------------------------------------------------
# 入口
# ----------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="动漫共和国 iOS Runner 资源补丁")
    parser.add_argument("command", choices=("apply", "rollback", "verify", "status"))
    parser.add_argument("--root", action="append", default=None,
                        help="工程根目录（可重复指定）；默认 D:/kazumi_toolchain/proj")
    args = parser.parse_args()

    roots = [Path(r) for r in args.root] if args.root else [DEFAULT_ROOT]
    handlers = {"apply": cmd_apply, "rollback": cmd_rollback,
                "verify": cmd_verify, "status": cmd_status}

    all_ok = True
    for idx, root in enumerate(roots):
        if len(roots) > 1:
            print("\n### [%d/%d] %s" % (idx + 1, len(roots), root))
        if not (root / INFO_PLIST_REL).is_file():
            print("  跳过：未找到 %s" % (root / INFO_PLIST_REL))
            all_ok = False
            continue
        try:
            result = handlers[args.command](root)
        except Exception as exc:
            print("  执行失败: %s: %s" % (type(exc).__name__, exc))
            result = False
        all_ok = all_ok and bool(result)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
