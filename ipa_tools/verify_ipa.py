#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
动漫共和国 .ipa 校验器 (Windows / macOS / Linux 均可运行)

校验项:
  zip testzip 逐条 CRC、Payload 结构、Info.plist 关键键、AppIcon 资源、
  flutter_assets 内 11 条插件规则与 3 张皮肤资源、
  AOT 中文字符串 (UTF-16LE 搜 热播榜 / 动漫共和国 / 搜索你感兴趣的内容)、
  codesign 可用时执行 codesign -dv --verbose=4 (仅打印信息, 不计入 RESULT)。

用法:
  python verify_ipa.py --help
  python verify_ipa.py                      # 无 --ipa 时只打印 usage 并跑内建自检
  python verify_ipa.py --ipa path/to.ipa
  python verify_ipa.py --ipa path/to.ipa --expect-bundle-id com.dongman.gongheguo
"""

import argparse
import hashlib
import io
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

EXPECT_NAME = "动漫共和国"
EXPECT_BUNDLE = "com.dongman.gongheguo"
EXPECT_MINOS = "13.0"
EXPECT_VERSION = "2.4.7"
EXPECT_BUILD = "20407"

PLUGINS_REL = "assets/preset/plugins.json"
SKIN_FILES = ("assets/skin/home_light.png", "assets/skin/home_dark.png", "assets/skin/splash_bottom.png")
RULE_COUNT = 11
AOT_WORDS = ("热播榜", "动漫共和国", "搜索你感兴趣的内容")

CHECKS = []


def check(label, ok, detail=""):
    CHECKS.append((label, bool(ok), detail))


def info_line(text):
    print("[INFO] %s" % text)


def report():
    all_ok = True
    for label, ok, detail in CHECKS:
        print("[%s] %s :: %s" % ("PASS" if ok else "FAIL", label, detail))
        all_ok = all_ok and ok
    print("RESULT = %s" % ("PASS" if all_ok else "FAIL"))
    return all_ok


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def find_app_prefix(names):
    apps = sorted({n.split("/")[1] for n in names
                   if n.startswith("Payload/") and len(n.split("/")) > 2
                   and n.split("/")[1].endswith(".app")})
    return ("Payload/" + apps[0]) if apps else None, apps


def find_flutter_assets_prefixes(names):
    key = "flutter_assets/"
    out = set()
    for n in names:
        idx = n.find(key)
        if idx >= 0:
            out.add(n[:idx + len(key)])
    return sorted(out)


def check_info_plist(zf, names, app_prefix, opt):
    info_arc = app_prefix + "/Info.plist"
    present = info_arc in names
    check("Info.plist 位于 %s" % info_arc, present, info_arc)
    if not present:
        return None
    try:
        info = plistlib.loads(zf.read(info_arc))
    except Exception as exc:
        check("Info.plist 可解析 (XML 或 binary plist)", False, repr(exc))
        return None
    check("Info.plist 可解析 (XML 或 binary plist)", True, "键数=%d" % len(info))

    def eq(key, expect):
        got = info.get(key, "<缺失>")
        check("%s = %s" % (key, expect), got == expect, "实际=%r" % (got,))

    eq("CFBundleDisplayName", opt.expect_name)
    eq("CFBundleIdentifier", opt.expect_bundle_id)
    eq("MinimumOSVersion", opt.expect_min_os)
    eq("CFBundleShortVersionString", opt.expect_version)
    eq("CFBundleVersion", opt.expect_build)

    enc = info.get("ITSAppUsesNonExemptEncryption", "<缺失>")
    check("ITSAppUsesNonExemptEncryption = false",
          enc is False or enc == 0 or enc == "false", "实际=%r" % (enc,))

    ats = info.get("NSAppTransportSecurity", "<缺失>")
    check("NSAppTransportSecurity 存在且为字典", isinstance(ats, dict), "实际=%r" % (ats,))
    if isinstance(ats, dict):
        arb = ats.get("NSAllowsArbitraryLoads", "<缺失>")
        check("NSAppTransportSecurity.NSAllowsArbitraryLoads = true",
              arb is True or arb == 1, "实际=%r" % (arb,))

    fam = info.get("UIDeviceFamily", [])
    info_line("UIDeviceFamily=%r (1=iPhone 2=iPad, 仅记录不计入 RESULT)" % (fam,))
    return info


def check_appicon(zf, names, app_prefix, info):
    car = [n for n in names if n.endswith("Assets.car")]
    pngs = [n for n in names if n.startswith(app_prefix + "/")
            and n.lower().endswith(".png") and ("AppIcon" in n or "Icon-App" in n)]
    icon_keys = [k for k in ("CFBundleIcons", "CFBundleIconFiles", "CFBundleIcons~ipad")
                 if isinstance(info, dict) and k in info]
    ok = bool(car) or bool(pngs) or bool(icon_keys)
    check("AppIcon 文件齐全 (Assets.car / AppIcon png / Info.plist 图标键)", ok,
          "Assets.car=%d AppIconPng=%d 图标键=%s" % (len(car), len(pngs), icon_keys))
    if car:
        info_line("图标已编译进 asset catalog: %s" % car[0])
    for n in pngs[:5]:
        info_line("AppIcon 条目: %s" % n)


def check_flutter_assets(zf, names):
    prefixes = find_flutter_assets_prefixes(names)
    check("存在 flutter_assets 目录", len(prefixes) > 0,
          "前缀=%s" % (prefixes[:2] if prefixes else "无"))
    if not prefixes:
        return

    def fa_has(rel):
        return any((p + rel) in names for p in prefixes)

    plugins_arc = next((p + PLUGINS_REL for p in prefixes if (p + PLUGINS_REL) in names), None)
    check("flutter_assets 内 " + PLUGINS_REL, plugins_arc is not None, plugins_arc or "未找到")
    if plugins_arc:
        try:
            data = json.loads(zf.read(plugins_arc).decode("utf-8-sig"))
            if isinstance(data, list):
                count = len(data)
            elif isinstance(data, dict):
                count = len(data.get("rules", data.get("plugins", [])))
            else:
                count = 0
            check("插件规则条数 = %d" % RULE_COUNT, count == RULE_COUNT,
                  "实际=%d 类型=%s" % (count, type(data).__name__))
        except Exception as exc:
            check("plugins.json 可解析为 JSON", False, repr(exc))

    for rel in SKIN_FILES:
        check("皮肤资源 " + rel.rsplit("/", 1)[-1], fa_has(rel),
              "路径=%s" % (prefixes[0] + rel))

    needles = {w: w.encode("utf-16-le") for w in AOT_WORDS}
    hits = {w: None for w in AOT_WORDS}
    for n in names:
        if n.endswith("/"):
            continue
        if all(v is not None for v in hits.values()):
            break
        try:
            data = zf.read(n)
        except Exception:
            continue
        for w, b in needles.items():
            if hits[w] is None and b in data:
                hits[w] = n
    for w in AOT_WORDS:
        check("AOT 中文串 UTF-16LE: " + w, hits[w] is not None,
              "命中=%s" % (hits[w] or "无"))


def codesign_probe(zf, names, app_prefix):
    """codesign 只在 macOS 存在; 结果仅打印, 不计入 RESULT (流程 C 未签名包为预期形态)。"""
    exe = shutil.which("codesign")
    if not exe:
        info_line("codesign 不可用, 跳过 codesign -dv --verbose=4 (不影响 RESULT)")
        return
    info_line("codesign -> %s, 解压 .app 到临时目录后执行 -dv --verbose=4" % exe)
    with tempfile.TemporaryDirectory(prefix="dmgg-verify-") as td:
        root = Path(td)
        base = app_prefix + "/"
        for n in names:
            if n != base and not n.startswith(base):
                continue
            dest = root / n
            if n.endswith("/"):
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                with zf.open(n) as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
                mode = (zf.getinfo(n).external_attr >> 16) & 0o7777
                if mode:
                    try:
                        os.chmod(dest, mode)
                    except OSError:
                        pass
            except Exception:
                continue
        app_path = root / app_prefix
        try:
            proc = subprocess.run([exe, "-dv", "--verbose=4", str(app_path)],
                                  capture_output=True, text=True, errors="replace")
            info_line("codesign -dv --verbose=4 返回码=%d" % proc.returncode)
            for line in (proc.stderr or "").strip().splitlines()[:20]:
                print("       " + line)
            if proc.returncode != 0:
                info_line("未读取到签名信息, 未签名 IPA 为流程 C 的预期形态, 不影响 RESULT")
        except Exception as exc:
            info_line("codesign 调用异常: %r (不影响 RESULT)" % (exc,))


def verify(ipa_path, opt):
    CHECKS.clear()
    path = Path(ipa_path).expanduser()
    print("========== verify_ipa.py ==========")
    print("[IPA]   %s" % path)
    print("[BYTES] %d" % path.stat().st_size)
    print("[SHA256] %s" % sha256_of(path))

    if not zipfile.is_zipfile(path):
        check("目标是合法 zip/ipa", False, str(path))
        return report()

    with zipfile.ZipFile(path, "r") as zf:
        bad = zf.testzip()
        check("zip testzip 逐条 CRC", bad is None, "testzip=%s" % bad)

        names = zf.namelist()
        check("归档条目非空", len(names) > 0, "条目数=%d" % len(names))

        payload = [n for n in names if n.startswith("Payload/")]
        check("存在 Payload/ 结构", len(payload) > 0, "Payload 条目=%d" % len(payload))

        app_prefix, apps = find_app_prefix(names)
        check("Payload 内恰好 1 个 .app", len(apps) == 1, "apps=%s" % apps)
        if app_prefix is None:
            return report()

        info = check_info_plist(zf, names, app_prefix, opt)
        check_appicon(zf, names, app_prefix, info)
        check_flutter_assets(zf, names)
        codesign_probe(zf, names, app_prefix)

    return report()


def selftest():
    """无 --ipa 时的内建自检: 用内存 zip 验证 plist / CRC / UTF-16LE / JSON 计数各纯函数。"""
    CHECKS.clear()
    print("========== verify_ipa.py 自检 (未给定 --ipa, 不校验真实文件) ==========")
    info = {
        "CFBundleDisplayName": EXPECT_NAME,
        "CFBundleIdentifier": EXPECT_BUNDLE,
        "MinimumOSVersion": EXPECT_MINOS,
        "CFBundleShortVersionString": EXPECT_VERSION,
        "CFBundleVersion": EXPECT_BUILD,
        "ITSAppUsesNonExemptEncryption": False,
        "NSAppTransportSecurity": {"NSAllowsArbitraryLoads": True},
        "UIDeviceFamily": [1, 2],
        "CFBundleIcons": {"CFBundlePrimaryIcon": {}},
    }
    fa = "Payload/Runner.app/Frameworks/App.framework/flutter_assets/"
    aot = b"".join(w.encode("utf-16-le") for w in AOT_WORDS) + b"\xcf\xfa\xed\xfe"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Payload/Runner.app/Info.plist", plistlib.dumps(info, fmt=plistlib.FMT_BINARY))
        z.writestr("Payload/Runner.app/Assets.car", b"SELFTEST-ASSETS-CAR")
        z.writestr(fa + PLUGINS_REL, json.dumps(["r%d" % i for i in range(RULE_COUNT)]))
        for rel in SKIN_FILES:
            z.writestr(fa + rel, b"\x89PNG\r\n\x1a\nSELFTEST")
        z.writestr("Payload/Runner.app/Frameworks/App.framework/App", aot)
    buf.seek(0)

    with zipfile.ZipFile(buf, "r") as z:
        check("自检: zip testzip 逐条 CRC", z.testzip() is None, "内存 zip")
        parsed = plistlib.loads(z.read("Payload/Runner.app/Info.plist"))
        check("自检: plistlib 解析 binary Info.plist",
              parsed.get("CFBundleDisplayName") == EXPECT_NAME, repr(parsed.get("CFBundleDisplayName")))
        rules = json.loads(z.read(fa + PLUGINS_REL).decode("utf-8-sig"))
        check("自检: 插件规则计数函数", len(rules) == RULE_COUNT, "实际=%d" % len(rules))
        data = z.read("Payload/Runner.app/Frameworks/App.framework/App")
        check("自检: UTF-16LE 中文串搜索函数",
              all(w.encode("utf-16-le") in data for w in AOT_WORDS),
              "词数=%d" % len(AOT_WORDS))
        prefixes = find_flutter_assets_prefixes(z.namelist())
        check("自检: flutter_assets 前缀定位", len(prefixes) == 1, "前缀=%s" % prefixes)
        app_prefix, apps = find_app_prefix(z.namelist())
        check("自检: Payload 内 .app 定位", len(apps) == 1 and app_prefix.endswith("Runner.app"), str(apps))
    return report()


def main():
    ap = argparse.ArgumentParser(
        prog="verify_ipa.py",
        description="校验动漫共和国 .ipa: 结构 / Info.plist / AppIcon / flutter_assets / AOT 中文串 / codesign",
    )
    ap.add_argument("--ipa", help="待校验的 .ipa 路径; 不给定时只打印 usage 并跑内建自检")
    ap.add_argument("--expect-name", default=EXPECT_NAME, help="期望的 CFBundleDisplayName, 默认 动漫共和国")
    ap.add_argument("--expect-bundle-id", default=EXPECT_BUNDLE, help="期望的 CFBundleIdentifier, 默认 com.dongman.gongheguo")
    ap.add_argument("--expect-min-os", default=EXPECT_MINOS, help="期望的 MinimumOSVersion, 默认 13.0")
    ap.add_argument("--expect-version", default=EXPECT_VERSION, help="期望的 CFBundleShortVersionString, 默认 2.4.7")
    ap.add_argument("--expect-build", default=EXPECT_BUILD, help="期望的 CFBundleVersion, 默认 20407")
    opt = ap.parse_args()

    if not opt.ipa:
        ap.print_help()
        print()
        return 0 if selftest() else 1

    p = Path(opt.ipa).expanduser()
    if not p.is_file():
        CHECKS.clear()
        check("ipa 文件存在", False, str(p))
        print("RESULT = FAIL")
        return 1
    return 0 if verify(p, opt) else 1


if __name__ == "__main__":
    sys.exit(main())
