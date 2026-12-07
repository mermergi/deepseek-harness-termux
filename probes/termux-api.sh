# 假设：termux-api 包与 com.termux.api app 都装好了，就代表每个 termux-* 命令都能实际广播调用成功并拿到数据
# 实验：只读组实际调用看 rc 与输出；权限组看是否返回 error JSON；不存在的命令做负例对照

declare -f sec >/dev/null 2>&1 || sec() { printf '\n=== %s ===\n' "$1"; }
sec "P-termux-api. Termux API 命令集实测"
have() { command -v "$1" >/dev/null 2>&1; }
r() { printf '  %-32s %s\n' "$1" "$2"; }
T=8

# 仪器对照：必须能区分负例(rc=127)与正例(rc=0 合法 JSON)
timeout "$T" termux-no-such-command-xyz >/dev/null 2>&1; rc_neg=$?
timeout "$T" termux-battery-status >/dev/null 2>&1; rc_pos=$?
r "对照 负例(不存在)" "rc=$rc_neg"
r "对照 正例(battery)" "rc=$rc_pos"
if [ "$rc_neg" = 127 ] && [ "$rc_pos" = 0 ]; then r "仪器可区分" "是"
else r "仪器可区分" "否——结论不可信"; return 0 2>/dev/null || exit 0; fi

# 存在性统计
total=$(ls -1 "$PREFIX/bin"/termux-* 2>/dev/null | wc -l)
r "termux-* 命令数" "$total"
r "termux-api 包" "$(dpkg-query -W -f='${Version}' termux-api 2>/dev/null || echo 未装)"
r "com.termux.api app" "$(pm list packages 2>/dev/null | grep -c '^package:com.termux.api$')"

# A组：只读安全命令（实际调用）
r "" ""
r "[A组] 只读安全命令" "rc / 输出量"
for c in termux-battery-status termux-audio-info termux-camera-info termux-wifi-connectioninfo termux-telephony-deviceinfo termux-telephony-cellinfo termux-tts-engines termux-infrared-frequencies termux-saf-dirs; do
  have "$c" || { r "$c" "MISSING"; continue; }
  out=$(timeout "$T" "$c" 2>&1); rc=$?
  bytes=$(printf '%s' "$out" | wc -c)
  r "$c" "rc=$rc  ${bytes}B"
done

# B组：权限敏感命令（用快速参数避开全量/定位等待；rc=124 必须如实报超时，不能当成有数据）
r "" ""
r "[B组] 权限敏感命令" "授权状态"
check_perm() {
  label="$1"; shift
  have "$1" || { r "$label" "MISSING"; return; }
  out=$(timeout "$T" "$@" 2>&1); rc=$?
  perm=$(printf '%s' "$out" | grep -o 'android\.permission\.[A-Z_]*' | tr '\n' ' ')
  if printf '%s' "$out" | grep -q '"error"'; then r "$label" "需权限: ${perm:-未标明}"
  elif printf '%s' "$out" | grep -q '"API_ERROR"'; then r "$label" "rc=0 API_ERROR(非权限，如无定位缓存)"
  elif [ "$rc" = 124 ]; then r "$label" "rc=124 超时无回执"
  else r "$label" "rc=0 有数据 $(printf '%s' "$out" | wc -c)B"; fi
}
check_perm "location(network,last)" termux-location -p network -r last
check_perm "location(gps,last)" termux-location -r last
check_perm "wifi-scaninfo" termux-wifi-scaninfo
check_perm "sms-list(limit=1)" termux-sms-list --message-limit=1
check_perm "contact-list" termux-contact-list
check_perm "call-log" termux-call-log

# C组：特殊行为
r "" ""
r "[C组] 特殊行为" ""
have termux-sms-inbox && r "termux-sms-inbox" "$(timeout 4 termux-sms-inbox 2>&1 | head -1)"
out=$(timeout "$T" termux-notification-list 2>&1); rc=$?
if [ "$rc" = 0 ]; then r "termux-notification-list" "rc=0 $(printf '%s' "$out" | wc -c)B (需通知访问权)"
else r "termux-notification-list" "rc=$rc (未授予通知访问权则无回执)"; fi
timeout "$T" termux-info --no-set-clipboard >/dev/null 2>&1; r "termux-info" "rc=$? (卡在包管理器更新查询，非 API 问题)"
VAL="clip_probe_$(date +%s)"
printf '%s' "$VAL" | termux-clipboard-set >/dev/null 2>&1; s=$?
sleep 1
got=$(timeout 4 termux-clipboard-get 2>/dev/null)
if [ "$got" = "$VAL" ]; then r "clipboard 往返" "ok"
else r "clipboard 往返" "set rc=$s 但 get 空（后台应用写剪贴板受限）"; fi

# D组：查询/状态类（无副作用）
r "" ""
r "[D组] 查询/状态类" "rc / 输出量"
for c in "termux-volume" "termux-sensor -l" "termux-media-player info" "termux-keystore list" "termux-job-scheduler -p" "termux-notification-channel"; do
  set -- $c
  have "$1" || { r "$c" "MISSING"; continue; }
  out=$(timeout "$T" "$@" 2>&1); rc=$?
  r "$c" "rc=$rc $(printf '%s' "$out" | wc -c)B"
done

# E组：反馈类（有副作用，验证命令真跑通）
r "" ""
r "[E组] 反馈类" ""
timeout "$T" termux-tts-speak -l zh_CN "测试" >/dev/null 2>&1; r "termux-tts-speak" "rc=$? (语音合成)"
timeout "$T" termux-vibrate -d 100 >/dev/null 2>&1; r "termux-vibrate" "rc=$? (震动)"
timeout 12 termux-sensor -s accelerometer -n 2 -d 100 >/dev/null 2>&1; r "termux-sensor 实时" "rc=$? (实时数据流)"

# 短信发送：默认卡必须在网；-s 槽位缺 READ_PHONE_STATE 会静默失效，不可靠
r "" ""
r "[短信发送] 关键结论" ""
devid=$(timeout "$T" termux-telephony-deviceinfo 2>/dev/null | grep -o '"device_id": [^,}]*')
if printf '%s' "$devid" | grep -q null; then r "READ_PHONE_STATE" "缺失(device_id=null) → -s 槽位参数静默失效"
else r "READ_PHONE_STATE" "已授予"; fi
op=$(timeout "$T" termux-telephony-deviceinfo 2>/dev/null | grep -o '"network_operator_name": "[^"]*"' | cut -d'"' -f4)
r "默认在网运营商" "${op:-未知}（默认卡必须在网，API 才能发短信）"
