#!/data/data/com.termux/files/usr/bin/bash
# Build, sign and (optionally) install the DSH Android shell app — entirely on-device.
#
#   ./build.sh            build ./out/dsh.apk
#   ./build.sh --install  build, then hand the APK to the system package installer
#
# Requires (pkg install): aapt2 apksigner d8 openjdk-17
#
# 与原始版本的区别：按「内容哈希」缓存四类中间产物，改一处源码不再全量重来。
#   - aapt2 compile（res/ 未变则复用 res.zip）
#   - javac（.java 未变则复用 .class）
#   - d8（.class 未变则复用 classes.dex）
#   - 依赖 jar 里的资源解包（这里没有三方 jar，但逻辑保留；无 jar 时自动跳过）
# 缓存落在 .ktcache/（已被 .gitignore 的 *.kt 规则无关，另见下方清理说明），
# 命中就抄产物、跳过对应步骤；四个输入目录都没动时整次构建 ≈ 只有打包+签名。
set -euo pipefail

# 每步耗时，方便知道慢在哪、缓存有没有生效
STAMP0=$(date +%s)
stamp() { printf '    [%4ss] %s\n' "$(( $(date +%s) - STAMP0 ))" "$1"; }

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(dirname "$here")"
out="$root/out"
gen="$out/gen"
obj="$out/obj"
dex="$out/dex"
android_jar="$here/android.jar"
cache="$root/.buildcache"

for tool in aapt2 javac d8 apksigner keytool sha256sum; do
    command -v "$tool" >/dev/null 2>&1 || {
        echo "缺少工具 $tool —— 先跑：pkg install aapt2 apksigner d8 openjdk-17" >&2
        exit 1
    }
done
[ -f "$android_jar" ] || { echo "缺少 $android_jar" >&2; exit 1; }

rm -rf "$out"
mkdir -p "$gen" "$obj" "$dex" "$cache"

# 把一组文件列表按「路径+内容」哈希成一个短串（路径参与哈希：新增/删除/改名都会变）
hash_files() { # args: one or more files
    if [ "$#" -eq 0 ]; then echo empty; return; fi
    sha256sum "$@" | sort -k2 | sha256sum | cut -d' ' -f1
}

# ── 1. aapt2 compile ────────────────────────────────────────────────────────
echo "==> aapt2 compile"; stamp "aapt2 compile"
res_outputs="$out/res.zip"   # aapt2 compile 实际只产出一个 zip，这里用单文件缓存
mapfile -t res_files < <(find "$root/res" -type f | sort)
res_hash="$(hash_files "${res_files[@]}")"
res_cache="$cache/res-$res_hash.zip"
if [ -f "$res_cache" ]; then
    cp "$res_cache" "$out/res.zip"
    echo "==> aapt2 compile 缓存命中，跳过"
else
    aapt2 compile --dir "$root/res" -o "$out/res.zip"
    cp "$out/res.zip" "$res_cache"
    ls -t "$cache"/res-*.zip 2>/dev/null | tail -n +3 | xargs -r rm -f
fi

# ── aapt2 link（依赖 res.zip + manifest + android.jar，几乎总是要跑，但很快）──
echo "==> aapt2 link"; stamp "aapt2 link"
aapt2 link \
    -o "$out/base.apk" \
    -I "$android_jar" \
    --manifest "$root/AndroidManifest.xml" \
    --java "$gen" \
    --min-sdk-version 26 \
    --target-sdk-version 34 \
    --version-code 1 \
    --version-name 1.0 \
    "$out/res.zip"

# ── 2. javac（含 gen 下 R.java）──────────────────────────────────────────────
echo "==> javac"; stamp "javac"
mapfile -t sources < <(find "$gen" "$root/src" -name '*.java' | sort)
javac_hash="$(printf "%s\n" "$(hash_files "${sources[@]}")" "$(hash_files "$android_jar")" | sha256sum | cut -d" " -f1)"
javac_cache="$cache/classes-$javac_hash.tar"
if [ -f "$javac_cache" ]; then
    tar -xf "$javac_cache" -C "$out"
    echo "==> javac 缓存命中，跳过"
else
    rm -rf "$obj"; mkdir -p "$obj"
    set +e
    javac \
        -encoding UTF-8 \
        -source 8 -target 8 \
        -bootclasspath "$android_jar" \
        -classpath "$android_jar" \
        -d "$obj" \
        -nowarn \
        "${sources[@]}" >"$out/javac.log" 2>&1
    javac_status=$?
    set -e
    grep -v '^warning: \[' "$out/javac.log" | grep -v '^Note: ' || true
    if [ "$javac_status" -ne 0 ]; then
        echo "javac 失败（完整日志 $out/javac.log）" >&2
        exit 1
    fi
    tar -cf "$javac_cache" -C "$out" obj
    ls -t "$cache"/classes-*.tar 2>/dev/null | tail -n +3 | xargs -r rm -f
fi
[ -f "$obj/com/mermergi/dsh/MainActivity.class" ] || {
    echo "javac 没有产出 MainActivity.class" >&2
    exit 1
}

# ── 3. d8 ──────────────────────────────────────────────────────────────────
echo "==> d8"; stamp "d8"
mapfile -t classes < <(find "$obj" -name '*.class' | sort)
dex_hash="$(printf "%s\n" "$(hash_files "${classes[@]}")" "$(hash_files "$android_jar")" | sha256sum | cut -d" " -f1)"
dex_cache="$cache/dex-$dex_hash.tar"
if [ -f "$dex_cache" ]; then
    tar -xf "$dex_cache" -C "$out"
    echo "==> d8 缓存命中，跳过"
else
    rm -rf "$dex"; mkdir -p "$dex"
    d8 --lib "$android_jar" --min-api 26 --output "$dex" "${classes[@]}"
    tar -cf "$dex_cache" -C "$out" dex
    ls -t "$cache"/dex-*.tar 2>/dev/null | tail -n +3 | xargs -r rm -f
fi

# ── 4. 依赖 jar 里的资源（本项目 src 是纯 Java、无三方 jar；有则自动生效）────
#   d8 只吃 .class，jar 里的资源（如 Rhino 的 Messages.properties）会被丢，
#   运行时 ResourceBundle 会抛 MissingResourceException。逻辑照搬 tts-relay 那套，
#   按依赖 jar 内容哈希缓存解包结果；这里没有 tools/lib/*.jar 时整段跳过。
resdir=""
if compgen -G "$root/tools/lib/*.jar" >/dev/null 2>&1; then
    echo "==> 依赖 jar 里的资源"; stamp "依赖资源"
    mapfile -t dep_jars < <(find "$root/tools/lib" -maxdepth 1 -name '*.jar' | sort)
    jars_hash="$(hash_files "${dep_jars[@]}")"
    jarres_cache="$cache/jarres-$jars_hash"
    if [ ! -d "$jarres_cache" ]; then
        mkdir -p "$jarres_cache"
        for j in "${dep_jars[@]}"; do
            unzip -o -q "$j" -x 'META-INF/*' -d "$jarres_cache" || true
        done
        find "$jarres_cache" -name '*.class' -delete 2>/dev/null || true
        find "$jarres_cache" -type d -empty -delete 2>/dev/null || true
        ls -dt "$cache"/jarres-* 2>/dev/null | tail -n +3 | xargs -r rm -rf
    fi
    resdir="$jarres_cache"
    echo "    $(find "$resdir" -type f 2>/dev/null | wc -l) 个依赖资源文件"
fi

# ── 5. package ─────────────────────────────────────────────────────────────
echo "==> package"; stamp "package"
cp "$out/base.apk" "$out/dsh-unsigned.apk"
python3 - "$out/dsh-unsigned.apk" "$dex" "${resdir:-}" <<'PY'
import sys, zipfile, os, glob
apk, dexdir, resdir = sys.argv[1], sys.argv[2], sys.argv[3]
with zipfile.ZipFile(apk, 'a', zipfile.ZIP_DEFLATED) as z:
    # d8 方法数超了会吐 classes.dex + classes2.dex + …，全部都得进包
    dexs = glob.glob(os.path.join(dexdir, 'classes*.dex'))
    dexs.sort(key=lambda p: (0 if os.path.basename(p) == 'classes.dex'
                             else int(''.join(c for c in os.path.basename(p) if c.isdigit()) or 1)))
    for d in dexs:
        z.write(d, os.path.basename(d))
    if resdir and os.path.isdir(resdir):
        for r, dirs, files in os.walk(resdir):
            for f in files:
                p = os.path.join(r, f)
                z.write(p, os.path.relpath(p, resdir))
PY

# ── 6. sign ────────────────────────────────────────────────────────────────
echo "==> sign"; stamp "sign"
keystore="$root/keystore.jks"
if [ ! -f "$keystore" ]; then
    keytool -genkeypair -v \
        -keystore "$keystore" \
        -alias dsh -keyalg RSA -keysize 2048 -validity 10950 \
        -storepass dshlocal -keypass dshlocal \
        -dname "CN=DSH App, OU=local, O=local, L=local, S=local, C=CN" >/dev/null
fi
apksigner sign \
    --ks "$keystore" --ks-key-alias dsh \
    --ks-pass pass:dshlocal --key-pass pass:dshlocal \
    --v1-signing-enabled true --v2-signing-enabled true \
    --out "$out/dsh.apk" "$out/dsh-unsigned.apk"
apksigner verify --print-certs "$out/dsh.apk" | head -4

# Keep the committed copy in step. It is what lets a fresh phone install without the 237 MB
# build toolchain (aapt2/apksigner/d8/openjdk-17), and having it tracked means `git status`
# shows the moment the two drift apart.
prebuilt_dir="$root/prebuilt"
mkdir -p "$prebuilt_dir"
cp "$out/dsh.apk" "$prebuilt_dir/dsh.apk"
echo "prebuilt -> $prebuilt_dir/dsh.apk ($(wc -c <"$prebuilt_dir/dsh.apk") bytes)"

stamp "完成"
ls -la "$out/dsh.apk"
echo "OK -> $out/dsh.apk"

if [ "${1:-}" = "--install" ]; then
    termux-open "$out/dsh.apk"
fi
