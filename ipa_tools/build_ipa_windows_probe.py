#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
动漫共和国 iOS 构建条件探测器 (Windows / macOS 均可运行, 只探测不改工程)

探测内容:
  1. xcodebuild / xcrun / pod / flutter / codesign 等命令是否存在
  2. Flutter engine artifacts 里有无 ios-* 目录
  3. Dart gen_snapshot for ios 是否存在
  4. Flutter 版本 (读 bin/cache/flutter.version.json)
  5. 工程只读快照 (pubspec 版本, ios 目录结构, Info.plist 关键键, .bak 清单)

输出: 结构化 JSON 到脚本同目录 ios_build_probe.json, 同时打印到 stdout。
本脚本不写入工程目录, 不调用 flutter build, 不修改任何已有文件。

用法:
  python build_ipa_windows_probe.py
  python build_ipa_windows_probe.py --project D:/kazumi_toolchain/proj --flutter-root D:/kazumi_toolchain/flutter
  python build_ipa_windows_probe.py --out D:/tmp/probe.json
"""

import argparse
import datetime
import json
import os
import platform
import plistlib
import shutil
import sys
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

COMMANDS = (
    "xcodebuild", "xcrun", "xcode-select", "pod", "flutter", "flutter.bat",
    "gen_snapshot", "codesign", "security", "zip", "shasum", "python3",
)
REQUIRED_COMMANDS = ("xcodebuild", "xcrun", "pod", "flutter")


def probe_commands():
    out = {}
    for c in COMMANDS:
        path = shutil.which(c)
        out[c] = str(path) if path else None
    return out


def find_flutter_root(explicit=None):
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    for key in ("FLUTTER_ROOT", "FLUTTER_SDK", "FLUTTER_HOME"):
        if os.environ.get(key):
            candidates.append(Path(os.environ[key]))
    found = shutil.which("flutter") or shutil.which("flutter.bat")
    if found:
        candidates.append(Path(found).resolve().parent.parent)
    for raw in (
        "D:/kazumi_toolchain/flutter", "D:/anich_toolchain/flutter",
        "C:/flutter", "C:/src/flutter", "D:/flutter", "D:/src/flutter",
        str(Path.home() / "flutter"), str(Path.home() / "development" / "flutter"),
        "/opt/flutter", str(Path.home() / "flutter_sdk"),
    ):
        candidates.append(Path(raw))
    for c in candidates:
        try:
            if (c / "bin" / "flutter").is_file() or (c / "bin" / "flutter.bat").is_file():
                return c
        except OSError:
            continue
    return None


def probe_flutter_version(root):
    if root is None:
        return None
    f = root / "bin" / "cache" / "flutter.version.json"
    if not f.is_file():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"read_error": repr(exc)}


def probe_engine(root):
    out = {
        "engine_dir": None,
        "engine_entries": [],
        "ios_artifacts": [],
        "has_ios_artifacts": False,
        "gen_snapshot_ios": [],
        "dart_sdk_bin": None,
        "dart_sdk_bin_entries": [],
        "dart_sdk_gen_snapshot": [],
    }
    if root is None:
        return out

    eng = root / "bin" / "cache" / "artifacts" / "engine"
    if eng.is_dir():
        out["engine_dir"] = str(eng)
        try:
            entries = sorted(p.name for p in eng.iterdir() if p.is_dir())
        except OSError:
            entries = []
        out["engine_entries"] = entries
        ios = [e for e in entries if e.lower().startswith("ios")]
        out["ios_artifacts"] = ios
        out["has_ios_artifacts"] = bool(ios)
        gs = []
        try:
            for p in eng.rglob("*"):
                if p.is_file() and "gen_snapshot" in p.name.lower():
                    rel = str(p.relative_to(eng)).replace("\\", "/")
                    if rel.lower().startswith("ios"):
                        gs.append(rel)
        except OSError:
            pass
        out["gen_snapshot_ios"] = sorted(gs)[:40]

    dartbin = root / "bin" / "cache" / "dart-sdk" / "bin"
    if dartbin.is_dir():
        out["dart_sdk_bin"] = str(dartbin)
        try:
            names = sorted(p.name for p in dartbin.iterdir())
        except OSError:
            names = []
        out["dart_sdk_bin_entries"] = names
        out["dart_sdk_gen_snapshot"] = [n for n in names if "gen_snapshot" in n.lower()]
    return out


def probe_project(project_raw):
    p = Path(project_raw)
    out = {"project_dir": str(p), "exists": p.is_dir()}
    if not p.is_dir():
        return out

    pub = p / "pubspec.yaml"
    out["pubspec_exists"] = pub.is_file()
    if pub.is_file():
        try:
            for line in pub.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("version:"):
                    out["pubspec_version"] = line.split(":", 1)[1].strip()
                    break
        except OSError as exc:
            out["pubspec_read_error"] = repr(exc)

    ios = p / "ios"
    out["ios_dir_exists"] = ios.is_dir()
    out["workspace_exists"] = (ios / "Runner.xcworkspace").exists()
    out["xcodeproj_exists"] = (ios / "Runner.xcodeproj").exists()
    out["podfile_exists"] = (ios / "Podfile").is_file()
    out["podfile_lock_exists"] = (ios / "Podfile.lock").is_file()
    info = ios / "Runner" / "Info.plist"
    out["info_plist_exists"] = info.is_file()
    if info.is_file():
        try:
            data = plistlib.loads(info.read_bytes())
            keys = ("CFBundleDisplayName", "CFBundleIdentifier", "MinimumOSVersion",
                    "CFBundleShortVersionString", "CFBundleVersion",
                    "ITSAppUsesNonExemptEncryption", "NSAppTransportSecurity",
                    "UIDeviceFamily")
            out["info_plist_keys"] = {k: data.get(k, "<缺失>") for k in keys}
        except Exception as exc:
            out["info_plist_read_error"] = repr(exc)

    iconset = ios / "Runner" / "Assets.xcassets" / "AppIcon.appiconset"
    out["appicon_png_count"] = len(list(iconset.glob("*.png"))) if iconset.is_dir() else 0

    baks = set()
    for base in (p, ios, p / "lib"):
        if not base.is_dir():
            continue
        try:
            for x in base.rglob("*.bak"):
                if x.is_file():
                    baks.add(str(x.relative_to(p)).replace("\\", "/"))
        except OSError:
            continue
    out["bak_files"] = sorted(baks)[:80]
    return out


def build_report(args):
    root = find_flutter_root(args.flutter_root)
    commands = probe_commands()
    version = probe_flutter_version(root)
    engine = probe_engine(root)
    project = probe_project(args.project)

    missing_commands = [c for c in REQUIRED_COMMANDS if not commands.get(c)]
    missing_items = list(missing_commands)
    if not engine["has_ios_artifacts"]:
        missing_items.append("engine/artifacts/ios-*")
    if not engine["gen_snapshot_ios"]:
        missing_items.append("Dart gen_snapshot for ios")

    is_darwin = platform.system() == "Darwin"
    capable = is_darwin and not missing_items

    return {
        "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "host": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "python_executable": sys.executable,
        },
        "commands": commands,
        "flutter_root": str(root) if root else None,
        "flutter_version_json": version,
        "engine": engine,
        "project": project,
        "assessment": {
            "platform_is_darwin": is_darwin,
            "required_commands": list(REQUIRED_COMMANDS),
            "missing_commands": missing_commands,
            "ios_artifacts_present": engine["has_ios_artifacts"],
            "ios_gen_snapshot_present": bool(engine["gen_snapshot_ios"]),
            "missing_items": missing_items,
            "ios_build_capable": capable,
        },
    }


def main():
    ap = argparse.ArgumentParser(
        prog="build_ipa_windows_probe.py",
        description="探测本机 iOS 构建条件并输出结构化 JSON (只探测不改工程)",
    )
    ap.add_argument("--project", default="D:/kazumi_toolchain/proj", help="Flutter 工程根路径")
    ap.add_argument("--flutter-root", default=None, help="Flutter SDK 路径, 不指定则自动查找")
    ap.add_argument("--out", default=None, help="JSON 输出路径, 默认脚本同目录 ios_build_probe.json")
    args = ap.parse_args()

    out = Path(args.out) if args.out else (Path(__file__).resolve().parent / "ios_build_probe.json")
    report = build_report(args)
    text = json.dumps(report, ensure_ascii=False, indent=2)

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n", encoding="utf-8")

    print(text)
    print()
    print("[OUT]  %s" % out)
    print("[BYTES] %d" % out.stat().st_size)
    a = report["assessment"]
    print("[SUMMARY] system=%s ios_artifacts=%s ios_gen_snapshot=%s missing=%d capable=%s" % (
        report["host"]["system"], a["ios_artifacts_present"],
        a["ios_gen_snapshot_present"], len(a["missing_items"]), a["ios_build_capable"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
