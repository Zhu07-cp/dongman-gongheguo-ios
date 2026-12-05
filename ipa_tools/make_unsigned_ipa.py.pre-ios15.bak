#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
动漫共和国 未签名 IPA 组装器 (流程 C 的跨平台实现)

作用: 把一个已有的 .app 目录装进 Payload/<name>.app/ 结构, 输出未签名 .ipa。
      Windows / macOS / Linux 均可运行, 只依赖 Python 标准库。

边界: 本脚本只组装 IPA 容器, 不编译代码, 不签名。
      Payload 内的 iOS arm64 二进制仍由 macOS 上的 Xcode 编译产出
      (flutter build ios --release --no-codesign 生成 build/ios/iphoneos/Runner.app)。

用法:
  python make_unsigned_ipa.py --selftest
  python make_unsigned_ipa.py --app D:/path/Runner.app --out 动漫共和国-unsigned.ipa --name Runner.app
  python make_unsigned_ipa.py --app D:/path/build/ios/iphoneos   # 目录内自动查找 *.app
"""

import argparse
import hashlib
import os
import plistlib
import shutil
import stat
import sys
import tempfile
import zipfile
from pathlib import Path

# Windows 控制台默认编码可能是 GBK, 统一成 UTF-8 以便输出中文路径与中文标签
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

# Mach-O 文件头, 用于在 Windows 上补齐 Unix 可执行位 (NTFS 不保存 mode)
MACHO_MAGICS = (
    b"\xcf\xfa\xed\xfe",  # MH_MAGIC_64 小端
    b"\xce\xfa\xed\xfe",  # MH_MAGIC 小端
    b"\xfe\xed\xfa\xcf",  # MH_CIGAM_64
    b"\xfe\xed\xfa\xce",  # MH_CIGAM
    b"\xca\xfe\xba\xbe",  # FAT_MAGIC
)


def _looks_macho(full):
    try:
        with open(full, "rb") as f:
            return f.read(4) in MACHO_MAGICS
    except OSError:
        return False


def _looks_executable(arc):
    """无扩展名的主程序或 Frameworks 内二进制, 视为可执行候选。"""
    base = arc.rsplit("/", 1)[-1]
    if "." in base:
        return False
    if "/Frameworks/" in arc:
        return True
    # Payload/<name>.app/<exe> 恰好两层斜杠
    return arc.count("/") == 2


def _dir_info(arc, full=None):
    mode = 0o755
    if full and os.path.exists(full):
        mode = stat.S_IMODE(os.lstat(full).st_mode) or 0o755
    zi = zipfile.ZipInfo(arc)
    zi.create_system = 3  # Unix, 声明 external_attr 有效
    zi.external_attr = (stat.S_IFDIR | mode) << 16
    return zi


def _file_info(arc, full):
    st = os.lstat(full)
    mode = stat.S_IMODE(st.st_mode)
    # Windows 上 NTFS 无可执行位, 按 Mach-O 头或路径规则补 0o755
    if not (mode & 0o111):
        if _looks_macho(full) or _looks_executable(arc):
            mode |= 0o755
    zi = zipfile.ZipInfo(arc)
    zi.create_system = 3
    zi.external_attr = (stat.S_IFREG | mode) << 16
    zi.compress_type = zipfile.ZIP_DEFLATED
    return zi


def _write_symlink(zf, full, arc):
    target = os.readlink(full).replace(os.sep, "/")
    zi = zipfile.ZipInfo(arc)
    zi.create_system = 3
    zi.external_attr = (stat.S_IFLNK | 0o777) << 16
    zi.compress_type = zipfile.ZIP_STORED
    zf.writestr(zi, target.encode("utf-8"))


def resolve_app(raw):
    """接受 .app 目录, 或包含单个 .app 的目录, 或自身即 bundle 的目录。"""
    p = Path(raw).expanduser()
    if not p.exists():
        raise FileNotFoundError("路径不存在: %s" % p)
    if p.is_dir() and p.name.endswith(".app"):
        return p
    if p.is_dir() and (p / "Info.plist").is_file():
        return p
    if p.is_dir():
        found = sorted(d for d in p.iterdir() if d.is_dir() and d.name.endswith(".app"))
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            raise RuntimeError("目录内存在多个 .app, 请用 --app 明确指定: %s" % ", ".join(d.name for d in found))
    raise RuntimeError("未找到 .app 目录: %s" % p)


def pack(app_dir, out_path, name):
    prefix = "Payload/" + name
    out_path = Path(out_path).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()

    n_files = 0
    n_symlinks = 0
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=6, allowZip64=True) as zf:
        zf.writestr(_dir_info("Payload/"), b"")
        zf.writestr(_dir_info(prefix + "/", str(app_dir)), b"")

        for root, dirs, files in os.walk(str(app_dir), followlinks=False):
            dirs.sort()
            files.sort()
            rel_root = os.path.relpath(root, str(app_dir))
            arc_root = prefix if rel_root == "." else prefix + "/" + rel_root.replace(os.sep, "/")

            for d in list(dirs):
                full = os.path.join(root, d)
                arc = arc_root + "/" + d
                if os.path.islink(full):
                    dirs.remove(d)  # 不递归进符号链接目录
                    _write_symlink(zf, full, arc)
                    n_symlinks += 1
                else:
                    zf.writestr(_dir_info(arc + "/", full), b"")

            for f in files:
                full = os.path.join(root, f)
                arc = arc_root + "/" + f
                if os.path.islink(full):
                    _write_symlink(zf, full, arc)
                    n_symlinks += 1
                else:
                    zi = _file_info(arc, full)
                    with zf.open(zi, "w") as dst, open(full, "rb") as src:
                        shutil.copyfileobj(src, dst, 1024 * 1024)
                    n_files += 1
    return n_files, n_symlinks


def _has(names, arc):
    return arc in names or (arc + "/") in names


def _is_exec(zi):
    return bool((zi.external_attr >> 16) & 0o111)


def expected_entries(app_dir):
    """按源目录实际情况生成必须出现在归档内的相对路径清单。"""
    subs = [
        "Info.plist",
        "Frameworks",
        "flutter_assets",
        "flutter_assets/assets/preset/plugins.json",
        "flutter_assets/assets/skin/home_light.png",
        "flutter_assets/assets/skin/home_dark.png",
        "flutter_assets/assets/skin/splash_bottom.png",
    ]
    return [s for s in subs if (app_dir / s).exists()]


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def self_check(ipa_path, name, expected):
    """zip 完整性自检: CRC / 结构 / 关键资源 / 可执行位 / 路径越界。"""
    checks = []

    def add(label, ok, detail=""):
        checks.append((label, bool(ok), detail))

    with zipfile.ZipFile(ipa_path, "r") as zf:
        bad = zf.testzip()  # 逐条 CRC, 返回首个损坏条目名或 None
        add("zip testzip 逐条 CRC", bad is None, "testzip=%s" % bad)

        names = zf.namelist()
        add("Payload 顶层目录", any(n.startswith("Payload/") for n in names),
            "条目数=%d" % len(names))

        info_arc = "Payload/" + name + "/Info.plist"
        add("Info.plist 位于 Payload/<name>.app", _has(names, info_arc), info_arc)

        for rel in expected:
            arc = "Payload/" + name + "/" + rel
            add("资源齐全 " + rel, _has(names, arc), arc)

        exec_entries = [n for n in names
                        if n.startswith("Payload/" + name + "/")
                        and not n.endswith("/") and _is_exec(zf.getinfo(n))]
        add("可执行位已保留", len(exec_entries) > 0,
            "可执行条目=%d 例=%s" % (len(exec_entries), exec_entries[0] if exec_entries else "无"))

        unsafe = [n for n in names if n.startswith("/") or ".." in n.split("/")]
        add("归档路径无越界", len(unsafe) == 0, "越界条目=%d" % len(unsafe))

    return checks


def report(checks):
    all_ok = True
    for label, ok, detail in checks:
        print("[%s] %s :: %s" % ("PASS" if ok else "FAIL", label, detail))
        all_ok = all_ok and ok
    print("RESULT = %s" % ("PASS" if all_ok else "FAIL"))
    return all_ok


def build(app_raw, out_raw, name_raw):
    app_dir = resolve_app(app_raw)
    name = (name_raw or app_dir.name).rstrip("/")
    if not name.endswith(".app"):
        name += ".app"
    out_path = Path(out_raw).expanduser()

    print("[INFO] 源 .app : %s" % app_dir)
    print("[INFO] Payload 内名称 : %s" % name)
    print("[INFO] 输出 IPA : %s" % out_path)

    n_files, n_symlinks = pack(app_dir, out_path, name)
    print("[INFO] 文件=%d 符号链接=%d 字节=%d" % (n_files, n_symlinks, out_path.stat().st_size))
    print("[INFO] sha256=%s" % sha256_of(out_path))

    print("---------- zip 完整性自检 ----------")
    return report(self_check(out_path, name, expected_entries(app_dir)))


def selftest():
    """不依赖真实 Runner.app, 在临时目录构造一个最小 .app 并跑完整打包与自检。"""
    print("========== make_unsigned_ipa.py 自检 ==========")
    with tempfile.TemporaryDirectory(prefix="dmgg-ipa-selftest-") as td:
        root = Path(td)
        app = root / "Runner.app"
        (app / "Frameworks" / "App.framework").mkdir(parents=True)
        (app / "flutter_assets" / "assets" / "preset").mkdir(parents=True)
        (app / "flutter_assets" / "assets" / "skin").mkdir(parents=True)

        info = {
            "CFBundleDisplayName": "动漫共和国",
            "CFBundleIdentifier": "com.dongman.gongheguo",
            "CFBundleShortVersionString": "2.4.7",
            "CFBundleVersion": "20407",
            "MinimumOSVersion": "13.0",
        }
        (app / "Info.plist").write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))

        exe = app / "Runner"
        exe.write_bytes(b"\xcf\xfa\xed\xfe" + b"SELFTEST-MOCK-IOS-ARM64" * 8)
        try:
            exe.chmod(0o755)
        except OSError:
            pass
        (app / "Frameworks" / "App.framework" / "App").write_bytes(
            b"\xcf\xfa\xed\xfe" + b"SELFTEST-AOT-SNAPSHOT" * 8)
        (app / "flutter_assets" / "assets" / "preset" / "plugins.json").write_text(
            '["r1","r2","r3","r4","r5","r6","r7","r8","r9","r10","r11"]', encoding="utf-8")
        for skin in ("home_light.png", "home_dark.png", "splash_bottom.png"):
            (app / "flutter_assets" / "assets" / "skin" / skin).write_bytes(b"\x89PNG\r\n\x1a\nSELFTEST")

        out = root / "动漫共和国-unsigned.ipa"
        ok = build(str(app), str(out), "Runner.app")
        print("[INFO] 自检完成后临时目录将自动清理")
        return ok


def main():
    ap = argparse.ArgumentParser(
        prog="make_unsigned_ipa.py",
        description="把 .app 组装成 Payload/<name>.app 结构的未签名 IPA (只组装容器, 不编译不签名)",
    )
    ap.add_argument("--app", help="源 .app 目录, 或包含单个 .app 的目录")
    ap.add_argument("--out", default="动漫共和国-unsigned.ipa", help="输出 ipa 路径, 默认 动漫共和国-unsigned.ipa")
    ap.add_argument("--name", default=None, help="Payload 内的目录名, 默认取源 .app 名称, 例如 Runner.app")
    ap.add_argument("--selftest", action="store_true", help="构造临时 .app 跑完整打包与 zip 完整性自检")
    args = ap.parse_args()

    if args.selftest:
        return 0 if selftest() else 1
    if not args.app:
        ap.print_help()
        print()
        print("[INFO] 未指定 --app, 仅打印用法. 本机自检请执行: python make_unsigned_ipa.py --selftest")
        return 0
    return 0 if build(args.app, args.out, args.name) else 1


if __name__ == "__main__":
    sys.exit(main())
