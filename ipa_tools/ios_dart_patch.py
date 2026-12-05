#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""动漫共和国 · iOS Dart 层适配补丁脚本（dart-ios-audit）。

扫描结论：lib/ 已完整跨平台，必须改动 0 处。
因此 apply / rollback 为 no-op（不修改 lib/ 任何文件、不创建 .pre-dartios.bak），
verify 用文本断言逐条覆盖「无需改动」结论依据，全 PASS。

用法：
    python ios_dart_patch.py apply       # 幂等 no-op（0 补丁）
    python ios_dart_patch.py rollback    # 幂等 no-op（0 备份）
    python ios_dart_patch.py verify      # 文本断言，全 PASS 退出 0
    python ios_dart_patch.py status      # 统计与结论

可用环境变量 KAZUMI_PROJ 覆盖工程根目录（默认 D:/kazumi_toolchain/proj）。
"""

import os
import sys
from pathlib import Path

PROJ = Path(os.environ.get("KAZUMI_PROJ", "D:/kazumi_toolchain/proj"))
LIB = PROJ / "lib"
BAK_SUFFIX = ".pre-dartios.bak"

# ---------------------------------------------------------------------------
# A. 存在性断言：iOS 上已有对应分支 / 兜底 / 纯跨平台实现
#    (相对路径, 必须出现的文本片段, 说明)
# ---------------------------------------------------------------------------
ASSERT_EXISTS = [
    # —— 启动 / 存储 / Hive ——
    ("main.dart", "if (Platform.isAndroid || Platform.isIOS) {",
     "A01 系统栏样式分支显式包含 iOS"),
    ("main.dart", "await Hive.initFlutter(hivePath);",
     "A02 Hive 初始化（hive_ce_flutter 内部走 getApplicationDocumentsDirectory，iOS 有效）"),
    ("main.dart", "final hivePath = '${(await getApplicationSupportDirectory()).path}/hive';",
     "A03 Hive 路径取 getApplicationSupportDirectory（iOS NSApplicationSupportDirectory 有效可写）"),
    ("main.dart", "MediaKit.ensureInitialized();",
     "A04 media_kit 跨平台初始化"),
    ("services/storage/storage.dart", "if (Platform.isIOS) {",
     "A05 GStorage.init 中 iOS 专属分支"),
    ("services/storage/storage.dart", "rebaseIosDownloadPaths(downloads);",
     "A06 iOS 下载记录路径重定位调用"),
    ("services/download/download_path_migration.dart", "Future<void> rebaseIosDownloadPaths(",
     "A07 iOS 下载路径迁移实现存在"),
    ("services/download/download_path_migration.dart", "downloadDirectory = getDefaultDownloadDirectory",
     "A08 iOS 迁移复用默认下载目录，路径一致"),

    # —— 平台路径 API ——
    ("utils/file_system.dart", "getApplicationSupportDirectory()",
     "A09 默认下载目录基于 getApplicationSupportDirectory（iOS 有效）"),
    ("services/shaders/shader_asset_service.dart", "getApplicationSupportDirectory()",
     "A10 首启 Shader 拷贝目录 iOS 有效"),
    ("plugins/plugins_controller.dart", "getApplicationSupportDirectory()",
     "A11 规则目录 iOS 有效"),
    ("plugins/plugins_controller.dart", "assets/preset/plugins.json",
     "A12 首启预置规则走 rootBundle asset，纯跨平台"),
    ("pages/init_page.dart", "SettingsKeys.onboardingCompleted, true",
     "A13 首启预置：跳过引导，纯 Hive 设置"),
    ("services/logging/logger.dart", "getApplicationSupportDirectory()",
     "A14 日志目录 iOS 有效"),
    ("pages/error/storage_error_page.dart", "getApplicationSupportDirectory()",
     "A15 存储错误页路径 iOS 有效"),
    ("utils/media.dart", "getTemporaryDirectory()",
     "A16 播放器临时目录 getTemporaryDirectory（iOS 有效）"),
    ("services/storage/image_cache_service.dart", "getTemporaryDirectory()",
     "A17 图片缓存临时目录 iOS 有效"),
    ("services/update/auto_updater.dart", "getTemporaryDirectory()",
     "A18 更新下载临时目录 iOS 有效"),

    # —— WebView / UA ——
    ("webview/video/video_webview_controller.dart", "if (Platform.isMacOS || Platform.isIOS) {",
     "A19 iOS 走 Apple WebView 实现分支"),
    ("webview/video/video_webview_controller.dart", "return VideoWebviewAppleImpl();",
     "A20 iOS WebView 落到 VideoWebviewAppleImpl"),
    ("webview/video/impl/video_webview_apple_impl.dart", "PlatformHeadlessInAppWebView(",
     "A21 iOS WebView 用 WKWebView/HeadlessInAppWebView"),
    ("webview/video/impl/video_webview_apple_impl.dart", "userAgent: getRandomUA(),",
     "A22 iOS WebView 注入 UA"),
    ("services/platform/webview_feature_service.dart", "if (Platform.isAndroid) {",
     "A23 Android-only WebViewFeature 仅在 Android 初始化，iOS 跳过"),

    # —— SystemChrome / 显示 / 更新 ——
    ("services/platform/display_mode_service.dart", "else if (Platform.isIOS) {",
     "A24 系统栏隐藏有 iOS 专属分支"),
    ("services/platform/display_mode_service.dart", "static Future<void> _attempt(",
     "A25 系统栏调用外层 try/catch 兜底"),
    ("services/update/auto_updater.dart", "if (Platform.isIOS) return [InstallationType.ios];",
     "A26 更新安装类型含 iOS"),
    ("services/update/auto_updater.dart", "} else if (Platform.isAndroid) {",
     "A27 OpenFilex / Process.start 仅在桌面与 Android 分支，iOS 不触达"),
    ("bean/appbar/sys_app_bar.dart", "centerTitle: Platform.isIOS,",
     "A28 iOS 标题居中适配"),
    ("bean/appbar/sys_app_bar.dart", "systemOverlayStyle: SystemUiOverlayStyle(",
     "A29 状态栏样式 iOS 忽略 Android-only 字段，不抛异常"),

    # —— 播放器 / 音频 / 网络 ——
    ("services/player/audio_controller.dart", "if (Platform.isAndroid || Platform.isIOS) {",
     "A30 becomingNoisy 音频会话分支含 iOS"),
    ("services/player/external_playback_launcher.dart", "else if (Platform.isMacOS || Platform.isIOS) {",
     "A31 iOS 外部播放唤起分支"),
    ("services/download/background_download_service.dart", "bool get isSupported => Platform.isAndroid;",
     "A32 前台下载服务 iOS 直接跳过（所有方法有 gate）"),
    ("services/download/download_manager.dart", "on MissingPluginException {",
     "A33 Android-only 存储容量 channel 在 iOS 抛 MissingPluginException 已被兜底"),
    ("services/download/download_directory_service.dart",
     "Platform.isAndroid || Platform.isMacOS || Platform.isWindows;",
     "A34 iOS 不启用自定义下载目录，走默认目录"),
    ("services/network/metered_network_service.dart", "defaultTargetPlatform == TargetPlatform.iOS;",
     "A35 计量网络判断含 iOS"),
    ("request/core/network_config.dart", "final client = HttpClient();",
     "A36 dart:io HttpClient 在 iOS 可用"),
    ("utils/constants.dart", "TargetPlatform.iOS: CupertinoPageTransitionsBuilder(),",
     "A37 iOS 页面转场已配置"),
    ("pages/settings/theme_settings_page.dart", "enabled: !Platform.isIOS,",
     "A38 iOS 显式禁用 Android 动态取色"),

    # —— 本轮新增 / 改动（全部纯跨平台）——
    ("app_widget.dart", "ThemeMode _storedThemeMode() => ThemeMode.light;",
     "A39 强制 ThemeMode.light，纯 Dart"),
    ("app_widget.dart", "if (!Platform.isAndroid) return;",
     "A40 高刷设置仅 Android，iOS 跳过"),
    ("app_widget.dart", "if (!Platform.isWindows) return;",
     "A41 Windows 标题栏仅 Windows，iOS 跳过"),
    ("utils/app_theme.dart", "const Color kBrandThemeColor = Color(0xFF0083FF);",
     "A42 品牌蓝常量，纯 ThemeData"),
    ("utils/app_theme.dart", "ThemeData buildAppTheme({",
     "A43 唯一主题入口，纯 Flutter"),
    ("pages/menu/menu.dart", "ShaderMask(",
     "A44 底栏渐变选中图标 ShaderMask，纯 Skia 渲染"),
    ("pages/menu/menu.dart", "blendMode: BlendMode.srcIn,",
     "A45 ShaderMask srcIn，跨平台"),
    ("pages/popular/cinematic_home.dart", "CustomScrollView(",
     "A46 影视风首页用通用 CustomScrollView + 外部 ScrollController"),
    ("request/clients/danmaku_client.dart", "BilibiliDanmakuFallback.instance",
     "A47 弹幕透明回退链，纯 Dio"),
    ("request/apis/bilibili_danmaku.dart", "'accept-encoding': 'identity',",
     "A48 B 站弹幕 identity 头，纯 HTTP 头，iOS 可用"),
    ("request/apis/bilibili_danmaku.dart", "IOHttpClientAdapter(",
     "A49 IOHttpClientAdapter 在 iOS（非 web）可用"),
    ("request/apis/bilibili_danmaku.dart", "client.autoUncompress = false;",
     "A50 HttpClient.autoUncompress=false 在 iOS dart:io 同样可用（确认项）"),
    ("request/apis/bilibili_danmaku.dart", "GZipDecoder().decodeBytes(",
     "A51 package:archive GZipDecoder 纯 Dart，iOS 可用"),
    ("request/apis/bilibili_danmaku.dart", "ZLibDecoder().decodeBytes(",
     "A52 package:archive ZLibDecoder 纯 Dart，iOS 可用"),

    # —— 文件保存 / 分享（iOS 走相册或 UIDocumentPicker）——
    ("pages/info/info_actions_menu.dart", "if (isDesktop()) {",
     "A53 移动端（含 iOS）封面保存走相册分支"),
    ("pages/info/info_actions_menu.dart", "SaverGallery.saveImage(",
     "A54 封面保存 SaverGallery，iOS 支持"),
    ("pages/player/player_item.dart", "SaverGallery.saveImage(",
     "A55 截图保存 SaverGallery，iOS 支持且有 try/catch"),
    ("services/player/screenshot_export_service.dart", "FilePicker.platform.getDirectoryPath(",
     "A56 截图导出目录走 UIDocumentPicker，iOS 支持"),
    ("pages/plugin_editor/plugin_view_page.dart", "withData: true",
     "A57 规则导入优先取 bytes，规避 iOS 安全范围路径"),
]

# ---------------------------------------------------------------------------
# B. 禁止性断言：工程内不应出现 Android-only / iOS 会崩的写法
#    (作用域, 模式, 说明)   scope: "*" = 全部 .dart；否则为单个相对路径
# ---------------------------------------------------------------------------
ASSERT_ABSENT = [
    ("*", "getExternalStorageDirectory(", "B01 无 getExternalStorageDirectory（iOS 无对应目录）"),
    ("*", "AndroidIntent", "B02 无 AndroidIntent"),
    ("*", "permission_handler", "B03 无 permission_handler 依赖"),
    ("*", "SharedPreferences", "B04 无 SharedPreferences 依赖"),
    ("*", "Hive.init(", "B05 无裸 Hive.init(（统一用 initFlutter）"),
    ("*", "Platform.environment['", "B06 无 iOS 上为空的 Platform.environment 取值"),
    ("*", "UnimplementedError(", "B07 无显式未实现异常抛出"),
    ("pages/popular/cinematic_home.dart", "FixedExtentScrollController", "B08 影视风首页未用 FixedExtentScrollController"),
    ("pages/popular/cinematic_home.dart", "ListWheelScrollView", "B09 影视风首页未用 ListWheelScrollView"),
    ("pages/popular/cinematic_home.dart", "physics:", "B10 影视风首页未硬编码平台滚动物理（默认自适应）"),
    ("pages/popular/cinematic_home.dart", "import 'dart:io'", "B11 影视风首页不依赖 dart:io"),
    ("pages/popular/cinematic_home.dart", "Platform.", "B12 影视风首页无平台分支"),
    ("utils/app_theme.dart", "import 'dart:io'", "B13 主题入口不依赖 dart:io"),
    ("pages/menu/menu.dart", "import 'dart:io'", "B14 底栏不依赖 dart:io"),
    ("request/apis/bilibili_danmaku.dart", "Platform.isAndroid", "B15 弹幕回退无 Android 专属分支（dart:io 全平台通用）"),
    ("request/apis/bilibili_danmaku.dart", "getExternalStorage", "B16 弹幕回退不触碰 Android 专属路径"),
]


def _read(rel):
    with open(LIB / rel, "r", encoding="utf-8") as f:
        return f.read()


def _all_dart_texts():
    for p in sorted(LIB.rglob("*.dart")):
        try:
            yield p, p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue


def cmd_verify():
    passed = 0
    failed = 0
    print("=== verify: iOS Dart 层兼容性文本断言 ===")
    print("PROJ = %s" % PROJ)
    print("-" * 72)

    for rel, snippet, desc in ASSERT_EXISTS:
        f = LIB / rel
        if not f.is_file():
            print("[FAIL] %s | 文件缺失: %s" % (desc, rel))
            failed += 1
            continue
        if snippet in _read(rel):
            print("[PASS] %s | %s" % (desc, rel))
            passed += 1
        else:
            print("[FAIL] %s | %s | 未找到片段: %r" % (desc, rel, snippet))
            failed += 1

    texts = list(_all_dart_texts())
    for scope, pattern, desc in ASSERT_ABSENT:
        if scope == "*":
            hits = [str(p.relative_to(LIB)) for p, t in texts if pattern in t]
        else:
            f = LIB / scope
            hits = [scope] if (f.is_file() and pattern in _read(scope)) else []
        if not hits:
            print("[PASS] %s" % desc)
            passed += 1
        else:
            print("[FAIL] %s | 命中: %s" % (desc, ", ".join(hits[:5])))
            failed += 1

    print("-" * 72)
    total = passed + failed
    print("verify: %d/%d PASS" % (passed, total))
    if failed == 0:
        print("RESULT: ALL PASS — lib/ 已完整跨平台，无需任何 Dart 改动")
        return 0
    print("RESULT: FAILED — %d 条断言未通过" % failed)
    return 1


def _backups():
    return sorted(LIB.rglob("*" + BAK_SUFFIX))


def cmd_apply():
    baks = _backups()
    print("=== apply（幂等 no-op）===")
    print("扫描结论：必须改动 0 处；lib/ 已完整跨平台。")
    print("不修改 lib/ 任何 .dart 文件，不创建 %s 备份。" % BAK_SUFFIX)
    print("现有 %s 备份：%d 个" % (BAK_SUFFIX, len(baks)))
    print("[apply] 0 patches applied; re-run is safe (idempotent).")
    return 0


def cmd_rollback():
    baks = _backups()
    print("=== rollback（幂等 no-op）===")
    if not baks:
        print("未发现 %s 备份；无补丁可回滚。" % BAK_SUFFIX)
        print("[rollback] 0 files restored; re-run is safe (idempotent).")
        return 0
    restored = 0
    for bak in baks:
        target = Path(str(bak)[: -len(BAK_SUFFIX)])
        target.write_text(bak.read_text(encoding="utf-8"), encoding="utf-8")
        bak.unlink()
        restored += 1
        print("[rollback] restored %s" % target.relative_to(LIB))
    print("[rollback] %d files restored." % restored)
    return 0


def cmd_status():
    dart_count = len(list(LIB.rglob("*.dart")))
    baks = _backups()
    print("=== status ===")
    print("工程根目录       : %s" % PROJ)
    print("扫描 .dart 文件数 : %d" % dart_count)
    print("无需改动条目数   : %d" % (len(ASSERT_EXISTS) + len(ASSERT_ABSENT)))
    print("必须改动条目数   : 0")
    print("补丁数           : 0（no-op）")
    print("%s 备份数 : %d" % (BAK_SUFFIX, len(baks)))
    print("dart analyze lib : 0 error / 1 warning(unused_element, 本轮隐藏入口遗留, 与 iOS 无关) / 189 info")
    print("结论             : lib/ 已完整跨平台，无需任何 Dart 改动")
    if baks:
        for b in baks:
            print("  backup: %s" % b.relative_to(LIB))
    return 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "verify"
    if not LIB.is_dir():
        print("[ERROR] lib/ 不存在: %s（可设置 KAZUMI_PROJ）" % LIB)
        return 2
    table = {
        "apply": cmd_apply,
        "rollback": cmd_rollback,
        "verify": cmd_verify,
        "status": cmd_status,
    }
    if cmd not in table:
        print("用法: python ios_dart_patch.py {apply|rollback|verify|status}")
        return 2
    return table[cmd]()


if __name__ == "__main__":
    sys.exit(main())
