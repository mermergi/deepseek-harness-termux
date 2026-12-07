#!/usr/bin/env bash
# env-probe.sh —— 与任务无关的环境基线 + 可插拔的任务探测
#
# 设计原则（重要）：
#   没有一份固定清单能覆盖"没见过的任务"。能通用的只有三样：
#     1) 基线：平台/沙箱/文件系统/资源 —— 与做什么无关
#     2) 方法：先写假设，再配最小反证实验（不是查版本号）
#     3) 对照：证明你的"验证手段"能区分正例/负例，否则它不算验证
#   具体领域的探测放在 probes/*.sh，按需加载，不要往基线里塞。
#
# 用法:
#   bash env-probe.sh                        # 只跑基线（分单元缓存 + 精简回显）
#   bash env-probe.sh --full                 # 完整回显（默认只回显有变化的单元）
#   bash env-probe.sh --force                # 忽略缓存全部重测
#   bash env-probe.sh --list                 # 列出可用探测
#   bash env-probe.sh --with io,net          # 基线 + 指定探测（同样走缓存）
#   bash env-probe.sh --with all             # 基线 + 全部探测
#   bash env-probe.sh --install               # 装到 PATH，任意工作区可用
#   ENV_PROBE_NM=/path/to/repo bash env-probe.sh   # 指定含 node_modules 的仓库
#   ENV_PROBE_PROBES=/path/to/probes bash env-probe.sh  # 指定探测目录
#
# 跨工作区：脚本按自身所在目录找 probes/（会解析符号链接）。
#   只拷 .sh 不带 probes/ 会明确报错；用 --install 装一次即可到处跑。
#   注意 --install 是"拷贝"，改了源码要重新装。
#
# 缓存说明：按"单元"缓存，不是整条调用 —— 基线每一节和每个 probe 各自
#   独立键、独立 TTL：命中哪节回放哪节，只重测过期/失效的那块。
#   键 = 开机标识（getprop ro.runtime.firstboot）+ 工具链指纹（command -v
#   全表，pkg 装卸即失效）+ PROJ + 单元内容指纹（脚本正文 / 对应 probe 文件）。
#   TTL：基线节与多数 probe = 开机内有效；net = 600s、svg-anim = 3600s、
#   资源节 = 60s（ENV_PROBE_TTL_NET 可调，设 0 = 该单元禁用缓存必重测）。
#   探测异常退出（rc≠0）的结果不缓存。识别不出开机标识时一律按 600s 兜底。
#   换开机清其它开机的缓存条目；14 天未更新的条目回收。
#
# 输出说明：默认精简回显 —— 只打印"真跑了"的单元（= 有变化的）和约束推导，
#   命中单元静默；完整报告每次都写到 ~/.cache/env-probe/last.txt，要细节
#   就 read/grep 那个文件，不要往上下文里灌全文。--full 恢复完整回显。
#
# 只读为主；写入类探测一律写在 $TMPDIR，用完即删。

SELF="$(readlink -f "$0" 2>/dev/null || echo "$0")"
HERE="$(cd "$(dirname "$SELF")" && pwd)"
PROBE_DIR_SRC="${ENV_PROBE_PROBES:-$HERE/probes}"
WITH=""; LIST=0; PROJ=""; INSTALL=0; FORCE=0; FULL=0
while [ $# -gt 0 ]; do
  case "$1" in
    --with) WITH="${2:-}"; shift 2 ;;
    --with=*) WITH="${1#*=}"; shift ;;
    --list) LIST=1; shift ;;
    --force) FORCE=1; shift ;;
    --full) FULL=1; shift ;;
    --install) INSTALL=1; shift ;;
    -h|--help) sed -n '2,24p' "$0"; exit 0 ;;
    *) PROJ="$1"; shift ;;
  esac
done
PROJ="${PROJ:-$PWD}"
NM="${NM:-}"
TMPROOT="${TMPDIR:-$PROJ}"
WORK=""; NOTES=""

sec()  { printf '\n=== %s ===\n' "$1"; }
kv()   { printf '  %-14s %s\n' "$1" "$2"; }
have() { command -v "$1" >/dev/null 2>&1; }
note() { printf '  - %s\n' "$1" >> "$NOTES"; }

cleanup() { [ -n "$WORK" ] && rm -rf "$WORK"; }
trap cleanup EXIT

if [ "$INSTALL" = 1 ]; then
  DEST="${ENV_PROBE_HOME:-$HOME/.local/share/env-probe}"
  BIN="${PREFIX:-/usr/local}/bin"
  mkdir -p "$DEST/probes" "$BIN" || { echo "安装失败：无法创建 $DEST 或 $BIN"; exit 1; }
  # 关键：把 shebang 改成本机真实 bash 路径。
  # 源码里写 /usr/bin/env 是为了在 Linux/macOS 上可移植，但 Android 没有 /usr/bin/env，
  # 直接执行会 "bad interpreter" —— 所以安装时按本机实际情况写入。
  BASH_BIN="$(command -v bash || echo /bin/bash)"
  sed "1s|^#!.*|#!$BASH_BIN|" "$SELF" > "$DEST/env-probe.sh"
  cp "$PROBE_DIR_SRC"/*.sh "$DEST/probes/" 2>/dev/null
  chmod +x "$DEST/env-probe.sh"
  ln -sf "$DEST/env-probe.sh" "$BIN/env-probe"
  echo "已安装：$BIN/env-probe -> $DEST/env-probe.sh"
  echo "探测目录：$DEST/probes"
  echo "现在任意工作区直接跑：  env-probe --with all"
  echo "（PATH 里有 $BIN 即可；否则用 $BIN/env-probe）"
  exit 0
fi

if [ "$LIST" = 1 ]; then
  [ -d "$PROBE_DIR_SRC" ] || { echo "找不到探测目录：$PROBE_DIR_SRC"; echo "（单独拷贝脚本时请把 probes/ 一起带上，或先 --install）"; exit 1; }
  echo "可用探测（$PROBE_DIR_SRC）："
  for f in "$PROBE_DIR_SRC"/*.sh; do
    [ -e "$f" ] || continue
    # 取第一行真正的注释（跳过 shebang）——probes 文件头第一行就是"假设"。
    # 有的探测带 #! 有的不带，写死行号会串行。
    sum="$(awk '/^#!/{next} /^#/{sub(/^#+[[:space:]]*/,""); print; exit}' "$f")"
    printf '  %-14s %s\n' "$(basename "$f" .sh)" "$sum"
  done
  echo
  echo "提示：任务不在列表里，就照 probes/ 里任意一个的格式现场写一个——"
  echo "      每个探测 = 一句可证伪的假设 + 一个最小的证伪实验。"
  exit 0
fi

# 先把 --with all 展开成显式探测清单：单元键里必须用它，否则
# "all" 和逐个点名会算成同一个键。
if [ "$WITH" = all ]; then
  WITH=""
  for f in "$PROBE_DIR_SRC"/*.sh; do [ -e "$f" ] && WITH="$WITH$(basename "$f" .sh),"; done
fi

# ============ 缓存层：按单元缓存 ============
boot_id() {
  local b
  if have getprop; then
    b="$(getprop ro.runtime.firstboot 2>/dev/null)"
    [ -n "$b" ] && { printf 'firstboot-%s\n' "$b"; return; }
  fi
  if [ -r /proc/sys/kernel/random/boot_id ]; then
    b="$(tr -d '\0' < /proc/sys/kernel/random/boot_id 2>/dev/null)"
    [ -n "$b" ] && { printf 'bootid-%s\n' "$b"; return; }
  fi
  printf 'noboot\n'
}
tool_fp() {
  # 工具链指纹：只做 command -v（毫秒级），但 pkg install/uninstall 一个包
  # 就会让它变 —— 这是"装完 node 基线还说没有 node"这类假结论的闸。
  local c
  for c in bash python3 pip3 node npm pnpm git curl wget jq file readelf cc gcc clang make unzip tar sqlite3 ffmpeg; do
    command -v "$c" 2>/dev/null
  done | cksum | awk '{print $1}'
}
# 工具链二进制的 mtime/size 指纹：原地升级（路径不变）也能被"3. 工具链"节察觉。
bin_fp() {
  local c p
  for c in bash python3 pip3 node npm pnpm git curl wget jq file readelf cc gcc clang make unzip tar sqlite3 ffmpeg; do
    p="$(command -v "$c" 2>/dev/null)" && stat -c '%Y:%s' "$p" 2>/dev/null
  done | cksum | awk '{print $1}'
}
script_fp() { tail -n +2 "$SELF" 2>/dev/null | cksum | awk '{print $1}'; }
probe_fp()  { cksum "$1" 2>/dev/null | awk '{print $1"-"}{print $2}'; }
# node_modules 指纹：目录 mtime + @img 清单，给依赖它的探测（svg-anim）当失效闸。
nm_fp() {
  local d s
  d="$PROJ"
  while [ "$d" != "/" ] && [ -n "$d" ]; do
    [ -d "$d/node_modules" ] && break
    d="$(dirname "$d")"
  done
  [ -d "$d/node_modules" ] || { [ -n "${ENV_PROBE_NM:-}" ] && [ -d "$ENV_PROBE_NM/node_modules" ] && d="$ENV_PROBE_NM" || return 0; }
  s="$(stat -c '%Y:%s' "$d/node_modules" 2>/dev/null)"
  printf '%s|%s' "$s" "$(ls "$d/node_modules/@img" 2>/dev/null | cksum | awk '{print $1}')"
}

BOOT="$(boot_id)"
CACHE_DIR="${ENV_PROBE_CACHE:-$HOME/.cache/env-probe}"
UNIT_DIR="$CACHE_DIR/units"
TOOL_FP="$(tool_fp)"
TTL_NET="${ENV_PROBE_TTL_NET:-600}"

HITN=0; MISSN=0; MISSED=""

unit_key() { printf '%s|%s|%s|%s' "$BOOT" "$TOOL_FP" "$PROJ" "$1" | cksum | awk '{print $1}'; }

unit_hit() {
  [ "$FORCE" = 0 ] || return 1
  local id="$1" ttl="$2" key="$3" meta cboot cepoch age
  [ -r "$UNIT_PATH" ] || return 1
  meta="$(head -n1 "$UNIT_PATH" 2>/dev/null)"
  case "$meta" in '#envprobe-cache v2'*) ;; *) return 1 ;; esac
  cboot="${meta#*boot=}"; cboot="${cboot%% *}"
  [ "$cboot" = "$BOOT" ] || return 1
  cepoch="${meta#*epoch=}"; cepoch="${cepoch%% *}"
  case "$cepoch" in ''|*[!0-9]*) return 1 ;; esac
  age=$(( $(date +%s) - cepoch )); [ "$age" -lt 0 ] && age=0
  [ "$ttl" -ge 0 ] && [ "$age" -ge "$ttl" ] && return 1
  UNIT_VARS="$(awk 'NR==2{sub(/^#vars /,""); print; exit}' "$UNIT_PATH")"
  UNIT_TEXT="$(tail -n +3 "$UNIT_PATH")"
  HITN=$((HITN+1))
  return 0
}

unit_save() {
  { printf '#envprobe-cache v2 boot=%s epoch=%s\n' "$BOOT" "$(date +%s)"
    printf '#vars %s\n' "$3"
    cat "$UNIT_TMP"; } > "$UNIT_PATH" 2>/dev/null
}

# dispatch <id> <ttl> <key> <命令串> <要持久化的变量名列表>
# 命中：恢复变量；未命中：真跑，rc≠0 不缓存。
# 输出路由（上下文开销的关键）：--full 全回显；默认只回显"真跑了"的单元
#（= 有变化的），命中的单元静默进完整报告文件，不占对话上下文。
dispatch() {
  local id="$1" ttl="$2" key="$3" cmd="$4" varlist="$5" v rc vs
  # UNIT_PATH 必须在这里定死，不能只由 unit_hit 赋值：
  # --force 时 unit_hit 提前 return，UNIT_PATH 会是空的，unit_save 静默丢盘。
  UNIT_PATH="$UNIT_DIR/${id}-$(unit_key "$key").cache"
  if unit_hit "$id" "$ttl" "$key"; then
    [ -n "$UNIT_VARS" ] && eval "$UNIT_VARS"
    if [ "$FULL" = 1 ]; then printf '%s\n' "$UNIT_TEXT"; else printf '%s\n' "$UNIT_TEXT" >> "$FULL_TMP" 2>/dev/null; fi
    return 0
  fi
  MISSN=$((MISSN+1)); MISSED="$MISSED $id"
  UNIT_TMP="$UNIT_DIR/.run.$$.tmp"
  eval "$cmd" > "$UNIT_TMP" 2>&1
  rc=$?
  cat "$UNIT_TMP"
  cat "$UNIT_TMP" >> "$FULL_TMP" 2>/dev/null
  if [ "$rc" -ne 0 ]; then
    printf '  !! %s 异常退出（rc=%s）—— 本次不缓存\n' "$id" "$rc"
    rm -f "$UNIT_TMP"
    return "$rc"
  fi
  vs=""
  for v in $varlist; do vs="$vs$v=$(printf '%q' "${!v:-}") "; done
  unit_save "$id" "$key" "$vs"
  rm -f "$UNIT_TMP"
  return 0
}

mkdir -p "$UNIT_DIR" 2>/dev/null || { echo "env-probe：缓存目录 $UNIT_DIR 建不了，直接裸跑"; }
if [ -d "$UNIT_DIR" ] && [ -w "$UNIT_DIR" ]; then
  rm -f "$CACHE_DIR"/*.cache 2>/dev/null   # 清掉 v1 整条缓存（已废弃的格式）
  for f in "$UNIT_DIR"/*.cache; do          # 换了开机，旧开机的单元全部作废
    [ -e "$f" ] || continue
    b="$(head -n1 "$f" 2>/dev/null)"; b="${b#*boot=}"; b="${b%% *}"
    [ "$b" != "$BOOT" ] && rm -f "$f"
  done
  find "$UNIT_DIR" -name '*.cache' -mtime +14 -delete 2>/dev/null
fi

# 完整报告（命中+重测的全部单元输出）每次都落盘，供按需查细节。
FULL_TMP="$CACHE_DIR/last.txt.tmp"
: > "$FULL_TMP" 2>/dev/null

WORK="$(mktemp -d "$TMPROOT/.envprobe.XXXXXX" 2>/dev/null || mktemp -d)"
NOTES="$WORK/notes.txt"; : > "$NOTES"
export NOTES PROJ NM TMPROOT WORK

# ============ 基线单元 ============
b_identity() {
  sec "1. 平台身份"
  kv "uname"    "$(uname -srm 2>/dev/null)"
  IS_ANDROID=no; SDK=0
  if have getprop; then
    IS_ANDROID=yes; SDK="$(getprop ro.build.version.sdk 2>/dev/null)"
    kv "Android" "release=$(getprop ro.build.version.release 2>/dev/null) sdk=${SDK:-?} abi=$(getprop ro.product.cpu.abi 2>/dev/null)"
    kv "机型"    "$(getprop ro.product.model 2>/dev/null)"
  else
    kv "Android" "no"
  fi
  kv "PREFIX"   "${PREFIX:-(unset)}"
  kv "HOME"     "${HOME:-(unset)}"
  kv "TMPDIR"   "${TMPDIR:-(unset)}"
  if [ -e /system/lib64/libc.so ] || [ -e /apex/com.android.runtime/lib64/bionic/libc.so ]; then LIBC=bionic
  elif ldd --version 2>&1 | grep -qi musl; then LIBC=musl
  else LIBC=glibc/其他; fi
  kv "libc"     "$LIBC"
  have node && kv "node 视角" "$(node -p "process.platform+' / '+process.arch+' / node '+process.version" 2>/dev/null)"
  return 0
}

b_sandbox() {
  sec "2. 身份与沙箱"
  kv "uid"     "$(id -u 2>/dev/null) ($(id -un 2>/dev/null))"
  kv "root"    "$( [ "$(id -u 2>/dev/null)" = 0 ] && echo yes || echo no )"
  kv "SELinux" "$(tr -d '\0' < /proc/self/attr/current 2>/dev/null || echo '(读不到)')"
  return 0
}

b_dirs() {
  sec "2b. 目录能力（实测，不看配置）"
  printf '  %-40s %-5s %-5s %s\n' 目录 存在 可写 直接执行
  NOEXEC=""
  for d in "$PROJ" "$TMPROOT" "$HOME" /tmp /data/local/tmp /sdcard; do
    [ -n "$d" ] || continue
    e=no; w=no; x=no
    if [ -d "$d" ]; then
      e=yes; f="$d/.envprobe.$$"
      if ( printf 'exit 0\n' > "$f" ) 2>/dev/null; then
        w=yes
        # 必须真 execve（rc=7 才算数），不能用 `bash "$f"` 代替：
        # noexec 挂载点上 bash 照样能解释脚本并返回 0 —— 那是假阳性。
        # /sdcard 实测：直接执行 rc=126，bash 解释 rc=7。
        printf '#!%s\nexit 7\n' "$(command -v bash)" > "$f" 2>/dev/null
        chmod +x "$f" 2>/dev/null
        "$f" >/dev/null 2>&1
        [ $? -eq 7 ] && x=yes
        rm -f "$f"
      fi
      [ "$e" = yes ] && [ "$w" = yes ] && [ "$x" = no ] && NOEXEC="${NOEXEC:+$NOEXEC,}$d"
    fi
    printf '  %-40s %-5s %-5s %s\n' "$d" "$e" "$w" "$x"
  done
  return 0
}

b_tools() {
  sec "3. 工具链（存在≠可用，可用性由对应探测负责）"
  for c in bash python3 pip3 node npm pnpm git curl wget jq file readelf cc gcc clang make unzip tar sqlite3 ffmpeg; do
    if have "$c"; then
      if [ "$c" = unzip ]; then v="$("$c" -v 2>&1 | head -1)"; else v="$("$c" --version 2>&1 | head -1)"; fi
      printf '  %-10s %s\n' "$c" "$(printf '%s' "$v" | cut -c1-46)"
    else
      printf '  %-10s %s\n' "$c" "—"
    fi
  done
  return 0
}

b_res() {
  sec "4. 资源与显示"
  kv "CPU"  "$(nproc 2>/dev/null || echo '?') 核"
  kv "内存" "$(awk '/^MemTotal|^MemAvailable/{gsub(":","",$1); printf "%s=%dMB ", $1, $2/1024}' /proc/meminfo 2>/dev/null)"
  kv "磁盘" "$(df -h "$PROJ" 2>/dev/null | tail -1 | awk '{print $2" 总, "$4" 可用"}')"
  kv "DISPLAY" "${DISPLAY:-(unset)}"
  return 0
}

b_native() {
  sec "5. 原生 / WASM（bionic 上的关键分野）"
  if [ -z "$NM" ]; then
    d="$PROJ"
    while [ "$d" != "/" ] && [ -n "$d" ]; do
      [ -d "$d/node_modules" ] && { NM="$d"; break; }
      d="$(dirname "$d")"
    done
  fi
  if [ -z "$NM" ] && [ -n "${ENV_PROBE_NM:-}" ] && [ -d "$ENV_PROBE_NM/node_modules" ]; then
    NM="$ENV_PROBE_NM"
  fi
  export NM
  if [ -n "$NM" ] && [ -d "$NM/node_modules" ]; then
    kv "node_modules" "$NM/node_modules"
    kv "原生模块数"   "$(find "$NM/node_modules" -maxdepth 3 -name '*.node' 2>/dev/null | wc -l | tr -d ' ')"
    [ -d "$NM/node_modules/@img" ] && kv "@img/*" "$(ls "$NM/node_modules/@img" 2>/dev/null | tr '\n' ' ')"
  else
    kv "node_modules" "未找到（本工作区无 node_modules，依赖它的探测会跳过）"
  fi
  return 0
}

# ---- 通用工具：对照检查 ----
# 任何"验证手段"上手前，先证明它能区分正例/负例；区分不了就等于没验证。
# 用法: control_check <名称> <测量命令模板(用 $FILE 占位)> <正例文件> <负例文件>
control_check() {
  local name="$1" tmpl="$2" on="$3" off="$4" a b
  a="$(FILE="$on"  eval "$tmpl" 2>/dev/null)"
  b="$(FILE="$off" eval "$tmpl" 2>/dev/null)"
  if [ "$a" = "$b" ]; then
    printf '  %-16s %s\n' "$name" "无法区分正/负例 → 该测量无效，不能拿来验证"
    return 1
  fi
  printf '  %-16s %s\n' "$name" "可区分（正=$a 负=$b）"
  return 0
}
# 供 probes/*.sh 以子进程方式调用（子进程不继承函数，必须显式导出；须在定义之后）
export -f sec kv have note control_check

K_BASE="$(script_fp)"

dispatch identity -1            "$K_BASE"                 b_identity 'IS_ANDROID SDK LIBC'
dispatch sandbox  -1            "$K_BASE"                 b_sandbox  ''
dispatch dirs     -1            "$K_BASE"                 b_dirs     'NOEXEC'
dispatch tools    -1            "$K_BASE|$(bin_fp)"       b_tools    ''
dispatch res      60            "$K_BASE"                 b_res      ''
dispatch native   -1            "$K_BASE"                 b_native   'NM'

# ============ 任务探测（按需加载，每个探测一个单元） ============
if [ -n "$WITH" ]; then
  IFS=',' read -ra _list <<< "$WITH"
  for name in "${_list[@]}"; do
    [ -n "$name" ] || continue
    f="$PROBE_DIR_SRC/$name.sh"
    if [ -f "$f" ]; then
      ttl=-1
      case "$name" in
        net) ttl="$TTL_NET" ;;
        svg-anim) ttl=3600 ;;
      esac
      case "$BOOT" in noboot*) [ "$ttl" -lt 0 ] && ttl=600 ;; esac
      dispatch "probe:$name" "$ttl" "$(probe_fp "$f")|$(nm_fp)" "bash '$f'" ''
    else printf '\n=== 探测 %s 不存在（用 --list 看可用项） ===\n' "$name"; fi
  done
fi

# ============ 由事实推导的约束 ============
sec "8. 由以上事实推导出的约束"
[ "$LIBC" = bionic ] && note "bionic libc：预编译 glibc/linux-arm64 原生模块加载不了，优先 wasm/JS 回退或现场编译"
[ ! -w /tmp ] && note "/tmp 不可写：临时文件一律用 \$TMPDIR = ${TMPDIR:-?}"
[ -n "$NOEXEC" ] && note "noexec 挂载点：$NOEXEC —— 里面的脚本用解释器显式跑（bash x.sh）没问题，但 execve 会 rc=126，别写成靠 shebang 直接执行"
if [ "$IS_ANDROID" = yes ] && [ "${SDK:-0}" -ge 31 ] 2>/dev/null; then
  note "Android API ${SDK}：phantom process killer 可能杀掉长时后台子进程，长任务要分片或加心跳"
fi
[ "$IS_ANDROID" = yes ] && note "untrusted_app 沙箱：DSH 的文件策略再宽也绕不过 OS 层路径限制"
[ -s "$NOTES" ] && cat "$NOTES" || echo "  （无）"
printf '\n提示：以上只是基线推论。任务特有假设请写成 probes/<名字>.sh 现场验证，\n'
printf '      并先过一遍 control_check —— 证明你的验证手段能区分正例和负例。\n'
printf '（env-probe 缓存：命中 %s 个单元，重测 %s 个：%s；--force 全部重测）\n' \
  "$HITN" "$MISSN" "${MISSED:- 无}"
if [ "$FULL" = 0 ] && [ -s "$FULL_TMP" ]; then
  { printf '# env-probe 完整报告 %s（PROJ=%s WITH=%s）\n' "$(date '+%F %T')" "$PROJ" "${WITH:-（纯基线）}"
    cat "$FULL_TMP"; } > "$CACHE_DIR/last.txt" 2>/dev/null
  printf '（完整报告已写入 %s —— 要细节就 read/grep 它，别往上下文里灌全文）\n' "$CACHE_DIR/last.txt"
fi
rm -f "$FULL_TMP" 2>/dev/null
exit 0
