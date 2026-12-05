#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ios_icon_gen.py —— 「动漫共和国」Flutter 工程 iOS 全套图标 / 启动图生成器

仅操作以下目录（其它文件一律不动）：
  ios/Runner/Assets.xcassets/AppIcon.appiconset/*.png
  ios/Runner/Assets.xcassets/LaunchImage.imageset/*
  ios/Runner/Assets.xcassets/LaunchBackground.imageset/*
  Contents.json 只读解析，绝不重写（保留原有完整条目集合）

用法：
  python ios_icon_gen.py apply     # 备份原图 + 生成全套 PNG + 逐张校验
  python ios_icon_gen.py verify    # 重跑全部断言，输出 PASS / FAIL
  python ios_icon_gen.py status    # 只读状态报告
  python ios_icon_gen.py apply --project=D:/kazumi_toolchain/proj

依赖：仅 Pillow（Windows Python 3.x 已装），无外部依赖。
"""
import base64
import io
import json
import os
import re
import shutil
import sys

from PIL import Image, ImageDraw, ImageFont

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PROJECT = "D:/kazumi_toolchain/proj"

# 品牌色 / 图标补底色（与 Android 改包 rebrand_kazumi.py 的四角均色一致）
PAD_COLOR = (0xED, 0xEE, 0xED)          # #edeeed
BRAND_BLUE = (0x00, 0x83, 0xFF)         # #0083FF 启动图亮色底
BRAND_BLUE_DARK = (0x0B, 0x2E, 0x52)    # 启动图 dark 变体底
LAUNCH_BASE_PX = 256                     # LaunchImage 1x 基准点尺寸
BRAND_TEXT = "动漫共和国"
BRAND_SUBTEXT = "ANIME REPUBLIC"

FONT_CANDIDATES = [
    "C:/Windows/Fonts/msyhbd.ttc",       # 微软雅黑 Bold
    "C:/Windows/Fonts/msyh.ttc",         # 微软雅黑
    "C:/Windows/Fonts/simhei.ttf",       # 黑体
    "C:/Windows/Fonts/simsun.ttc",       # 宋体
]

try:
    RESAMPLE = Image.Resampling.LANCZOS
except AttributeError:                   # 兼容旧 Pillow
    RESAMPLE = Image.LANCZOS

LEGACY_RE = re.compile(r"^Icon-App-([0-9.]+)x([0-9.]+)@(\d+)x\.png$", re.I)
PNG_SIG = b"\x89PNG\r\n\x1a\n"


# ----------------------------------------------------------------------------
# 配置 / 路径
# ----------------------------------------------------------------------------
class Cfg:
    def __init__(self, project):
        self.project = project
        assets = os.path.join(project, "ios", "Runner", "Assets.xcassets")
        self.appicon = os.path.join(assets, "AppIcon.appiconset")
        self.launchimg = os.path.join(assets, "LaunchImage.imageset")
        self.launchbg = os.path.join(assets, "LaunchBackground.imageset")
        self.appicon_json = os.path.join(self.appicon, "Contents.json")
        self.launchimg_json = os.path.join(self.launchimg, "Contents.json")
        self.launchbg_json = os.path.join(self.launchbg, "Contents.json")
        self.backup = os.path.join(BASE, "ios_icon_backup")


def source_candidates(cfg):
    return [
        ("file", "C:/Users/Administrator/Desktop/ins/111.png"),
        ("file", os.path.join(cfg.project, "android", "app", "src", "main",
                              "res", "mipmap-xxxhdpi", "ic_launcher.png")),
        ("html-base64", os.path.join(BASE, "动漫共和国-品牌预览.html")),
    ]


def resolve_source(cfg):
    """按优先级解析可用源图；全部文件缺失时从品牌预览 HTML 内嵌 base64 提取。"""
    notes = []
    for kind, path in source_candidates(cfg):
        if kind == "file":
            if os.path.isfile(path):
                try:
                    with Image.open(path) as probe:
                        probe.verify()
                    return path, "本地文件：" + path, notes
                except Exception as e:
                    notes.append("跳过不可读源 %s (%s)" % (path, e))
            else:
                notes.append("源不存在：%s" % path)
            continue

        # html-base64 兜底
        if not os.path.isfile(path):
            notes.append("HTML 兜底不存在：%s" % path)
            continue
        try:
            html = open(path, encoding="utf-8", errors="ignore").read()
            blobs = re.findall(
                r"data:image/(?:png|jpeg|jpg);base64,([A-Za-z0-9+/=\s]+)", html)
        except Exception as e:
            notes.append("HTML 读取失败：%s" % e)
            continue
        picked = []
        for b in blobs:
            try:
                raw = base64.b64decode(re.sub(r"\s+", "", b))
                im = Image.open(io.BytesIO(raw))
                im.load()
                if im.mode in ("RGBA", "LA") or "transparency" in im.info:
                    continue                       # 跳过带透明的 adaptive 前景
                picked.append((im.width * im.height, im.copy()))
            except Exception:
                continue
        if not picked:
            notes.append("HTML 内未找到可用非透明 base64 图片")
            continue
        picked.sort(key=lambda t: -t[0])
        im = picked[0][1].convert("RGB")
        os.makedirs(cfg.backup, exist_ok=True)
        out = os.path.join(cfg.backup, "fallback_source.png")
        im.save(out, "PNG")
        notes.append("从 HTML 内嵌 base64 提取 %dx%d 源图" % im.size)
        return out, "HTML 内嵌 base64 提取：" + path, notes

    raise RuntimeError("无可用源图；尝试顺序：\n  " + "\n  ".join(notes))


def corner_average(im):
    """与 Android 改包同一算法：取 (2,2)/(w-3,2)/(2,h-3)/(w-3,h-3) 四角平均色。"""
    w, h = im.size
    cs = [im.getpixel((2, 2)), im.getpixel((w - 3, 2)),
          im.getpixel((2, h - 3)), im.getpixel((w - 3, h - 3))]
    return tuple(sum(c[i] for c in cs) // len(cs) for i in range(3))


def load_source_square(cfg):
    """源图 -> 居中补成正方形 RGB 画布（补底色 #edeeed），与 Android 版一致。"""
    path, desc, notes = resolve_source(cfg)
    im = Image.open(path).convert("RGB")
    w, h = im.size
    side = max(w, h)
    sq = Image.new("RGB", (side, side), PAD_COLOR)
    sq.paste(im, ((side - w) // 2, (side - h) // 2))
    meta = {
        "path": path, "desc": desc, "notes": notes,
        "orig_size": (w, h), "square_size": (side, side),
        "corner_avg": corner_average(im), "pad_color": PAD_COLOR,
    }
    return sq, meta


def pick_font():
    for p in FONT_CANDIDATES:
        if not os.path.isfile(p):
            continue
        try:
            ImageFont.truetype(p, 32)
            return p
        except Exception:
            continue
    return None


# ----------------------------------------------------------------------------
# 目标清单：Contents.json 权威解析 + 遗留 PNG 兜底 + 启动图 / 背景
# ----------------------------------------------------------------------------
def parse_appicon_json(cfg):
    with open(cfg.appicon_json, encoding="utf-8") as f:
        data = json.load(f)
    spec = {}
    entries = data.get("images", [])
    for e in entries:
        fn = e.get("filename")
        if not fn:
            continue
        sw, sh = e["size"].lower().split("x")
        scale = int(str(e["scale"]).rstrip("x"))
        px = int(round(float(sw) * scale))
        py = int(round(float(sh) * scale))
        idiom = e.get("idiom", "")
        if fn in spec:
            old = spec[fn]
            if old["px"] != px or old["py"] != py:
                raise ValueError("同名文件在 Contents.json 中推算尺寸冲突：%s" % fn)
            old["idioms"].append(idiom)
        else:
            spec[fn] = dict(filename=fn, idioms=[idiom], size=e["size"],
                            scale=e["scale"], px=px, py=py)
    return spec, entries


def scan_legacy_pngs(cfg, spec):
    """扫描 AppIcon 目录中存在但未登记在 Contents.json 的历史尺寸（50/57/72 等）。"""
    extra = {}
    for fn in sorted(os.listdir(cfg.appicon)):
        if not fn.lower().endswith(".png") or fn in spec:
            continue
        m = LEGACY_RE.match(fn)
        if not m:
            continue
        scale = int(m.group(3))
        px = int(round(float(m.group(1)) * scale))
        extra[fn] = dict(filename=fn, idioms=["legacy(未登记)"],
                         size="%sx%s" % (m.group(1), m.group(2)),
                         scale=m.group(3) + "x", px=px, py=px)
    return extra


def build_targets(cfg):
    spec, entries = parse_appicon_json(cfg)
    extra = scan_legacy_pngs(cfg, spec)
    targets = []
    for fn in sorted(spec):
        r = spec[fn]
        targets.append(dict(group="AppIcon", filename=fn,
                            path=os.path.join(cfg.appicon, fn),
                            idiom="+".join(sorted(set(r["idioms"]))),
                            size=r["size"], scale=r["scale"],
                            px=r["px"], py=r["py"], origin="Contents.json"))
    for fn in sorted(extra):
        r = extra[fn]
        targets.append(dict(group="AppIcon", filename=fn,
                            path=os.path.join(cfg.appicon, fn),
                            idiom=r["idioms"][0], size=r["size"], scale=r["scale"],
                            px=r["px"], py=r["py"], origin="文件名推算(遗留)"))

    with open(cfg.launchimg_json, encoding="utf-8") as f:
        li = json.load(f)
    for e in li.get("images", []):
        fn = e.get("filename")
        if not fn:
            continue
        scale = int(str(e.get("scale", "1x")).rstrip("x"))
        px = LAUNCH_BASE_PX * scale
        targets.append(dict(group="LaunchImage", filename=fn,
                            path=os.path.join(cfg.launchimg, fn),
                            idiom=e.get("idiom", "universal") + (" dark" if "Dark" in fn else ""),
                            size="%dx%d" % (LAUNCH_BASE_PX, LAUNCH_BASE_PX),
                            scale=e.get("scale", "1x"), px=px, py=px,
                            origin="Contents.json(启动图)"))

    with open(cfg.launchbg_json, encoding="utf-8") as f:
        lb = json.load(f)
    for e in lb.get("images", []):
        fn = e.get("filename")
        if not fn:
            continue
        targets.append(dict(group="LaunchBackground", filename=fn,
                            path=os.path.join(cfg.launchbg, fn),
                            idiom=e.get("idiom", "universal") + (" dark" if "dark" in fn.lower() else ""),
                            size="1x1", scale="-", px=1, py=1,
                            origin="Contents.json(背景)"))

    info = dict(appicon_entries=len(entries),
                appicon_unique=len(spec),
                appicon_legacy=len(extra),
                missing_in_json=[t["filename"] for t in targets if t["group"] == "AppIcon"
                                 and t["origin"] == "Contents.json"
                                 and not os.path.isfile(t["path"])])
    return targets, info


# ----------------------------------------------------------------------------
# 生成
# ----------------------------------------------------------------------------
def make_launch_image(px, py, dark, sq, font_path):
    """纯 #0083FF 底 + 居中白字「动漫共和国」+ 居中品牌图标；字体不可用则仅色块。"""
    bg = BRAND_BLUE_DARK if dark else BRAND_BLUE
    im = Image.new("RGB", (px, py), bg)
    if font_path is None:
        return im                                  # 兜底：仅色块，无文字，图片合法

    d = ImageDraw.Draw(im)
    s = min(px, py)
    cx = px // 2

    # 居中品牌图标：白色圆角底板 + 源图（Lanczos）
    icon_side = int(round(s * 0.46))
    pad = max(1, int(round(s * 0.018)))
    top = int(round(s * 0.20))
    left = cx - icon_side // 2
    d.rounded_rectangle([left - pad, top - pad, left + icon_side + pad, top + icon_side + pad],
                        radius=max(2, int(round(s * 0.055))), fill=(255, 255, 255))
    im.paste(sq.resize((icon_side, icon_side), RESAMPLE), (left, top))

    # 主标题（居中白字）
    f1 = ImageFont.truetype(font_path, max(8, int(round(s * 0.115))))
    bb = d.textbbox((0, 0), BRAND_TEXT, font=f1)
    d.text(((px - (bb[2] - bb[0])) // 2 - bb[0], int(round(s * 0.72)) - bb[1]),
           BRAND_TEXT, font=f1, fill=(255, 255, 255))

    # 副标题
    f2 = ImageFont.truetype(font_path, max(6, int(round(s * 0.038))))
    bb2 = d.textbbox((0, 0), BRAND_SUBTEXT, font=f2)
    d.text(((px - (bb2[2] - bb2[0])) // 2 - bb2[0], int(round(s * 0.855)) - bb2[1]),
           BRAND_SUBTEXT, font=f2, fill=(0xBF, 0xE0, 0xFF))
    return im


def backup_originals(cfg):
    """复制原图到 ios_icon_backup/，不删原文件；已存在则不覆盖（保留真原件）。"""
    os.makedirs(cfg.backup, exist_ok=True)
    groups = [
        ("AppIcon.appiconset", cfg.appicon),
        ("LaunchImage.imageset", cfg.launchimg),
        ("LaunchBackground.imageset", cfg.launchbg),
    ]
    n = 0
    for name, src in groups:
        dst = os.path.join(cfg.backup, name)
        os.makedirs(dst, exist_ok=True)
        for fn in sorted(os.listdir(src)):
            sp = os.path.join(src, fn)
            if not os.path.isfile(sp):
                continue
            dp = os.path.join(dst, fn)
            if not os.path.isfile(dp):
                shutil.copy2(sp, dp)
                n += 1
    # 源图备份
    src_path, _, _ = resolve_source(cfg)
    if os.path.isfile(src_path):
        dp = os.path.join(cfg.backup, "source_" + os.path.basename(src_path))
        if not os.path.isfile(dp):
            shutil.copy2(src_path, dp)
            n += 1
    return n, cfg.backup


def do_apply(cfg, sq, font_path):
    n, bdir = backup_originals(cfg)
    print("[backup] 新增备份 %d 个文件 -> %s" % (n, bdir))

    targets, info = build_targets(cfg)
    for t in targets:
        if t["group"] == "AppIcon":
            im = sq.resize((t["px"], t["py"]), RESAMPLE)
            if im.mode != "RGB":
                im = im.convert("RGB")
            im.save(t["path"], "PNG", optimize=True)
        elif t["group"] == "LaunchImage":
            dark = "Dark" in t["filename"]
            make_launch_image(t["px"], t["py"], dark, sq, font_path).save(
                t["path"], "PNG", optimize=True)
        else:
            color = BRAND_BLUE_DARK if "dark" in t["filename"].lower() else BRAND_BLUE
            Image.new("RGB", (t["px"], t["py"]), color).save(t["path"], "PNG", optimize=True)
    print("[apply] 生成 %d 张 PNG（AppIcon %d / LaunchImage %d / LaunchBackground %d）" % (
        len(targets),
        sum(1 for t in targets if t["group"] == "AppIcon"),
        sum(1 for t in targets if t["group"] == "LaunchImage"),
        sum(1 for t in targets if t["group"] == "LaunchBackground")))
    return targets, info


# ----------------------------------------------------------------------------
# 校验
# ----------------------------------------------------------------------------
def verify_one(t):
    """尺寸与推算一致 / mode 不含透明或 alpha 全 255 / 合法 PNG。"""
    errs = []
    p = t["path"]
    if not os.path.isfile(p):
        return dict(t, actual="-", mode="-", alpha="-", png="缺失",
                    result="FAIL", errs=["文件不存在"])

    with open(p, "rb") as f:
        sig = f.read(8)
    if sig != PNG_SIG:
        errs.append("PNG 签名错误")

    fmt = None
    try:
        with Image.open(p) as probe:
            fmt = probe.format
            probe.verify()                          # PNG 结构完整性
    except Exception as e:
        errs.append("verify 失败:%s" % e)

    try:
        with Image.open(p) as im:
            im.load()                               # 完整解码
            size = im.size
            mode = im.mode
            has_transparency = "transparency" in im.info
            if mode in ("RGBA", "LA", "PA"):
                ext = im.getchannel("A").getextrema()
                alpha_ok = (ext == (255, 255))
                alpha = "alpha=%s" % (ext,)
            elif mode == "RGB":
                alpha_ok, alpha = True, "无alpha(RGB)"
            elif mode == "P":
                alpha_ok, alpha = (not has_transparency), ("P/transparency" if has_transparency else "P/不透明")
            elif mode in ("L", "1", "I", "F", "CMYK"):
                alpha_ok, alpha = True, "无alpha(%s)" % mode
            else:
                alpha_ok, alpha = False, "未知mode=%s" % mode
    except Exception as e:
        return dict(t, actual="-", mode="-", alpha="-", png="损坏",
                    result="FAIL", errs=errs + ["解码失败:%s" % e])

    if fmt != "PNG":
        errs.append("format=%s" % fmt)
    if size != (t["px"], t["py"]):
        errs.append("尺寸 %s != 推算 %s" % (size, (t["px"], t["py"])))
    if not alpha_ok:
        errs.append("存在透明/alpha 非全255")
    if t["group"] == "AppIcon" and mode != "RGB" and not (alpha_ok and mode == "RGBA"):
        errs.append("AppIcon 非 RGB")

    return dict(t, actual="%dx%d" % size, mode=mode, alpha=alpha,
                png="OK" if fmt == "PNG" and not errs else ("OK" if fmt == "PNG" else fmt),
                result="PASS" if not errs else "FAIL", errs=errs)


def dwidth(s):
    return sum(2 if ord(c) > 0x2E80 else 1 for c in s)


def pad(s, w):
    return s + " " * max(0, w - dwidth(s))


def print_table(rows):
    heads = ["类别", "文件名", "idiom", "size(pt)", "scale",
             "推算px", "实际px", "mode", "alpha", "PNG", "结果"]
    widths = [16, 30, 22, 12, 6, 9, 9, 6, 18, 5, 6]
    line = " | ".join(pad(h, w) for h, w in zip(heads, widths))
    print(line)
    print("-" * dwidth(line))
    for r in rows:
        cells = [r["group"], r["filename"], r["idiom"], r["size"], r["scale"],
                 "%dx%d" % (r["px"], r["py"]), r["actual"], r["mode"],
                 r["alpha"], r["png"], r["result"]]
        print(" | ".join(pad(str(c), w) for c, w in zip(cells, widths)))
        if r["errs"]:
            print("      !! " + "; ".join(r["errs"]))
    print("-" * dwidth(line))
    npass = sum(1 for r in rows if r["result"] == "PASS")
    print("合计 %d 张 / PASS %d / FAIL %d" % (len(rows), npass, len(rows) - npass))
    return npass == len(rows)


def do_verify(cfg):
    targets, info = build_targets(cfg)
    rows = [verify_one(t) for t in targets]
    print("========== iOS 图标逐张校验表（size / alpha / PNG 断言）==========")
    ok = print_table(rows)
    print("Contents.json 条目 %d 条 / 唯一文件名 %d 个 / 遗留未登记尺寸 %d 个 / 缺失待补 %d 个" % (
        info["appicon_entries"], info["appicon_unique"], info["appicon_legacy"],
        len(info["missing_in_json"])))
    print("VERIFY: %s" % ("PASS" if ok else "FAIL"))
    return ok


def do_status(cfg, sq, meta, font_path):
    targets, info = build_targets(cfg)
    print("========== status ==========")
    print("工程路径        : %s" % cfg.project)
    print("实际使用源图    : %s" % meta["path"])
    print("源图说明        : %s" % meta["desc"])
    for n in meta["notes"]:
        print("  · %s" % n)
    print("源图原始尺寸    : %dx%d  ->  正方形画布 %dx%d" % (
        meta["orig_size"][0], meta["orig_size"][1],
        meta["square_size"][0], meta["square_size"][1]))
    print("四角均色(Android算法): #%02x%02x%02x  |  实际补底色: #%02x%02x%02x" % (
        meta["corner_avg"] + meta["pad_color"]))
    print("系统字体        : %s" % (font_path or "不可用（生成时仅色块无文字）"))
    print("Contents.json   : %d 条 / 唯一 filename %d 个" % (
        info["appicon_entries"], info["appicon_unique"]))
    print("遗留未登记 PNG  : %d 个" % info["appicon_legacy"])
    print("缺失待补文件    : %s" % (info["missing_in_json"] or "无"))
    print("目标 PNG 总数   : %d 张（AppIcon %d / LaunchImage %d / LaunchBackground %d）" % (
        len(targets),
        sum(1 for t in targets if t["group"] == "AppIcon"),
        sum(1 for t in targets if t["group"] == "LaunchImage"),
        sum(1 for t in targets if t["group"] == "LaunchBackground")))
    bcount = 0
    if os.path.isdir(cfg.backup):
        for dp, _, fns in os.walk(cfg.backup):
            bcount += len([f for f in fns if f.lower().endswith(".png")])
    print("备份目录        : %s（现有 %d 个 png）" % (cfg.backup, bcount))
    print("========== status 结束（只读，无写入）==========")


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "status"
    if cmd not in ("apply", "verify", "status"):
        print("用法: python ios_icon_gen.py apply|verify|status [--project=路径]")
        return 2
    project = DEFAULT_PROJECT
    for a in args[1:]:
        if a.startswith("--project="):
            project = a.split("=", 1)[1]
    cfg = Cfg(project)

    if cmd == "verify":
        return 0 if do_verify(cfg) else 1

    sq, meta = load_source_square(cfg)
    font_path = pick_font()
    if cmd == "status":
        do_status(cfg, sq, meta, font_path)
        return 0

    do_apply(cfg, sq, font_path)
    print()
    return 0 if do_verify(cfg) else 1


if __name__ == "__main__":
    sys.exit(main())
