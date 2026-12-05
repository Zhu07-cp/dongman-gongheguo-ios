#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验最终 3 个「动漫共和国」APK：影视风首页、主题锁定、弹幕回退、
隐藏入口、预置规则、品牌、签名。

用法：python verify_final_apk.py
结果写入 kazumi_final_apk_verify.json，打印 RESULT = PASS/FAIL。
"""
import hashlib
import json
import os
import subprocess
import zipfile

BASE = "C:/Users/Administrator/WorkBuddy/2026-12-03-18-34-12/github_anime"
PROJ = "D:/kazumi_toolchain/proj"
APK_DIR = os.path.join(BASE, "kazumi_apk")
OUT_JSON = os.path.join(BASE, "kazumi_final_apk_verify.json")
AAPT2 = "D:/anich_toolchain/android-sdk/build-tools/36.0.0/aapt2.exe"
APKSIGNER = "D:/anich_toolchain/android-sdk/build-tools/36.0.0/apksigner.bat"
JAVA_HOME = "D:/kazumi_toolchain/jdk21"

ASSET = "assets/flutter_assets/assets/preset/plugins.json"
MANIFEST = "assets/flutter_assets/assets/preset/rules_manifest.json"
SKIN_ASSETS = [
    "assets/flutter_assets/assets/skin/home_light.png",
    "assets/flutter_assets/assets/skin/home_dark.png",
    "assets/flutter_assets/assets/skin/splash_bottom.png",
]
EXPECTED_NAMES = {
    "7sefun", "AGE", "dalvdm", "DM84", "giriGiriLove", "LMM",
    "mgnacg", "moonci", "mutefun", "xfdmneo", "xfdmnext",
}
APKS = [
    ("app-arm64-v8a-release.apk", "arm64-v8a", "214072"),
    ("app-armeabi-v7a-release.apk", "armeabi-v7a", "214071"),
    ("app-x86_64-release.apk", "x86_64", "214074"),
]

# AOT 快照：中文 UTF-16LE，英文/域名 UTF-8/Latin1。
UTF16_PRESENT = [
    # 前几轮改动
    "线路", "仅检索线路", "动漫共和国", "弹幕加载失败",
    # 本轮影视风首页
    "搜索你感兴趣的内容", "热播榜", "近期更新日漫",
    "推荐", "日漫", "国漫", "剧场", "美漫", "特摄",
    "以假面为序，奏响命运乐章",
]
UTF8_PRESENT = [
    # 本轮影视风皮肤资源
    "assets/skin/home_light.png",
    "assets/skin/home_dark.png",
    # 弹幕透明回退
    "Danmaku retry failed, falling back to Bilibili",
    "Danmaku fallback:",
    "api.bilibili.com",
    "pgc/view/web/season",
    "x/v1/dm/list.so",
    "buvid3",
    "[BiliBili]",
    "BilibiliDanmakuFallback",
    "api.bgm.tv",
    # 前几轮改动必须保留
    "Danmaku request failed, retrying",
    "Bangumi mirror failed, retry official API",
    "Bangumi mirror returned no results, retry official API",
    "assets/preset/plugins.json",
]

SOURCE_CHECKS = [
    # 隐藏入口（上一轮）
    ("lib/pages/settings/settings_page.dart", "label: '规则管理',", False),
    ("lib/pages/settings/settings_page.dart", "label: '同步设置',", False),
    ("lib/pages/settings/settings_page.dart", "label: '更新设置',", False),
    ("lib/pages/settings/settings_page.dart", "label: '关于',", False),
    ("lib/pages/settings/settings_page.dart", "label: '播放设置',", True),
    ("lib/pages/settings/settings_page.dart", "label: '弹幕设置',", True),
    ("lib/pages/my/my_space_view.dart", "_entry('规则设置'", False),
    ("lib/pages/my/my_space_view.dart", "_entry('关于 动漫共和国'", False),
    ("lib/pages/my/my_space_view.dart", "_entry('外观设置'", True),
    # 本轮：影视风首页
    ("lib/pages/popular/cinematic_home.dart", "搜索你感兴趣的内容...", True),
    ("lib/pages/popular/cinematic_home.dart", "热播榜", True),
    ("lib/pages/popular/cinematic_home.dart", "近期更新日漫", True),
    ("lib/pages/popular/cinematic_home.dart", "以假面为序，奏响命运乐章", True),
    ("lib/pages/popular/cinematic_home.dart", "assets/skin/home_light.png", True),
    ("lib/pages/popular/cinematic_home.dart", "assets/skin/home_dark.png", True),
    ("lib/pages/popular/cinematic_home.dart", "Color get _pageBg", True),
    ("lib/pages/popular/cinematic_home.dart", "Color(0x66203665)", True),
    ("lib/pages/popular/cinematic_home.dart", "Color(0x66C7E2FF)", True),
    ("lib/pages/popular/cinematic_home.dart", "kHomeTabs = <String>['推荐'", True),
    ("lib/pages/popular/cinematic_home.dart", "context.pushNamed('/search/')", True),
    ("lib/pages/popular/popular_page.dart", "return CinematicHome(", True),
    # 本轮：共享主题与强制锁定
    ("lib/utils/app_theme.dart", "kBrandThemeColor = Color(0xFF0083FF)", True),
    ("lib/utils/app_theme.dart", "kAccentCyan = Color(0xFF31C8FB)", True),
    ("lib/utils/app_theme.dart", "kDarkBackground = Color(0xFF121212)", True),
    ("lib/utils/app_theme.dart", "ThemeData buildAppTheme(", True),
    ("lib/utils/app_theme.dart", "NavigationBarThemeData(", True),
    ("lib/utils/app_theme.dart", "CardThemeData(", True),
    ("lib/utils/app_theme.dart", "primaryContainer:", True),
    ("lib/app_widget.dart", "import 'package:kazumi/utils/app_theme.dart';", True),
    ("lib/app_widget.dart", "buildAppTheme(", True),
    ("lib/app_widget.dart", "GStorage.putSetting(SettingsKeys.themeColor, 'default')", True),
    ("lib/app_widget.dart", "themeProvider.setDynamic(false, notify: false)", True),
    ("lib/app_widget.dart", "_storedThemeMode() => ThemeMode.light", True),
    ("lib/pages/settings/theme_settings_page.dart", "buildAppTheme(", True),
    ("lib/pages/settings/theme_settings_page.dart", "colorSchemeSeed:", False),
    ("lib/utils/theme.dart", "kDarkBackground", True),
    ("lib/utils/theme.dart", "0xFF0B1118", False),
    ("lib/pages/menu/menu.dart",
     "color: Theme.of(context).scaffoldBackgroundColor,", True),
    ("lib/pages/menu/menu.dart", "_gradientSelectedIcon(Icons.home)", True),
    ("lib/pages/menu/menu.dart", "Color(0xFF20A9FF)", True),
    ("lib/pages/menu/menu.dart", "Color(0xFF3DE5F7)", True),
    ("lib/bean/settings/theme_provider.dart",
     "ThemeMode themeMode = ThemeMode.light;", True),
    ("lib/services/storage/settings_keys.dart", "'light',", True),
    # 资源与依赖
    ("pubspec.yaml", "- assets/skin/home_light.png", True),
    ("pubspec.yaml", "- assets/skin/home_dark.png", True),
    ("pubspec.yaml", "- assets/skin/splash_bottom.png", True),
    ("pubspec.yaml", "  archive: ^4.0.9", True),
    # 弹幕回退（上一轮）
    ("lib/request/clients/danmaku_client.dart",
     "BilibiliDanmakuFallback.instance", True),
    ("lib/request/clients/danmaku_client.dart",
     "Danmaku request failed, retrying", True),
    ("lib/request/apis/bilibili_danmaku.dart",
     "ZLibDecoder().decodeBytes(data, raw: true)", True),
    ("lib/request/apis/bilibili_danmaku.dart",
     "client.autoUncompress = false", True),
    ("lib/request/apis/bilibili_danmaku.dart",
     "GZipDecoder().decodeBytes(bytes)", True),
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd):
    env = os.environ.copy()
    env["JAVA_HOME"] = JAVA_HOME
    env["PATH"] = os.path.join(JAVA_HOME, "bin") + os.pathsep + env.get("PATH", "")
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=180, shell=False, env=env)
        raw = (p.stdout or b"") + (p.stderr or b"")
        return p.returncode, raw.decode("utf-8", errors="replace")
    except Exception as e:
        return -1, str(e)


def source_report():
    result = {"pass": True, "checks": []}
    for rel, needle, expected in SOURCE_CHECKS:
        p = os.path.join(PROJ, rel)
        present = os.path.isfile(p) and needle in open(p, encoding="utf-8").read()
        ok = present == expected
        result["checks"].append({
            "file": rel, "needle": needle, "expected_present": expected,
            "present": present, "pass": ok,
        })
        if not ok:
            result["pass"] = False
    return result


def collect(name, abi_expected, vc_expected):
    path = os.path.join(APK_DIR, name)
    info = {"apk": name, "exists": os.path.isfile(path), "checks": {}}

    def check(key, value):
        info["checks"][key] = bool(value)

    if not info["exists"]:
        return info
    info["bytes"] = os.path.getsize(path)
    info["sha256"] = sha256(path)
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        check("zip_testzip_none", z.testzip() is None)
        check("plugins_json_exists", ASSET in names)
        if ASSET in names:
            rules = json.loads(z.read(ASSET).decode("utf-8"))
            check("plugins_json_len_11", len(rules) == 11)
            check("plugins_json_name_set_exact",
                  {r.get("name") for r in rules} == EXPECTED_NAMES)
        check("rules_manifest_exists", MANIFEST in names)
        for a in SKIN_ASSETS:
            check("skin_asset_" + a.rsplit("/", 1)[-1], a in names)
        so_names = [n for n in names if n.startswith("lib/") and n.endswith("/libapp.so")]
        check("libapp_so_exists", len(so_names) > 0)
        info["libapp_so"] = so_names
        blob = b"".join(z.read(n) for n in so_names)
        info["aot_utf16"] = {s: s.encode("utf-16-le") in blob for s in UTF16_PRESENT}
        info["aot_utf8"] = {s: s.encode("utf-8") in blob for s in UTF8_PRESENT}
        for s, ok in info["aot_utf16"].items():
            check("aot_utf16_" + s, ok)
        for s, ok in info["aot_utf8"].items():
            check("aot_utf8_" + s, ok)

    rc, badging = run([AAPT2, "dump", "badging", path])
    info["badging"] = badging[:2000]
    check("badging_package", "name='com.predidit.kazumi'" in badging)
    check("badging_label", "application-label:'动漫共和国'" in badging)
    check("badging_launchable", "launchable-activity" in badging)
    check("badging_version_code", "versionCode='" + vc_expected + "'" in badging)
    check("badging_abi", abi_expected in badging or "native-code" in badging)

    rc, signer = run([APKSIGNER, "verify", "--verbose", path])
    info["signer"] = signer[:1200]
    check("apksigner_rc0", rc == 0)
    check("apksigner_v2", "Verified using v2 scheme (APK Signature Scheme v2): true" in signer)
    return info


def main():
    report = {"apk_dir": APK_DIR, "apks": [], "source": source_report()}
    all_ok = report["source"]["pass"]
    for name, abi, vc in APKS:
        info = collect(name, abi, vc)
        report["apks"].append(info)
        if not info["exists"] or not all(info["checks"].values()):
            all_ok = False
        failed = [k for k, v in info["checks"].items() if not v]
        print(f"{name}: checks={len(info['checks'])} failed={failed}")
    for c in report["source"]["checks"]:
        if not c["pass"]:
            print("SOURCE FAIL", c["file"], c["needle"], "present=", c["present"])
    print("source checks", len(report["source"]["checks"]),
          "pass", report["source"]["pass"])
    report["result"] = "PASS" if all_ok else "FAIL"
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("RESULT =", report["result"])
    print("json ->", OUT_JSON)
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
