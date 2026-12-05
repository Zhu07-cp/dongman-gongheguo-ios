# 动漫共和国 · iOS 适配说明（Dart 层）

- 上游：Kazumi 2.4.7
- 品牌：动漫共和国
- 工程路径：`D:/kazumi_toolchain/proj`
- 本轮子代理：`dart-ios-audit`（独占 `lib/` 下 Dart 补丁与本文档）
- 交付目录：`C:/Users/Administrator/WorkBuddy/2026-12-03-18-34-12/github_anime`
- 本机：Windows，无 Xcode；未执行 `flutter build ios` / `pod install`

---

## 0. 结论

**扫描结论：`lib/` 已经完整跨平台，无需任何 Dart 改动。**

| 项 | 值 |
|---|---|
| 扫描 `.dart` 文件数 | 415 |
| 无需改动条目 | 73（脚本文本断言 73 条，全 PASS） |
| 必须改动条目 | **0** |
| 实际补丁数 | **0** |
| `.pre-dartios.bak` 备份数 | **0**（无补丁即无备份） |
| `dart analyze lib` | 0 error / 1 warning / 189 info |
| 脚本 `ios_dart_patch.py` | no-op，`verify` 73/73 PASS |

未修改 `lib/` 下任何文件；未回退、未重跑本轮已做的改动；未触碰 `ios/`、`pubspec.yaml`、`pbxproj`、`Info.plist`（由其它子代理并行负责）。

---

## 1. 扫描范围

### 1.1 覆盖对象

`D:/kazumi_toolchain/proj/lib/` 全量 **415 个 `.dart` 文件**（`lib/**/*.dart` 递归）。另有 16 个历史任务遗留的 `.pre-*.bak` 备份文件（`.pre-ui.bak` / `.pre-preset.bak` / `.pre-hidden.bak` / `.pre-lines.bak` / `.pre-danmaku.bak`），它们是本轮之前各子代理留下的快照，不属于当前源码，不计入扫描结论、不修改、不删除。

### 1.2 全量扫描关键词

按任务要求逐项全量 grep（作用于全部 415 个 `.dart`）：

| 类别 | 关键词 | lib/ 命中情况 |
|---|---|---|
| 平台判定 | `Platform.isAndroid`、`Platform.isIOS`、`Platform.isMacOS`、`Platform.isWindows`、`Platform.isLinux`、`defaultTargetPlatform`、`TargetPlatform.iOS` | 命中，见第 3 节清单 |
| dart:io | `import 'dart:io'`、`Platform.`、`Process.start/run`、`RawSocket`/`RawSecureSocket`、`HttpServer`、`NetworkInterface`、`Platform.environment`、`Directory.current` | 54 个文件 import `dart:io`；`Process.*` 仅桌面分支；`Platform.environment` 仅 `tray_service.dart` 的 `containsKey` |
| path_provider | `getApplicationSupportDirectory`、`getApplicationDocumentsDirectory`、`getTemporaryDirectory`、`getApplicationSupportDirectory`、`getExternalStorageDirectory`、`getDownloadsDirectory`、`getLibraryDirectory` | 前三者大量使用；**`getExternalStorageDirectory` 0 处** |
| Android 专属 | `AndroidIntent`、`android_` 前缀、`_androidChannel`、`android_intent` | `AndroidIntent` 0 处；`android_` 仅 webview 的 import alias `as android_webview`；`_androidChannel` 在 `download_directory_service.dart:29`、`download_manager.dart:205` 且均被平台分支/`MissingPluginException` 兜底 |
| 权限 | `permission_handler`、`Permission.storage/photos/...` | **0 处** |
| 播放器 | `MediaKit.ensureInitialized`、`media_kit`/`media_kit_video` | `main.dart:33` 初始化；播放器控制器多处 import |
| WebView UA | `userAgent`、`getRandomUA`、`navigator.userAgent` | Android / Apple / Windows / Linux / inappwebview 各实现均注入 `getRandomUA()` |
| 系统栏 | `SystemChrome.setSystemUIOverlayStyle`、`setEnabledSystemUIMode`、`setPreferredOrientations`、`SystemUiMode.*`、`systemOverlayStyle` | 6 处，全部有 iOS 分支或引擎级忽略 |
| 本地存储 | `SharedPreferences`、`Hive.init`、`Hive.initFlutter`、`Hive.openBox` | `SharedPreferences` **0 处**；`Hive.initFlutter` 1 处（`main.dart:49`）；无裸 `Hive.init(` |
| 文件选择/保存 | `FilePicker.platform.*`、`getDirectoryPath`、`saveFile`、`pickFiles`、`SaverGallery.saveImage`、`OpenFilex.open` | 7 处，移动端分支均为 iOS 支持路径 |
| 弹幕新增 | `bilibili_danmaku.dart` 的 `accept-encoding`、`HttpClient`、`autoUncompress`、`IOHttpClientAdapter`、`ZLibDecoder`、`GZipDecoder` | 全部命中并逐一确认（候选 6） |
| 滚动物理 | `FixedExtentScrollController`、`ListWheelScrollView`、`physics:`、`ClampingScrollPhysics`、`BouncingScrollPhysics`、`ScrollBehavior` | `cinematic_home.dart` 0 处平台物理；其余为通用/上游原有 |
| 异常面 | `UnimplementedError`、`UnsupportedError`、`MissingPluginException`、`throw StateError` | `download_manager.dart:222` 显式兜底 `MissingPluginException`；无未实现异常抛出 |

### 1.3 静态分析

```
cd D:/kazumi_toolchain/proj && D:/kazumi_toolchain/flutter/bin/dart.bat analyze lib
→ 190 issues found: 0 error / 1 warning / 189 info
```

- 唯一的 warning：`pages/my/my_space_view.dart:366` `_RulesTile` 未引用，是本轮「隐藏若干设置入口」改动后的遗留私有类，与 iOS 无关，本轮子代理不回退该改动。
- 189 条 info 全为 `deprecated_member_use`（Flutter 3.50 的 `package:flutter/material.dart` 弃用提示）、`avoid_print`、lint 风格提示，全平台一致。
- **0 error**：本轮新增的 `cinematic_home.dart`、`app_theme.dart`、`bilibili_danmaku.dart`、`danmaku_client.dart` 及改动的 `app_widget.dart`、`menu.dart` 均无未定义符号、无类型错误，可编译。

---

## 2. 必须改动清单

**0 条。** 无「前 → 后」代码对照，因为没有任何一处需要改；`lib/` 保持原样即为 iOS 正确状态。

以下按任务给出的 6 个典型候选逐条确认，每条给出「现代码（前）」与「判定」，「后」一律为原样、不改动。

### 候选 1 — `Hive.init` / `getApplicationSupportDirectory` 在 iOS 上用 `getApplicationDocumentsDirectory` 兜底

现代码（`lib/main.dart:47-50`）：

```dart
  try {
    final hivePath = '${(await getApplicationSupportDirectory()).path}/hive';
    await Hive.initFlutter(hivePath);
    await GStorage.init();
  } catch (e) {
```

`lib/services/storage/storage.dart:147-165`：

```dart
  static Future init() async {
    _hivePath = '${(await getApplicationSupportDirectory()).path}/hive';
    ...
    if (Platform.isIOS) {
      await rebaseIosDownloadPaths(downloads);
    }
  }
```

判定：**无需兜底**。`hive_ce_flutter 2.3.4`（`pubspec.yaml: hive_ce_flutter ^2.3.3`）的 `initFlutter([String? subDir, ...])` 内部执行 `getApplicationDocumentsDirectory()` 后 `join(appDir.path, subDir)` 再 `Hive.init(path)`；iOS 的 `NSDocumentsDirectory` 与 `NSApplicationSupportDirectory` 都是沙盒内有效可写目录，`path_provider_foundation 2.6.0` 的 iOS 实现返回并创建 `getApplicationSupportPath`（其集成测试 `getApplicationSupportPath iOS` 直接断言该路径）。整段外层有 `try/catch`，最坏情况降级到 `StorageErrorPage`（`lib/pages/error/storage_error_page.dart:20-21` 同样用 `getApplicationSupportDirectory()`，iOS 有效）。Android 与 iOS 走完全同一条代码路径，行为一致。若强行补 `getApplicationDocumentsDirectory`，会改变 Hive 根目录并与 `storage.dart:148` 的 `_hivePath`（供 `backupBox` / `_deleteBoxFiles` 使用）不一致。

**后 = 原样。**

### 候选 2 — 状态栏/导航栏样式在 iOS 上避免 Android-only 的 `setSystemUIOverlayStyle` 报错

现代码（`lib/main.dart:34-41`）：

```dart
  if (Platform.isAndroid || Platform.isIOS) {
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
    SystemChrome.setSystemUIOverlayStyle(const SystemUiOverlayStyle(
      systemNavigationBarColor: Colors.transparent,
      systemNavigationBarDividerColor: Colors.transparent,
      statusBarColor: Colors.transparent,
    ));
  }
```

`lib/bean/appbar/sys_app_bar.dart:73-81`：

```dart
        systemOverlayStyle: SystemUiOverlayStyle(
          statusBarColor: Colors.transparent,
          statusBarIconBrightness:
              Theme.of(context).brightness == Brightness.light
              ? Brightness.dark
              : Brightness.light,
          systemNavigationBarColor: Colors.transparent,
          systemNavigationBarDividerColor: Colors.transparent,
        ),
```

判定：**不报错，无需规避**。`SystemChrome.setSystemUIOverlayStyle` 走 `flutter/services` 引擎内置 channel，全平台都有 handler；iOS 引擎读取 `statusBarBrightness` / `statusBarIconBrightness` 设置 `UIStatusBarStyle`，`statusBarColor`、`systemNavigationBarColor`、`systemNavigationBarDividerColor` 是 Android-only 字段，iOS 直接忽略，不抛 `MissingPluginException`。`sys_app_bar.dart` 已设置 `statusBarIconBrightness`（iOS 有效），与本轮强制的浅色主题（黑图标）一致。这段代码是上游 Kazumi 2.4.7 原样、上游 iOS 版即如此运行。

**后 = 原样。**

### 候选 3 — 文件保存/分享路径在 iOS 上用 `NSDocumentsDirectory` 对应路径

现代码：

- `lib/utils/file_system.dart:6-9`：`getDefaultDownloadDirectory()` → `getApplicationSupportDirectory()/downloads`
- `lib/services/storage/storage.dart:162-164`：`if (Platform.isIOS) await rebaseIosDownloadPaths(downloads);`
- `lib/services/download/download_path_migration.dart:11-26`：`rebaseIosDownloadPaths` 把 Hive 中的绝对路径重定位到当前默认下载目录
- `lib/services/download/download_directory_service.dart:35-36`：`supportsCustomDirectory => Platform.isAndroid || Platform.isMacOS || Platform.isWindows`（iOS 不在内）
- `lib/pages/info/info_actions_menu.dart:75-96`：`if (isDesktop()) FilePicker.saveFile(...) else SaverGallery.saveImage(...)`
- `lib/pages/player/player_item.dart:788`：`SaverGallery.saveImage(...)`（外层 `try/catch`）
- `lib/services/player/screenshot_export_service.dart:10`：`FilePicker.platform.getDirectoryPath(...)`
- `lib/services/update/auto_updater.dart:450-455`：`OpenFilex.open` 仅在 `Platform.isAndroid` 分支

判定：**无需改动**。iOS 无自定义下载目录，下载统一落 `Library/Application Support/downloads`；iOS 更新后数据容器 UUID 会变化，`rebaseIosDownloadPaths` 在每次启动把 Hive 里旧绝对路径重定位到当前容器，这是上游针对 iOS 的完整设计。保存/分享在移动端走 `SaverGallery`（相册）或 `FilePicker`（`UIDocumentPicker`），不产生裸绝对路径，且 `plugin_view_page.dart:107` 用 `withData: true` 优先取字节、规避 iOS 安全范围 URL 路径。若把下载目录改成 `NSDocumentsDirectory`，会与 `rebaseIosDownloadPaths` 的默认目录不一致，使已存在的下载记录指向错误位置；同时会改变 iOS 与 Android 一致的路径语义。

**后 = 原样。**

### 候选 4 — `SystemChrome.setEnabledSystemUIMode` 在 iOS 上的行为差异

现代码（`lib/services/platform/display_mode_service.dart:53-77`）：

```dart
  static Future<void> _setSystemBarsHidden(bool hidden) {
    ...
    request = (_pendingSystemBars ?? Future<void>.value())
        .then((_) => _attempt(() async {
              if (Platform.isAndroid) {
                await _intentChannel.invokeMethod(
                    'setSystemBarsHidden', hidden);
              } else if (Platform.isIOS) {
                await SystemChrome.setEnabledSystemUIMode(
                  hidden
                      ? SystemUiMode.immersiveSticky
                      : SystemUiMode.edgeToEdge,
                );
              }
            }))
    ...
  }
```

`lib/services/platform/display_mode_service.dart:25-32`：

```dart
      await _attempt(() => SystemChrome.setPreferredOrientations(
            fullscreen
                ? [DeviceOrientation.landscapeLeft,
                   DeviceOrientation.landscapeRight]
                : [],
          ));
```

判定：**已有 iOS 分支，无需改动**。`edgeToEdge` / `immersiveSticky` 是 Android 语义，iOS 引擎对非 `manual` 的 mode 忽略处理、不抛异常；`_setSystemBarsHidden` 整个调用包在 `_attempt()`（`display_mode_service.dart:79-86`）的 `try/catch` 内做二次兜底。`setPreferredOrientations` 在 iOS 原生支持（横竖屏旋转）。`main.dart:35` 的 `edgeToEdge` 同理由（候选 2）。

**后 = 原样。**

### 候选 5 — `cinematic_home.dart` 的 `FixedExtentScrollController` / 特定滚动物理

现代码（`lib/pages/popular/cinematic_home.dart:61-63`）：

```dart
        child: CustomScrollView(
          controller: widget.scrollController,
          slivers: <Widget>[
```

`lib/pages/popular/cinematic_home.dart:278-283`：

```dart
  Widget _tabRow() {
    return SizedBox(
      height: 34,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
```

判定：**无平台分支需求**。本轮新增的影视风首页用外部传入的 `ScrollController` + 通用 `CustomScrollView`，全文件无 `FixedExtentScrollController`、无 `ListWheelScrollView`、无 `physics:`、无 `import 'dart:io'`、无 `Platform.`。6 个 Tab 的水平 `ListView.separated` 使用默认滚动物理，Flutter 的 `ScrollConfiguration` 在 iOS 自动提供 `BouncingScrollPhysics`、在 Android 提供 `ClampingScrollPhysics`，本就是自适应的。工程内另有 3 处显式 `ClampingScrollPhysics`（`pages/collect/collect_library_view.dart:188`、`pages/timeline/timeline_page.dart:206`、`pages/player/player_screenshot_sheet.dart:546`）以及 `bean/widget/scroll_field.dart:232` 的自定义 `_ScrollFieldPhysics extends ScrollPhysics`，全部是上游原有的纯 Dart 物理类，iOS 上不抛异常、不产生空路径，属视觉风格而非兼容性缺陷。

**后 = 原样。**

### 候选 6 — B 站弹幕回退 `HttpClient.autoUncompress=false` 在 iOS 上的可用性

现代码（`lib/request/apis/bilibili_danmaku.dart:1-8, 40-58`）：

```dart
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:archive/archive.dart';
import 'package:dio/dio.dart';
import 'package:dio/io.dart';
...
        headers: <String, dynamic>{
          'user-agent': _ua,
          'referer': 'https://www.bilibili.com/',
          'accept-language': 'zh-CN,zh;q=0.9',
          'accept-encoding': 'identity',
          'cookie': 'buvid3=$_buvid3',
        },
...
    dio.httpClientAdapter = IOHttpClientAdapter(
      createHttpClient: () {
        final client = HttpClient();
        client.autoUncompress = false;
        return client;
      },
    );
```

`lib/request/apis/bilibili_danmaku.dart:121-130, 288-299`：

```dart
  List<int> _maybeGunzip(List<int> bytes) {
    if (bytes.length >= 2 && bytes[0] == 0x1f && bytes[1] == 0x8b) {
      try {
        return GZipDecoder().decodeBytes(bytes);
      } catch (_) {
        return bytes;
      }
    }
    return bytes;
  }
  ...
  List<int> _inflate(List<int> data) {
    if (data.isEmpty) return <int>[];
    try {
      return ZLibDecoder().decodeBytes(data, raw: true);
    } catch (_) {
      try {
        return ZLibDecoder().decodeBytes(data);
      } catch (_) {
        return <int>[];
      }
    }
  }
```

判定：**确认 iOS 同样可用，无需改动**。`dart:io` 在 iOS 上完整实现，`HttpClient` 及其实例属性 `autoUncompress` 与平台无关（iOS 底层走 NSURLSession / BoringSSL），置 `false` 让 B 站 `Content-Encoding` 不被 dart:io 提前拒绝的行为在 iOS 一致生效；`IOHttpClientAdapter` 是 dio 5.x 在非 web 平台的通用适配器（`request/core/network_config.dart:41-55` 全工程同样这么用）；`accept-encoding: identity` 只是 HTTP 请求头；`GZipDecoder` / `ZLibDecoder` 来自 `package:archive 4.0.9`，纯 Dart 编解码、不依赖平台能力；两次 `decodeBytes` 都有 `try/catch` 回退。全文件无 `Platform.isAndroid` 分支，Android 与 iOS 走同一路径。

**后 = 原样。**

---

## 3. 无需改动清单

判定口径：`iOS 上是否有对应分支` / `是否抛未实现异常` / `是否导致空路径或权限崩溃`。以下逐处均为 **无需改动**。

### 3.1 启动与存储

| 文件:行号 | 代码/调用 | 判定 |
|---|---|---|
| `lib/main.dart:34` | `if (Platform.isAndroid \|\| Platform.isIOS)` | iOS 显式进入系统栏分支 |
| `lib/main.dart:33` | `MediaKit.ensureInitialized()` | 播放器跨平台初始化 |
| `lib/main.dart:35-40` | `setEnabledSystemUIMode` / `setSystemUIOverlayStyle` | iOS 引擎忽略 Android-only 字段，不抛异常（候选 2、4） |
| `lib/main.dart:43-45` | `if (Platform.isAndroid) WebViewFeatureService.initialize()` | iOS 跳过 Android-only 特性探测 |
| `lib/main.dart:48-49` | `getApplicationSupportDirectory()` + `Hive.initFlutter` | iOS 目录有效可写（候选 1） |
| `lib/main.dart:47-75` | `try/catch` + `StorageErrorPage` | 最坏降级路径 iOS 同样有效 |
| `lib/main.dart:76` | `DownloadDirectoryService().restoreAccess()` | iOS `customDirectory` 为空 → `download_directory_service.dart:47` 直接 return |
| `lib/main.dart:78-104` | `isDesktop()` / `Platform.isWindows` 桌面窗口分支 | iOS 全部跳过 |
| `lib/services/storage/storage.dart:148` | `_hivePath = getApplicationSupportDirectory()/hive` | iOS 有效 |
| `lib/services/storage/storage.dart:162-164` | `if (Platform.isIOS) rebaseIosDownloadPaths(downloads)` | **已有 iOS 专属分支** |
| `lib/services/storage/storage.dart:217` | `backupBox` 用 `getApplicationSupportDirectory()` | iOS 有效 |
| `lib/services/download/download_path_migration.dart:11-68` | `rebaseIosDownloadPaths` | iOS 容器 UUID 变化后的路径重定位 |
| `lib/utils/file_system.dart:6-9` | 默认下载目录 | iOS 有效 |
| `lib/services/logging/logger.dart:103, 222` | 日志目录 | iOS 有效 |
| `lib/pages/logs/logs_page.dart:127` | `getApplicationSupportDirectory()` | iOS 有效 |
| `lib/pages/error/storage_error_page.dart:21` | `getApplicationSupportDirectory()` | iOS 有效 |
| `lib/services/shaders/shader_asset_service.dart:14-21` | 首启 Shader 拷贝 | iOS 有效，`Directory.create(recursive: true)` |
| `lib/plugins/plugins_controller.dart:104-128` | 规则目录 + `rootBundle.loadString('assets/preset/plugins.json')` | 首启预置规则，纯 asset，iOS 有效 |
| `lib/utils/media.dart:39-40` | `getTemporaryDirectory()` | iOS 有效 |
| `lib/utils/media.dart:47-50` | `buildShadersAbsolutePath` 非 Windows 用 `:` 分隔 | iOS 正确 |
| `lib/services/storage/image_cache_service.dart:10` | `getTemporaryDirectory()` | iOS 有效 |
| `lib/services/sync/webdav.dart:47,146`、`lib/services/sync/history_sync_service.dart:20,260,278` | `getApplicationSupportDirectory()` + `Platform.pathSeparator` | iOS 有效 |
| `lib/services/update/auto_updater.dart:413` | `getTemporaryDirectory()` | iOS 有效 |

### 3.2 WebView 与 UA

| 文件:行号 | 代码/调用 | 判定 |
|---|---|---|
| `lib/webview/video/video_webview_controller.dart:98-111` | Windows/Linux/`Platform.isMacOS \|\| Platform.isIOS`/Android 四分支 | **iOS 明确走 `VideoWebviewAppleImpl()`** |
| `lib/webview/video/impl/video_webview_apple_impl.dart:16-37` | `PlatformHeadlessInAppWebView` + `userAgent: getRandomUA()` | WKWebView 系实现，iOS 支持；UA 注入生效 |
| `lib/webview/video/impl/video_webview_impl.dart:27`、`..._android_impl.dart:24` | `getRandomUA()` | 其它平台分支，iOS 不进入 |
| `lib/webview/captcha/captcha_webview_controller.dart:95-98` | Windows/Linux 分支 + `inappwebview_impl.dart:20` | iOS 走 `captcha_webview_inappwebview_impl` |
| `lib/services/platform/webview_feature_service.dart:11-14` | `if (Platform.isAndroid)` | iOS 不初始化，`isDocumentStartScriptSupported` 保持 false；工厂在 iOS 分支已提前返回 |
| `lib/utils/http_headers.dart:8` | `getRandomUA()` | 纯随机取 UA，跨平台 |
| `lib/plugins/plugins.dart:265`、`lib/pages/video/video_controller.dart:634-636` | 规则/播放器 `user-agent` 头 | 纯 HTTP 头 |

### 3.3 系统栏、显示、更新

| 文件:行号 | 代码/调用 | 判定 |
|---|---|---|
| `lib/services/platform/display_mode_service.dart:25` | `setPreferredOrientations` | iOS 原生支持旋转 |
| `lib/services/platform/display_mode_service.dart:62-71` | Android channel / **iOS `setEnabledSystemUIMode`** 分支 | 已有 iOS 分支 |
| `lib/services/platform/display_mode_service.dart:79-86` | `_attempt` try/catch | 二次异常兜底 |
| `lib/bean/appbar/sys_app_bar.dart:58` | `centerTitle: Platform.isIOS` | iOS 适配 |
| `lib/bean/appbar/sys_app_bar.dart:73-81` | `systemOverlayStyle` | iOS 忽略 Android-only 字段，不抛异常 |
| `lib/services/update/auto_updater.dart:116-126` | `if (Platform.isIOS) return [InstallationType.ios];` | 更新类型含 iOS |
| `lib/services/update/auto_updater.dart:425-460` | `_installUpdate` 仅 Win/macOS/Android 分支 | iOS 不进入，`OpenFilex.open`/`Process.start` 在 iOS 不可达 |
| `lib/services/update/auto_updater.dart:463-495` | `_revealInFileManager` 桌面分支 | iOS 落 `else` toast，不崩溃 |
| `lib/services/update/auto_updater.dart:502-519` | `_getFileNameFromUrl` 扩展名分支 | iOS 走空扩展名，纯字符串 |
| `lib/services/platform/app_exit.dart:8-13` | `exit(0)` | 仅桌面托盘/窗口关闭/更新安装调用；iOS 的 `menu.dart:114` 用 `SystemNavigator.pop()`（iOS no-op 不抛） |
| `lib/services/platform/tray_service.dart:13-14` | `Platform.environment.containsKey` | iOS 返回空 map，`containsKey` 为 false，不抛 |
| `lib/services/platform/windows_shortcut.dart:9`、`msix_path_provider.dart:14`、`platform_environment_service.dart:12,24`、`player_menu_service.dart:12,23` | 各 `if (!Platform.isX) return` | iOS 全部跳过 |
| `lib/services/deep_links/app_deep_links.dart:56` | `if (Platform.isMacOS)` | iOS 跳过 macOS 分支 |

### 3.4 播放器、网络、下载

| 文件:行号 | 代码/调用 | 判定 |
|---|---|---|
| `lib/services/player/audio_controller.dart:74-82` | `if (Platform.isAndroid \|\| Platform.isIOS)` becomingNoisy | **已有 iOS 分支**；`AudioSession` iOS 支持 |
| `lib/services/player/external_playback_launcher.dart:18-40` | Android/Windows、**macOS \|\| iOS**、Linux 分支 | iOS 走 `launchUrlWithReferer` |
| `lib/services/download/background_download_service.dart:28-31, 60-80` | `isSupported => Platform.isAndroid` + 全方法 gate | iOS 完全跳过前台服务/通知权限 |
| `lib/services/download/download_manager.dart:215-227` | `_storageChannel` + `on MissingPluginException` | **iOS 上 Android-only channel 抛异常已被显式兜底** |
| `lib/services/download/download_directory_service.dart:35-36` | `supportsCustomDirectory = Android\|macOS\|Windows` | iOS 走默认目录 |
| `lib/services/download/download_directory_service.dart:110-133` | `_pickDirectory` Android channel 分支 | iOS 不可达（`selectDirectory` 先抛不支持） |
| `lib/services/download/download_directory_service.dart:45-47, 136-148` | macOS `SecureBookmarks` 分支 | iOS 不进入 |
| `lib/services/network/metered_network_service.dart:15-16` | `defaultTargetPlatform == android \|\| iOS` | 计量网络含 iOS |
| `lib/request/core/network_config.dart:41-55` | `HttpClient()` / `findProxy` / `IOHttpClientAdapter` | dart:io iOS 完整可用 |
| `lib/services/player/syncplay_client.dart:285, 737` | `RawSocket.connect` / `RawSecureSocket.secure` | dart:io socket 在 iOS 支持 |
| `lib/services/player/pip_utils.dart:21,37,62,86,101,144` | `if (!Platform.isAndroid)` | iOS 跳过 Android PIP |
| `lib/pages/player/player_item.dart:182,198,212,280,326,344,858,1275,1368,1519` | 各 `Platform.isAndroid` gate | iOS 跳过 Android 专属逻辑（超分、PIP、亮度等） |
| `lib/pages/player/controller/player_playback_controller.dart:243,335,380` | `Platform.isAndroid` gate | iOS 跳过 |
| `lib/pages/settings/player_settings.dart:112,270,281,344` | `if (Platform.isAndroid)` | iOS 隐藏 Android 专属设置 |
| `lib/pages/settings/theme_settings_page.dart:187` | `enabled: !Platform.isIOS` | **iOS 显式禁用 Android 动态取色** |
| `lib/utils/constants.dart:29-38` | `TargetPlatform.iOS: CupertinoPageTransitionsBuilder()` | iOS 转场已配置 |
| `lib/pages/collect/collect_library_view.dart:153` | `platform == TargetPlatform.android \|\| TargetPlatform.iOS` | 移动端判定含 iOS |
| `lib/utils/device.dart:6,27` | `isDesktop()` | iOS 返回 false，桌面分支跳过 |
| `lib/pages/onboarding/onboarding_page.dart:48` | `if (Platform.isAndroid) _OnboardingStep.updates` | iOS 不追加 Android 更新步骤 |
| `lib/pages/info/info_page.dart:333`、`lib/bean/widget/embedded_native_control_area.dart:19` | `Platform.isMacOS` 偏移 | iOS 取 0 |

### 3.5 本轮新增/改动（全部纯跨平台）

| 文件:行号 | 代码/调用 | 判定 |
|---|---|---|
| `lib/pages/popular/cinematic_home.dart` 全文 | Hero + 蓝框搜索 + 6 Tab + 热播榜 + 网格 | 纯 Flutter widget，无 `dart:io`、无 `Platform.`、无平台物理（候选 5） |
| `lib/utils/app_theme.dart` 全文 | `buildAppTheme` / `kBrandThemeColor = #0083FF` | 纯 `ThemeData`，无平台 API |
| `lib/app_widget.dart:54,145` | `if (!Platform.isAndroid) return;` / `if (!Platform.isWindows) return;` | iOS 跳过 |
| `lib/app_widget.dart:98-129, 127` | `ThemeMode.light` / `setDynamic(false)` / `buildAppTheme` | 纯 Dart 主题锁定 |
| `lib/app_widget.dart:244-289` | `DynamicColorBuilder` + `MaterialApp.router` | iOS 动态取色恒为 null，走 `themeProvider.light`，不抛 |
| `lib/pages/menu/menu.dart:12-26` | `ShaderMask` + `BlendMode.srcIn` | 纯 Skia/Impeller 渲染，iOS 支持 |
| `lib/pages/menu/menu.dart:114` | `SystemNavigator.pop()` | iOS no-op，不抛异常 |
| `lib/pages/menu/menu.dart:128-135` | `OrientationBuilder` 竖/横导航 | 纯 widget |
| `lib/request/clients/danmaku_client.dart` 全文 | Dio 请求 + 重试 + `BilibiliDanmakuFallback` 回退 | 纯 Dio，无平台分支 |
| `lib/request/apis/bilibili_danmaku.dart` 全文 | `HttpClient` / `autoUncompress=false` / `IOHttpClientAdapter` / `ZLibDecoder` / `GZipDecoder` / `accept-encoding: identity` | iOS 全部可用（候选 6） |
| `lib/pages/init_page.dart:80-81` | `onboardingCompleted = true` | 首启预置，纯 Hive 设置 |
| `lib/pages/info/source_sheet*.dart`、`source_alias_dialog.dart`、`source_captcha_flow.dart` | 来源名显示层「线路N」 | 纯字符串/UI |

### 3.6 文件选择/保存/分享

| 文件:行号 | 代码/调用 | 判定 |
|---|---|---|
| `lib/pages/info/info_actions_menu.dart:75-96` | 桌面 `FilePicker.saveFile` / 移动 `SaverGallery.saveImage` | iOS 走相册分支，`try/catch` 兜底 |
| `lib/pages/player/player_item.dart:788-799` | `SaverGallery.saveImage` | iOS 支持，`try/catch` 兜底 |
| `lib/services/player/screenshot_export_service.dart:10-13` | `FilePicker.platform.getDirectoryPath` | iOS `UIDocumentPicker` 支持 |
| `lib/pages/plugin_editor/plugin_view_page.dart:104-111` | `pickFiles(withData: true)` | 优先取 bytes，规避 iOS 安全范围路径 |
| `lib/services/download/download_directory_service.dart:111-114` | `getDirectoryPath` (非 Android) | iOS 不可达（自定义目录已禁用） |
| `lib/pages/search/image_search_page.dart:138` | `ImagePicker.pickImage(source: gallery)` | iOS 相册支持 |
| `lib/services/update/auto_updater.dart:451` | `OpenFilex.open` | 仅 `Platform.isAndroid` 分支 |

### 3.7 全库禁止项（0 命中，即无 iOS 崩溃面）

`getExternalStorageDirectory(` / `AndroidIntent` / `permission_handler` / `SharedPreferences` / 裸 `Hive.init(` / `UnimplementedError(` / `Platform.environment['` —— 全部 0 处。

---

## 4. iOS 上功能链路走哪条路径

### 4.1 搜索

```
用户点击首页蓝框（lib/pages/popular/cinematic_home.dart:237 context.pushNamed('/search/')）
  → lib/pages/search/search_page.dart / search_controller.dart
  → lib/request/core/dio_factory.dart（Dio + IOHttpClientAdapter，dart:io iOS 可用）
  → lib/services/plugin/plugin_search_service.dart / rule_engine.dart
  → 规则请求头 user-agent 来自 lib/utils/http_headers.dart:8 getRandomUA()
  → 需要验证码时：lib/webview/captcha/captcha_webview_controller.dart
       iOS 走 captcha_webview_inappwebview_impl.dart（WKWebView，UA=getRandomUA()）
```

结果回填 `PopularController` / `SearchController`，本轮新增的 `CinematicHome` 用 `Observer` 直接观察同一个 controller（`cinematic_home.dart:52-53, 65-104`），无平台分支。

### 4.2 播放

```
lib/pages/video/video_page.dart → video_controller.dart（线路解析、user-agent 头 :634-636）
  → 视频源解析需要 WebView 时：video_webview_controller.dart:104
       Platform.isMacOS || Platform.isIOS → VideoWebviewAppleImpl()
       （PlatformHeadlessInAppWebView / WKWebView，UA=getRandomUA()）
  → 播放器：MediaKit.ensureInitialized()（main.dart:33）
       + lib/pages/player/player_item.dart（Platform.isAndroid 专属逻辑在 iOS 全部跳过）
       + lib/pages/player/controller/player_playback_controller.dart（media_kit / media_kit_video）
  → 全屏/横竖屏：display_mode_service.dart:25 setPreferredOrientations（iOS 原生支持）
  → 系统栏：display_mode_service.dart:65 iOS 分支 + _attempt try/catch
  → 音频会话：audio_controller.dart:74 Platform.isAndroid || Platform.isIOS 分支
  → 外部播放：external_playback_launcher.dart:29 macOS || iOS → launchUrlWithReferer
  → 系统栏样式：main.dart:34-41（iOS 忽略 Android-only 字段）
```

### 4.3 弹幕（本轮新增透明回退）

```
播放器弹幕请求 → lib/request/clients/danmaku_client.dart:36
  → DioFactory.apiDio.get（第 1 次）
  → 失败重试（:48 第 2 次）
  → 再失败（:58-67）→ BilibiliDanmakuFallback.instance.handle(uri, queryParameters)
       lib/request/apis/bilibili_danmaku.dart
         - headers: accept-encoding: identity（:44）
         - IOHttpClientAdapter + HttpClient.autoUncompress = false（:52-57）iOS 同样可用
         - _json / _raw → _maybeGunzip → GZipDecoder（:124）纯 Dart
         - 弹幕 XML → _inflate → ZLibDecoder(raw: true)（:291）纯 Dart
         - 输出 dandanplay v2 兼容结构（_episodeResponse / _searchResponse / _commentResponse）
  → 上游播放器 / 搜索 / 缓存链不变
```

`danmaku_client.dart` 与 `bilibili_danmaku.dart` 全程无 `Platform.` 分支，Android 与 iOS 走同一路径。

### 4.4 规则预置

```
main() (lib/main.dart:29-49)
  → Hive.initFlutter(hivePath) + GStorage.init()
  → lib/pages/init_page.dart:59-89 _initializeApp()
  → _pluginInit()（:271-274）→ pluginsController.init()
       lib/plugins/plugins_controller.dart:103-136
         - getApplicationSupportDirectory()/plugins/v2（iOS 有效，create recursive）
         - 文件不存在 → rootBundle.loadString('assets/preset/plugins.json')
         - 写入 plugins.json，Plugin.fromJson 装入 pluginList
  → :80-81 GStorage.putSetting(onboardingCompleted, true)（跳过引导）
  → :88 context.navigate(defaultStartupPage)
```

预置规则来自 `rootBundle` asset 与 iOS 沙盒目录，无 Android 专属路径、无权限请求。

### 4.5 主题

```
main.dart:107-118 ModularApp → AppWidget
  → lib/app_widget.dart:92-125 _applyStoredThemeSettings
       - setThemeMode(ThemeMode.light)（:98, :127）
       - setDynamic(false)（:99）→ iOS 动态取色恒关闭，theme_settings_page.dart:187 亦 enabled: !Platform.isIOS
       - 纠正 Hive 旧值 → putSetting(themeColor/themeMode/useDynamicColor/oledEnhance)
       - setTheme(buildAppTheme(...))（:116-124）
  → lib/utils/app_theme.dart:12-141 buildAppTheme（唯一入口，纯 ThemeData / ColorScheme）
  → lib/app_widget.dart:248-286 DynamicColorBuilder + MaterialApp.router
       iOS 上 theme/darkTheme 恒为 null → useDynamicColor=false → 直接用 themeProvider.light
  → pageTransitionsTheme2024（lib/utils/constants.dart:31 iOS → CupertinoPageTransitionsBuilder）
  → lib/pages/menu/menu.dart:12-25 ShaderMask 渐变选中图标（纯 Skia）
```

### 4.6 首页

```
lib/pages/popular/popular_controller.dart（数据层，本轮未改）
  → lib/pages/popular/cinematic_home.dart
       - CustomScrollView + 外部 ScrollController（:61-63）
       - Hero + 蓝框搜索（:112-268，context.pushNamed('/search/')）
       - 6 Tab 水平 ListView.separated（:277-318，默认物理，iOS 自动 Bouncing）
       - 热播榜 / 近期更新 / 全量 SliverGrid（:347-485，LayoutBreakpoint 响应式）
  → lib/bean/card/bangumi_card.dart / network_img_layer.dart
```

无 `dart:io`、无 `Platform.`、无 `FixedExtentScrollController`、无硬编码 `physics:`。

### 4.7 下载 / 截图 / 分享（附加链路）

- 下载：iOS `supportsCustomDirectory = false`（`download_directory_service.dart:35-36`）→ `getDefaultDownloadDirectory()` = `getApplicationSupportDirectory()/downloads`（`utils/file_system.dart:6-9`）→ 每次启动 `rebaseIosDownloadPaths`（`storage.dart:162-164`）重定位 Hive 绝对路径 → 后台前台服务 `isSupported => Platform.isAndroid` 全跳过 → 存储容量查询 `MissingPluginException` 已兜底（`download_manager.dart:222`）。
- 截图/封面保存：移动端走 `SaverGallery.saveImage`（`info_actions_menu.dart:88`、`player_item.dart:788`）；导出到目录走 `FilePicker.platform.getDirectoryPath`（`screenshot_export_service.dart:10`）；均带 `try/catch` 或 `result.isSuccess` 判定。
- 规则导入：`FilePicker.pickFiles(withData: true)`（`plugin_view_page.dart:104-111`）优先用字节。
- 自动更新：iOS 返回 `InstallationType.ios`（`auto_updater.dart:124`），`_installUpdate` 无 iOS 分支即不执行安装动作；更新入口本轮已按既定改动隐藏。

---

## 5. 如何验证

### 5.1 幂等脚本（本轮交付）

脚本：`C:/Users/Administrator/WorkBuddy/2026-12-03-18-34-12/github_anime/ios_dart_patch.py`

```
python ios_dart_patch.py verify      # 73/73 PASS，退出码 0
python ios_dart_patch.py apply       # no-op，0 patches，不修改 lib/，不创建备份
python ios_dart_patch.py rollback    # no-op，0 files restored
python ios_dart_patch.py status      # 415 文件 / 无需改动 73 / 必须改动 0 / 补丁 0
```

- `verify` 用文本断言覆盖第 2、3 节的每一处结论：57 条存在性断言（iOS 分支、路径 API、本轮新增文件、弹幕回退、文件保存路径）+ 16 条禁止性断言（`getExternalStorageDirectory` / `AndroidIntent` / `permission_handler` / `SharedPreferences` / 裸 `Hive.init(` / 首页 `FixedExtentScrollController` / `physics:` / `dart:io` 等）。
- 因为必须改动 0 处，`apply` / `rollback` 为 no-op；脚本仍保留 `rollback` 的通用恢复逻辑（若将来出现 `.pre-dartios.bak` 会按原路径还原并删除备份），重复执行结果一致。
- 可用环境变量 `KAZUMI_PROJ` 覆盖工程根目录。

### 5.2 静态分析

```
cd D:/kazumi_toolchain/proj
D:/kazumi_toolchain/flutter/bin/dart.bat analyze lib
```

期望：0 error。当前 1 warning（`my_space_view.dart:366` 未引用私有类，本轮隐藏设置入口遗留）+ 189 info（deprecation/lint），均与 iOS 无关。

### 5.3 源码级核对

按第 3 节清单逐文件核对 `文件:行号`；重点确认：

1. `webview/video/video_webview_controller.dart:104` 的 iOS 分支存在且先于 Android 分支判断。
2. `services/storage/storage.dart:162` 的 `Platform.isIOS` 与 `download_path_migration.dart:11` 的实现成对存在。
3. `request/apis/bilibili_danmaku.dart` 全文件无 `Platform.` 分支、`autoUncompress = false` 与 `ZLibDecoder` 保持原样。
4. `pages/popular/cinematic_home.dart` 全文件无 `dart:io` / `physics:` / `FixedExtentScrollController`。
5. `lib/` 下不出现 `*.pre-dartios.bak`（无补丁即无备份）。

### 5.4 iOS 工程侧接线（由并行子代理负责，本轮未触碰）

`ios/` 目录、`pubspec.yaml`、`pbxproj`、`Info.plist` 的改动不在本子代理范围。与 Dart 层直接相关的工程侧接线点，供对齐核对：

- `Info.plist` 的相册写入描述（`SaverGallery.saveImage` 在 iOS 被调用）、文件访问描述（`FilePicker` / `UIDocumentPicker`）。
- `Runner` 的 `UIFileSharingEnabled` / `LSSupportsOpeningDocumentsInPlace` 若需让 `getApplicationDocumentsDirectory` 内容出现在「文件」App。
- `media_kit` / `media_kit_video`（`pubspec.yaml` 里为 `path: ./media_kit` 本地覆盖）的 iOS 后端。
- `flutter_inappwebview` iOS 实现、`AudioSession` / `audio_service` 的 iOS 后台模式、`WKWebView` 的 ATS 例外（规则站 HTTP 源）。

Dart 层对上述所有调用均已具备分支、gate 或 `try/catch`，不会因平台缺失抛未实现异常；工程侧只需提供对应插件的 iOS 实现与权限声明即可贯通。

---

## 6. 交付物

| 文件 | 说明 |
|---|---|
| `github_anime/ios_dart_patch.py` | 幂等脚本 `apply` / `rollback` / `verify` / `status`；no-op，`verify` 73/73 PASS |
| `github_anime/动漫共和国-iOS适配说明.md` | 本文档 |

`lib/` 下无任何改动、无新增 `.pre-dartios.bak` 备份（必须改动 0 处）。
