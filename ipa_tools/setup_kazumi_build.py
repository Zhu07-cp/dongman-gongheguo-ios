#!/usr/bin/env python3
# setup_kazumi_build.py — 动漫共和国(Kazumi 2.4.7) 安卓出包全流程，分步可复跑
#   python setup_kazumi_build.py prepare   # SDK 组件 + Gradle 解压 + wrapper + 工程属性
#   python setup_kazumi_build.py pubget    # 依赖锁定拉取
#   python setup_kazumi_build.py build     # flutter build apk --release --split-per-abi
#   python setup_kazumi_build.py collect   # 复制 APK + aapt2/apksigner 验证 + 报告
#   python setup_kazumi_build.py all
import os, sys, json, time, shutil, zipfile, subprocess, hashlib

BASE = os.path.dirname(os.path.abspath(__file__))
TC = "D:/kazumi_toolchain"
PROJ = os.path.join(TC, "proj")
ANDROID = os.path.join(PROJ, "android")
SDK = "D:/anich_toolchain/android-sdk"
FLUTTER = os.path.join(TC, "flutter")
JDK21 = "D:/kazumi_toolchain/jdk21"
GRADLE_ZIP = os.path.join(TC, "gradle-9.5.0-all.zip")
GRADLE_DIR = os.path.join(TC, "gradle-9.5.0")
WRAPPER_GEN = os.path.join(TC, "wrapper_gen")
PROXY_GITCONFIG = os.path.join(TC, "gitconfig_proxy")
PUB_HOSTED_CACHE = "D:/anich_toolchain/pub-cache/hosted/pub.flutter-io.cn"
LOG = os.path.join(BASE, "kazumi_build.log")
OUT_DIR = os.path.join(BASE, "kazumi_apk")

ENV = dict(os.environ)
ENV.update({
    "JAVA_HOME": JDK21,
    "FLUTTER_STORAGE_BASE_URL": "https://storage.flutter-io.cn",
    "PUB_HOSTED_URL": "https://pub.flutter-io.cn",
    "PUB_CACHE": "D:/anich_toolchain/pub-cache",
    "ANDROID_SDK_ROOT": SDK,
    "ANDROID_HOME": SDK,
    # 复用已有 init.gradle：google()/mavenCentral() 先走阿里云镜像，缺包再回源
    "GRADLE_USER_HOME": "D:/anich_toolchain/gradle-home",
    # pub 的 6 个 git 依赖（含 79MB 的 media-kit --mirror 克隆）直连 GitHub 会挂，走 ghfast 代理
    "GIT_CONFIG_GLOBAL": PROXY_GITCONFIG,
})
ENV["PATH"] = f"{JDK21}/bin;{FLUTTER}/bin;{ENV.get('PATH','')}"


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def run(argv, cwd=None, timeout=3600, inp=None, quiet=False):
    """Windows .bat 需 cmd.exe /c 包装；记录命令与退出码。"""
    cmd = ["cmd.exe", "/c"] + argv if argv[0].lower().endswith(".bat") else argv
    log("RUN " + " ".join(str(a) for a in cmd))
    try:
        p = subprocess.run(cmd, cwd=cwd, env=ENV, input=inp, text=True,
                           capture_output=True, timeout=timeout, errors="replace")
        out = (p.stdout or "") + (p.stderr or "")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(out[-20000:] + "\n")
        if not quiet:
            log(out.strip()[-1500:] if out.strip() else "(no output)")
        log(f"EXIT={p.returncode}")
        return p.returncode, out
    except subprocess.TimeoutExpired as e:
        log(f"TIMEOUT after {timeout}s")
        return -1, str(e)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def step_sdk():
    log("=== STEP sdk: install packages one-by-one (NDL zip retry tolerant) ===")
    sm = os.path.join(SDK, "cmdline-tools", "latest", "bin", "sdkmanager.bat")
    # 清掉上次中断残留的损坏临时包
    temp = os.path.join(SDK, ".temp")
    if os.path.isdir(temp):
        shutil.rmtree(temp, ignore_errors=True)
        log("  cleared SDK/.temp")
    # 一次装多个包时，NDK 下载损坏会导致整批回滚，故逐个安装
    for pkg in ("platforms;android-36", "build-tools;36.0.0", "ndk;28.2.13676358"):
        for attempt in (1, 2):
            rc, _ = run([sm, f"--sdk_root={SDK}", pkg], timeout=3600, inp="y\n" * 10)
            target = {
                "platforms;android-36": os.path.join(SDK, "platforms", "android-36"),
                "build-tools;36.0.0": os.path.join(SDK, "build-tools", "36.0.0"),
                "ndk;28.2.13676358": os.path.join(SDK, "ndk", "28.2.13676358"),
            }[pkg]
            ok = os.path.isdir(target) and (
                pkg.startswith("ndk;") is False or os.path.isfile(os.path.join(target, "ndk-build.cmd")))
            log(f"  {pkg} attempt={attempt} rc={rc} ok={ok}")
            if ok:
                break
    for p in (os.path.join(SDK, "platforms", "android-36"),
              os.path.join(SDK, "build-tools", "36.0.0"),
              os.path.join(SDK, "ndk", "28.2.13676358")):
        log(f"  {p} exists={os.path.isdir(p)}")
    return 0 if all(os.path.isdir(p) for p in (
        os.path.join(SDK, "platforms", "android-36"),
        os.path.join(SDK, "build-tools", "36.0.0"))) else 1


def step_unpack_gradle():
    log("=== STEP unpack: Gradle 9.5.0 ===")
    if not os.path.isfile(GRADLE_ZIP):
        log("MISSING " + GRADLE_ZIP); return 1
    if os.path.isdir(GRADLE_DIR):
        shutil.rmtree(GRADLE_DIR)
    with zipfile.ZipFile(GRADLE_ZIP) as z:
        z.extractall(TC)
    gbat = os.path.join(GRADLE_DIR, "bin", "gradle.bat")
    log(f"gradle.bat={os.path.isfile(gbat)}")
    return 0 if os.path.isfile(gbat) else 1


def step_props():
    log("=== STEP props: local.properties / gradle.properties / org.gradle.java.home ===")
    os.makedirs(ANDROID, exist_ok=True)
    with open(os.path.join(ANDROID, "local.properties"), "w", encoding="utf-8", newline="\n") as f:
        f.write(f"flutter.sdk={FLUTTER.replace(chr(92), '/')}\n")
        f.write(f"sdk.dir={SDK.replace(chr(92), '/')}\n")
        f.write("flutter.versionCode=20407\n")
        f.write("flutter.versionName=2.4.7\n")
    gp = os.path.join(ANDROID, "gradle.properties")
    t = open(gp, encoding="utf-8").read()
    import re
    if re.search(r"^org\.gradle\.java\.home=.*$", t, flags=re.M):
        t = re.sub(r"^org\.gradle\.java\.home=.*$", f"org.gradle.java.home={JDK21}", t, flags=re.M)
    else:
        t = t.rstrip() + f"\norg.gradle.java.home={JDK21}\n"
    with open(gp, "w", encoding="utf-8", newline="\n") as f:
        f.write(t)
    log(f"  org.gradle.java.home -> {JDK21}")
    log(open(os.path.join(ANDROID, "local.properties"), encoding="utf-8").read().strip())
    return 0


def step_wrapper():
    log("=== STEP wrapper: generate gradlew 4-piece in clean dir, copy into android/ ===")
    if os.path.isdir(WRAPPER_GEN):
        shutil.rmtree(WRAPPER_GEN)
    os.makedirs(WRAPPER_GEN)
    # Gradle 9 在无 settings.gradle 的目录跑 wrapper 会失败，补最小骨架
    open(os.path.join(WRAPPER_GEN, "settings.gradle"), "w", encoding="utf-8").write(
        "rootProject.name = 'wrapper-gen'\n")
    open(os.path.join(WRAPPER_GEN, "build.gradle"), "w", encoding="utf-8").write("\n")
    gbat = os.path.join(GRADLE_DIR, "bin", "gradle.bat")
    rc, _ = run([gbat, "wrapper", "--gradle-version", "9.5.0", "--distribution-type", "all"],
                cwd=WRAPPER_GEN, timeout=900)
    if rc != 0:
        return rc
    # 把 distributionUrl 指向本地已解压 zip，避免构建时联网再下一份
    wp = os.path.join(WRAPPER_GEN, "gradle", "wrapper", "gradle-wrapper.properties")
    if os.path.isfile(wp):
        t = open(wp, encoding="utf-8").read()
        import re
        t = re.sub(r"distributionUrl=.*", "distributionUrl=file\\:///D:/kazumi_toolchain/gradle-9.5.0-all.zip", t)
        open(wp, "w", encoding="utf-8", newline="\n").write(t)
    names = ["gradlew", "gradlew.bat", "gradle/wrapper/gradle-wrapper.jar",
             "gradle/wrapper/gradle-wrapper.properties"]
    for n in names:
        s = os.path.join(WRAPPER_GEN, n)
        d = os.path.join(ANDROID, n)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        if os.path.isfile(s):
            shutil.copy2(s, d)
            log(f"  copied {n}")
        else:
            log(f"  MISSING {n}")
            return 1
    return 0


def step_pubget():
    log("=== STEP pubget: git proxy + lock source mirror + flutter pub get --enforce-lockfile ===")
    with open(PROXY_GITCONFIG, "w", encoding="utf-8", newline="\n") as f:
        f.write('[url "https://ghfast.top/https://github.com/"]\n\tinsteadOf = https://github.com/\n')
    log(f"  git proxy config -> {PROXY_GITCONFIG}")
    lock = os.path.join(PROJ, "pubspec.lock")
    t = open(lock, encoding="utf-8").read()
    n = t.count("https://pub.dev")
    t = t.replace("https://pub.dev", "https://pub.flutter-io.cn")
    open(lock, "w", encoding="utf-8", newline="\n").write(t)
    log(f"  lock rewritten {n} urls")
    fb = os.path.join(FLUTTER, "bin", "flutter.bat")
    rc, _ = run([fb, "pub", "get", "--enforce-lockfile"], cwd=PROJ, timeout=3600)
    return rc


def step_fixhooks():
    """ech_http 0.2.4 的 native-assets hook 在构建时直连 GitHub release（国内被重置），
    改走 ghfast 代理；并补装 CMake/Ninja（hook 编译 C++ bridge 需要）。只改 pub-cache 副本。"""
    log("=== STEP fixhooks: cmake + proxy ech_http release URLs ===")
    sm = os.path.join(SDK, "cmdline-tools", "latest", "bin", "sdkmanager.bat")
    run([sm, f"--sdk_root={SDK}", "cmake;3.30.5"], timeout=1800, inp="y\n" * 10)
    cmake_dir = os.path.join(SDK, "cmake")
    log(f"  cmake dirs={os.listdir(cmake_dir) if os.path.isdir(cmake_dir) else 'MISSING'}")
    dep = os.path.join(PUB_HOSTED_CACHE, "ech_http-0.2.4", "lib", "src",
                       "build_support", "dependencies.json")
    if not os.path.isfile(dep):
        log("  MISSING " + dep); return 1
    t = open(dep, encoding="utf-8").read()
    old = "https://github.com/ech-research/libechhttp-android-build"
    new = "https://ghfast.top/" + old
    n = t.count(old)
    if n and new not in t:
        bak = dep + ".orig"
        if not os.path.isfile(bak):
            shutil.copy2(dep, bak)
        open(dep, "w", encoding="utf-8", newline="\n").write(t.replace(old, new))
    log(f"  rewritten {n} android release URLs -> ghfast.top (backup .orig kept)")
    # 其余 build hooks 也会在编译期直连 GitHub release：media_kit 的 libmpv jars、
    # media_kit_libs_android_video 的 gradle 下载任务等。一次性批量代理化。
    exts = (".json", ".gradle", ".kts", ".dart", ".py", ".sh", ".txt")
    patched = []
    for cache_root in (PUB_HOSTED_CACHE, "D:/anich_toolchain/pub-cache/git"):
        for dp, dns, fns in os.walk(cache_root):
            dns[:] = [d for d in dns if d != ".git"]
            for fn in fns:
                if fn.endswith(".orig") or not (fn.endswith(exts) or fn in ("CMakeLists.txt", "Makefile")):
                    continue
                p = os.path.join(dp, fn)
                try:
                    t = open(p, encoding="utf-8").read()
                except (UnicodeDecodeError, OSError):
                    continue
                if "/releases/download/" not in t or "https://github.com/" not in t or "ghfast.top" in t:
                    continue
                bak = p + ".orig"
                if not os.path.isfile(bak):
                    shutil.copy2(p, bak)
                open(p, "w", encoding="utf-8", newline="").write(
                    t.replace("https://github.com/", "https://ghfast.top/https://github.com/"))
                patched.append(os.path.relpath(p, cache_root).replace("\\", "/"))
    log(f"  patched {len(patched)} pub-cache files containing GitHub release URLs")
    for x in patched[:12]:
        log("   " + x)
    return 0


def step_build():
    log("=== STEP build: flutter build apk --release --split-per-abi ===")
    fb = os.path.join(FLUTTER, "bin", "flutter.bat")
    rc, _ = run([fb, "build", "apk", "--release", "--split-per-abi"], cwd=PROJ, timeout=5400)
    outdir = os.path.join(PROJ, "build", "app", "outputs", "flutter-apk")
    if os.path.isdir(outdir):
        for f in sorted(os.listdir(outdir)):
            p = os.path.join(outdir, f)
            log(f"  {f} {os.path.getsize(p)} B")
    return rc


def step_collect():
    log("=== STEP collect: copy APK + verify with aapt2/apksigner ===")
    outdir = os.path.join(PROJ, "build", "app", "outputs", "flutter-apk")
    apks = [os.path.join(outdir, f) for f in sorted(os.listdir(outdir))
            if f.endswith(".apk") and os.path.isfile(os.path.join(outdir, f))] if os.path.isdir(outdir) else []
    if not apks:
        log("NO APK FOUND"); return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    aapt2 = os.path.join(SDK, "build-tools", "36.0.0", "aapt2.exe")
    apksigner = os.path.join(SDK, "build-tools", "36.0.0", "apksigner.bat")
    report = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "apks": []}
    for p in apks:
        dst = os.path.join(OUT_DIR, os.path.basename(p))
        shutil.copy2(p, dst)
        item = {"name": os.path.basename(p), "bytes": os.path.getsize(dst), "sha256": sha256(dst)}
        rc, out = run([aapt2, "dump", "badging", dst], timeout=300, quiet=True)
        import re
        m = re.search(r"package: name='([^']+)' versionCode='([^']+)' versionName='([^']+)'", out)
        if m:
            item["package"], item["versionCode"], item["versionName"] = m.group(1), m.group(2), m.group(3)
        label = re.search(r"application-label:'([^']+)'", out)
        item["label"] = label.group(1) if label else None
        item["launchable"] = "launchable-activity" in out
        if os.path.isfile(apksigner):
            rc2, o2 = run([apksigner, "verify", "--verbose", dst], timeout=300, quiet=True)
            item["signature_verified"] = "Verifies" in o2 and "true" in o2.lower()
            item["signer_raw"] = o2.strip()[:600]
        report["apks"].append(item)
        log(f"  {item['name']} label={item.get('label')} verified={item.get('signature_verified')}")
    json.dump(report, open(os.path.join(BASE, "kazumi_apk_result.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    log("report -> kazumi_apk_result.json")
    return 0


STEPS = {
    "sdk": step_sdk,
    "unpack": step_unpack_gradle,
    "props": step_props,
    "wrapper": step_wrapper,
    "pubget": step_pubget,
    "fixhooks": step_fixhooks,
    "build": step_build,
    "collect": step_collect,
}


def main():
    args = sys.argv[1:] or ["all"]
    if args[0] == "all":
        args = ["sdk", "unpack", "props", "wrapper", "pubget", "fixhooks", "build", "collect"]
    for s in args:
        if s not in STEPS:
            log(f"UNKNOWN STEP {s}"); return 1
        rc = STEPS[s]()
        if rc != 0:
            log(f"STEP {s} FAILED rc={rc}; abort (log: {LOG})"); return rc
    log("ALL DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
