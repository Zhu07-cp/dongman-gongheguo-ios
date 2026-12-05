# 动漫共和国 iOS .ipa 构建说明

## 0. 基准参数

| 项 | 值 |
| --- | --- |
| 品牌显示名 | 动漫共和国 |
| Bundle ID | com.dongman.gongheguo |
| 版本 / build | 2.4.7 / 20407 |
| 最低系统 | iOS 15.0 |
| 设备家族 | iPhone + iPad (TARGETED_DEVICE_FAMILY = 1,2) |
| Flutter / Dart | 3.50.1 / 3.14.0 |
| 工程路径 (本机) | D:/kazumi_toolchain/proj |
| 交付目录 | C:/Users/Administrator/WorkBuddy/2026-12-03-18-34-12/github_anime |
| Xcode 工程 | ios/Runner.xcworkspace, scheme Runner |
| 产物目录 | OUT_DIR, 默认 $PWD/ipa_out |

pubspec.yaml 中 `version: 2.4.7+20407`，`flutter:` 段声明 `assets/preset/`、`assets/skin/home_light.png`、`assets/skin/home_dark.png`、`assets/skin/splash_bottom.png`。

---

## 1. 工程改动（ios/ 与 lib/ 由并行子代理落地）

| 脚本 | 目标文件 | 产物内容 |
| --- | --- | --- |
| ios_plist_patch.py | ios/Runner/Info.plist | CFBundleDisplayName=动漫共和国；CFBundleIdentifier=com.dongman.gongheguo；MinimumOSVersion=15.0；CFBundleShortVersionString=2.4.7；CFBundleVersion=20407；ITSAppUsesNonExemptEncryption=false；NSAppTransportSecurity.NSAllowsArbitraryLoads=true；LSRequiresIPhoneOS=true；UIBackgroundModes=audio；CFBundleURLTypes 保留 |
| ios_project_patch.py | ios/Runner.xcodeproj/project.pbxproj | PRODUCT_BUNDLE_IDENTIFIER=com.dongman.gongheguo；IPHONEOS_DEPLOYMENT_TARGET=15.0；TARGETED_DEVICE_FAMILY=1,2；DEVELOPMENT_TEAM 占位；CODE_SIGN_STYLE=Automatic；ENABLE_BITCODE=NO |
| ios_icon_gen.py | ios/Runner/Assets.xcassets/AppIcon.appiconset/ | 全套 iPhone / iPad 尺寸 PNG 与 Contents.json，含 Icon-App-1024x1024@1x.png；原图标备份在交付目录 ios_icon_backup/ |
| ios_dart_patch.py | lib/ 与 assets/preset/ | 品牌文案「热播榜」「动漫共和国」「搜索你感兴趣的内容」；assets/preset/plugins.json 共 11 条规则；assets/preset/rules_manifest.json 中 rule_count=11；3 张皮肤资源 assets/skin/home_light.png、home_dark.png、splash_bottom.png |

构建后 Xcode 会把 Info.plist 中的 `$(PRODUCT_BUNDLE_IDENTIFIER)`、`$(FLUTTER_BUILD_NAME)`、`$(FLUTTER_BUILD_NUMBER)` 替换为上表中的实际值，verify_ipa.py 校验的就是替换后的结果。

---

## 2. 交付文件清单

| 文件 | 职责 |
| --- | --- |
| build_ipa.sh | macOS 主产线脚本，流程 A / B / C，前置检查、产物收集、哈希、调用 verify_ipa.py |
| ExportOptions.plist | development 导出配置 |
| ExportOptions-adhoc.plist | ad-hoc 导出配置 |
| ExportOptions-appstore.plist | app-store 导出配置 |
| ExportOptions-enterprise.plist | enterprise 导出配置 |
| make_unsigned_ipa.py | 流程 C 的跨平台实现，把 .app 组装成 Payload/<name>.app 的未签名 IPA，含 zip 完整性自检 |
| verify_ipa.py | 校验 .ipa 结构、Info.plist、AppIcon、flutter_assets、AOT 中文串、codesign；逐条 PASS/FAIL |
| build_ipa_windows_probe.py | 探测本机 iOS 构建条件，输出 ios_build_probe.json |
| ios_build_probe.json | build_ipa_windows_probe.py 的结构化探测结果 |
| 动漫共和国-iOS构建说明.md | 本文档 |

四套 ExportOptions 的键一致：method、teamID、bundleID、signingStyle=automatic、signingCertificate、provisioningProfiles、stripSwiftSymbols、uploadBitcode、uploadSymbols、compileBitcode、destination=export、thinning=&lt;none&gt;。

---

## 3. 需替换的占位符清单

| 占位符 | 出现位置 | 默认 / 取值 | 替换方式 |
| --- | --- | --- | --- |
| TEAM_ID | 四套 ExportOptions.plist 的 teamID；provisioningProfiles 同名替换点 | 无默认 | `TEAM_ID=XXXXXXXXXX ./build_ipa.sh A` |
| PROFILE_NAME | 四套 ExportOptions.plist 的 provisioningProfiles 值 | 无默认 | `PROFILE_NAME="iOS Team Provisioning Profile: com.dongman.gongheguo" ./build_ipa.sh A` |
| BUNDLE_ID / com.dongman.gongheguo | 四套 plist 的 bundleID 与 provisioningProfiles 的 key；build_ipa.sh 的 BUNDLE_ID | com.dongman.gongheguo | `BUNDLE_ID=com.dongman.gongheguo`（plist 中字面量由 render_export_options 统一替换） |
| OUT_DIR | build_ipa.sh | $PWD/ipa_out | `OUT_DIR=/Users/me/ipa_out ./build_ipa.sh A` |
| 签名证书 signingCertificate | ExportOptions.plist = Apple Development；其余三套 = Apple Distribution | Apple Development / Apple Distribution | 直接编辑对应 plist 的 signingCertificate 值，或改用 EXPORT_OPTIONS 指向自定义 plist |

附加可覆盖变量：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| EXPORT_METHOD | development | development / ad-hoc / app-store / enterprise，决定选用哪套 plist |
| SCHEME | Runner | xcodebuild -scheme |
| WORKSPACE | Runner.xcworkspace | xcodebuild -workspace ios/<WORKSPACE> |
| PROJECT_DIR | $PWD | Flutter 工程根，脚本检查其中 pubspec.yaml |
| VERSION | 2.4.7 | 产物名中的版本段 |
| BUILD_NUMBER | 20407 | 产物名中的 build 段 |
| EXPORT_OPTIONS | 空 | 显式指定 plist 路径，覆盖 EXPORT_METHOD 的自动选择 |
| PYTHON_BIN | python3 | 渲染 plist、组装 IPA、校验所用解释器 |

build_ipa.sh 的 render_export_options 会把 plist 中的 `TEAM_ID`、`PROFILE_NAME`、`com.dongman.gongheguo` 三个字面量替换为运行时值，渲染结果写到 `OUT_DIR/ExportOptions.rendered.plist`；未设置的变量保留原占位符字面量。

流程 C 不读取 ExportOptions，也不需要 TEAM_ID / PROFILE_NAME / 签名证书。

---

## 4. 三种产线

### 4.1 流程 A：flutter build ipa（推荐，一条命令）

适用场景：自动签名，直接产出可安装 / 可分发的签名 IPA。

```bash
cd /path/to/proj
export TEAM_ID=XXXXXXXXXX
export PROFILE_NAME="iOS Team Provisioning Profile: com.dongman.gongheguo"
export BUNDLE_ID=com.dongman.gongheguo
export EXPORT_METHOD=development
export OUT_DIR=$PWD/ipa_out
chmod +x /path/to/github_anime/build_ipa.sh
/path/to/github_anime/build_ipa.sh A
```

脚本内部顺序：

```bash
flutter clean
flutter pub get
cd ios && pod install --repo-update && cd ..
flutter build ipa --release --export-options-plist="$OUT_DIR/ExportOptions.rendered.plist"
```

产物源路径 `build/ios/ipa/*.ipa`，收集到 `OUT_DIR/动漫共和国-2.4.7-20407-development.ipa`。

切换到其它导出方式：

```bash
EXPORT_METHOD=ad-hoc     /path/to/github_anime/build_ipa.sh A
EXPORT_METHOD=app-store  /path/to/github_anime/build_ipa.sh A
EXPORT_METHOD=enterprise /path/to/github_anime/build_ipa.sh A
```

### 4.2 流程 B：手动归档 + exportArchive（自定义签名）

适用场景：需要保留 .xcarchive、需要指定签名证书与描述文件、需要在归档阶段注入自定义 build settings。

```bash
cd /path/to/proj
export TEAM_ID=XXXXXXXXXX
export PROFILE_NAME="com.dongman.gongheguo AdHoc"
export EXPORT_METHOD=ad-hoc
export OUT_DIR=$PWD/ipa_out
/path/to/github_anime/build_ipa.sh B
```

脚本内部顺序：

```bash
flutter build ios --release --no-codesign
xcodebuild -workspace ios/Runner.xcworkspace -scheme Runner -configuration Release \
  -archivePath build/Runner.xcarchive -destination 'generic/platform=iOS' archive
xcodebuild -exportArchive -archivePath build/Runner.xcarchive \
  -exportPath "$OUT_DIR" -exportOptionsPlist "$OUT_DIR/ExportOptions.rendered.plist"
```

归档产物 `build/Runner.xcarchive`，导出产物 `OUT_DIR/Runner.ipa`，收集并重命名为 `OUT_DIR/动漫共和国-2.4.7-20407-ad-hoc.ipa`。

### 4.3 流程 C：免签名 sideload

适用场景：AltStore / Sideloadly / TrollStore 安装，签名由安装工具在设备侧完成。

```bash
cd /path/to/proj
export OUT_DIR=$PWD/ipa_out
/path/to/github_anime/build_ipa.sh C
```

脚本内部顺序：

```bash
flutter build ios --release --no-codesign
python3 /path/to/github_anime/make_unsigned_ipa.py \
  --app build/ios/iphoneos/Runner.app \
  --out "$OUT_DIR/动漫共和国-unsigned.ipa" \
  --name Runner.app
```

等价于在 macOS 上直接执行：

```bash
mkdir -p "$OUT_DIR/stage/Payload"
cp -a build/ios/iphoneos/Runner.app "$OUT_DIR/stage/Payload/Runner.app"
( cd "$OUT_DIR/stage" && zip -qry "$OUT_DIR/动漫共和国-unsigned.ipa" Payload )
```

make_unsigned_ipa.py 只组装 IPA 容器：创建 `Payload/Runner.app/` 结构，写入 Info.plist、Frameworks、flutter_assets，保留 Unix 可执行位与符号链接，并执行 zip testzip 自检。它不编译代码、不签名。Payload 内的 iOS arm64 二进制仍由 macOS 上的 Xcode 编译产出，即 `flutter build ios --release --no-codesign` 生成的 `build/ios/iphoneos/Runner.app`。Windows 上可用该脚本组装一个已存在的 .app 目录，也可以单独跑 `--selftest` 验证容器逻辑。

Windows 侧单独调用：

```bat
python make_unsigned_ipa.py --app D:\path\Runner.app --out 动漫共和国-unsigned.ipa --name Runner.app
python make_unsigned_ipa.py --selftest
```

### 4.4 三种产线对照

| 流程 | 入口命令 | 签名 | 中间产物 | 目标工具 |
| --- | --- | --- | --- | --- |
| A | `./build_ipa.sh A` | Xcode 自动签名 | build/ios/ipa/*.ipa | 直接安装 / 分发 |
| B | `./build_ipa.sh B` | exportArchive 指定 | build/Runner.xcarchive | 自定义签名 / 需保留归档 |
| C | `./build_ipa.sh C` | 无 | build/ios/iphoneos/Runner.app | AltStore / Sideloadly / TrollStore |

### 4.5 流程 D：云端 macOS runner（Windows 侧直接取 .ipa）

归档内 `.github/workflows/build_ipa.yml` 用 `macos-15` runner 编译 iOS arm64 二进制。把完整工程推到仓库后，在 Actions 里手动 `Run workflow`：

- `flow = C`：不需要任何 secrets，`flutter build ios --release --no-codesign` 后由 `ipa_tools/make_unsigned_ipa.py` 组装 `Payload/Runner.app` 未签名 IPA，产物可从 `Upload IPA artifact` 下载。
- `flow = A`：签名导出，需 6 个 repository secrets —— `TEAM_ID`、`PROFILE_NAME`、`BUILD_CERTIFICATE_BASE64`、`P12_PASSWORD`、`PROVISIONING_PROFILE_BASE64`、`KEYCHAIN_PASSWORD`。workflow 会建临时 keychain、导入 p12 与 mobileprovision，再调 `ipa_tools/build_ipa.sh A`。
- `export_method`：`development` / `ad-hoc` / `app-store` / `enterprise`，仅流程 A 生效。
- push 到 `main` 且改动命中 `ios/**`、`lib/**`、`assets/**`、`pubspec.yaml`、`pubspec.lock`、`ipa_tools/**`、workflow 本身时自动按流程 C 构建。
- 每次构建跑 `ipa_tools/verify_ipa.py --ipa <产物>` 逐条断言，并把 `shasum -a 256` 结果写成 `SHA256.txt` 一起上传，artifact 名 `动漫共和国-iOS-<run_number>`，保留 30 天。

runner 上固定装 Flutter `3.50.1`（与 `D:/kazumi_toolchain` 一致）、`pod install --repo-update`、`IPHONEOS_DEPLOYMENT_TARGET = 15.0`、`TARGETED_DEVICE_FAMILY = "1,2"`。

```bash
# 拿到归档后
unzip 动漫共和国-iOS完整工程.zip
cd 动漫共和国-iOS完整工程
git init && git add -A && git commit -m "ios ipa pipeline"
git remote add origin <你的仓库地址>
git push -u origin main
# Actions -> 动漫共和国 iOS IPA -> Run workflow -> flow=C -> 下载 artifact
```

---

## 5. 每步验证命令

前置检查（build_ipa.sh 已内置并打印）：

```bash
command -v xcodebuild
command -v xcrun
command -v pod
command -v flutter
flutter --version
flutter doctor
```

依赖与工程状态：

```bash
cd /path/to/proj
flutter pub get
( cd ios && pod install --repo-update )
ls -l ios/Podfile.lock
plutil -p ios/Runner/Info.plist | grep -E 'CFBundleDisplayName|CFBundleIdentifier|MinimumOSVersion|ITSAppUsesNonExemptEncryption'
plutil -p "$OUT_DIR/ExportOptions.rendered.plist" | grep -E 'method|teamID|bundleID|signingCertificate|provisioningProfiles'
```

构建后：

```bash
ls -lh build/ios/ipa/
ls -lh build/Runner.xcarchive
ls -lh build/ios/iphoneos/Runner.app
ls -lh "$OUT_DIR"
unzip -l "$OUT_DIR/动漫共和国-2.4.7-20407-development.ipa" | head -30
```

校验器：

```bash
python3 /path/to/github_anime/verify_ipa.py --help
python3 /path/to/github_anime/verify_ipa.py
python3 /path/to/github_anime/verify_ipa.py --ipa "$OUT_DIR/动漫共和国-2.4.7-20407-development.ipa"
```

签名信息（macOS）：

```bash
codesign -dv --verbose=4 /path/to/extracted/Payload/Runner.app 2>&1 | head -30
security cms -D -i /path/to/extracted/Payload/Runner.app/embedded.mobileprovision | head -40
```

Windows 探测：

```bat
python build_ipa_windows_probe.py
python build_ipa_windows_probe.py --project D:\kazumi_toolchain\proj --flutter-root D:\kazumi_toolchain\flutter
type ios_build_probe.json
```

---

## 6. 产物命名与哈希校验

命名规则：

```text
流程 A / B : 动漫共和国-<VERSION>-<BUILD_NUMBER>-<EXPORT_METHOD>.ipa
流程 C     : 动漫共和国-unsigned.ipa
哈希文件   : <ipa 文件名>.sha256.txt
渲染配置   : OUT_DIR/ExportOptions.rendered.plist
```

示例：

```text
动漫共和国-2.4.7-20407-development.ipa
动漫共和国-2.4.7-20407-ad-hoc.ipa
动漫共和国-2.4.7-20407-appstore.ipa
动漫共和国-2.4.7-20407-enterprise.ipa
动漫共和国-unsigned.ipa
```

build_ipa.sh 末尾打印 `[PATH]`、`[BYTES]`、`[SHA256]`，并把 `shasum -a 256` 的完整行写入 `<ipa>.sha256.txt`。手工校验：

```bash
shasum -a 256 "$OUT_DIR/动漫共和国-2.4.7-20407-development.ipa"
cat "$OUT_DIR/动漫共和国-2.4.7-20407-development.ipa.sha256.txt"
shasum -a 256 -c "$OUT_DIR/动漫共和国-2.4.7-20407-development.ipa.sha256.txt"
```

Linux 上无 shasum 时脚本自动回退 sha256sum；两者都无时用 python3 hashlib 计算。Windows 侧：

```bat
python -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" 动漫共和国-unsigned.ipa
```

---

## 7. 回滚

### 7.1 各 .bak 还原

并行子代理在改动前写入的备份文件，命名形如 `X.bak`、`X.pre-<tag>.bak`。工程根当前可见：

```text
pubspec.yaml.pre-danmaku.bak
pubspec.yaml.pre-preset.bak
```

ios/ 与 lib/ 下的备份由对应 patch 脚本生成。列出全部备份：

```bash
cd /path/to/proj
find . -path ./build -prune -o -name '*.bak' -print | sort
```

### 7.2 脚本 rollback

各 patch 脚本自带的回滚入口：

```bash
cd /path/to/github_anime
python3 ios_plist_patch.py   --rollback --project /path/to/proj
python3 ios_project_patch.py --rollback --project /path/to/proj
python3 ios_icon_gen.py      --rollback --project /path/to/proj
python3 ios_dart_patch.py    --rollback --project /path/to/proj
```

等价的通用 .bak 还原命令（把 `.bak` 与 `.pre-<tag>.bak` 后缀去掉后覆盖回原路径）：

```bash
cd /path/to/proj
python3 - <<'PY'
import os, re, shutil
for base, dirs, files in os.walk('.'):
    if 'build' in dirs:
        dirs.remove('build')
    for f in files:
        if not f.endswith('.bak'):
            continue
        src = os.path.join(base, f)
        dst = re.sub(r'(\.pre-[^.]+)?\.bak$', '', src)
        shutil.copy2(src, dst)
        print('restored', dst, '<-', src)
PY
```

图标备份目录 `github_anime/ios_icon_backup/` 中还保留原始 AppIcon.appiconset 内容，可直接覆盖回 `ios/Runner/Assets.xcassets/AppIcon.appiconset/`：

```bash
cp -a /path/to/github_anime/ios_icon_backup/. /path/to/proj/ios/Runner/Assets.xcassets/AppIcon.appiconset/
```

### 7.3 产线文件与产物清理

```bash
cd /path/to/proj
rm -rf ipa_out build/Runner.xcarchive build/ios/ipa
cd /path/to/github_anime
rm -f build_ipa.sh ExportOptions.plist ExportOptions-adhoc.plist ExportOptions-appstore.plist \
      ExportOptions-enterprise.plist make_unsigned_ipa.py verify_ipa.py \
      build_ipa_windows_probe.py ios_build_probe.json 动漫共和国-iOS构建说明.md
```

### 7.4 回滚后核验

```bash
cd /path/to/proj
grep -n 'version:' pubspec.yaml
plutil -p ios/Runner/Info.plist | grep -E 'CFBundleDisplayName|CFBundleIdentifier|MinimumOSVersion'
grep -n 'PRODUCT_BUNDLE_IDENTIFIER\|IPHONEOS_DEPLOYMENT_TARGET\|TARGETED_DEVICE_FAMILY' ios/Runner.xcodeproj/project.pbxproj
find . -path ./build -prune -o -name '*.bak' -print | sort
```
