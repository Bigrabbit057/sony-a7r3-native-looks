#!/bin/ash
# Fixed Standard/CC/RVP recovery; photo PASM/sRGB/PP off, stable source scene.
# No setting writes, mode switching, general address inputs or retry after writes.
[ "$#" = 1 ] || exit 2
case "$1" in inspect|apply) MODE=$1 ;; *) exit 2 ;; esac
P=/tmp_bt/r3-simple-boot-20261128/pkg
R=/tmp_bt/r3-simple-boot-20261128/run
BB=/bin/busybox
umask 077
[ -d "$P" ] && [ ! -L "$P" ] || exit 3
# Worker holds inherited fd9 lock and prepares this bounded output directory.
[ -d "$R" ] && [ ! -L "$R" ] || exit 4
exec </dev/null >"$R/log.txt" 2>&1
ulimit -f 128 || exit 5
status() {
 local status_rc timing_up timing_idle
 echo "$1" >"$R/status"; status_rc=$?
 if read -r timing_up timing_idle < /proc/uptime; then
  echo "STATUS=$1 UPTIME=$timing_up" || :
 else
  echo "STATUS=$1 UPTIME=unavailable" || :
 fi
 return "$status_rc"
}
fail() { status "failed-$1"; exit 1; }
status checking
file_ok() {
 local f=$1 size=$2 wanted=$3 actual meta
 [ -f "$f" ] && [ ! -L "$f" ] || return 1
 meta=$("$BB" wc -c <"$f") || return 1
 [ "$meta" -eq "$size" ] || { echo "SIZE_FAIL $f actual=$meta expected=$size"; return 1; }
 actual=$("$BB" md5sum "$f") || return 1
 [ "${actual%% *}" = "$wanted" ] || { echo "HASH_FAIL $f actual=$actual expected=$wanted"; return 1; }
}
hash_ok() {
 local actual
 actual=$("$BB" md5sum "$1") || return 1
 [ "${actual%% *}" = "$2" ]
}
segment() {
 "$BB" dd if="$1" of="$R/segment.bin" bs=1 skip="$2" count="$3" 2>/dev/null || return 1
 file_ok "$R/segment.bin" "$3" "$4"
}
file_ok "$P/native-apply.elf" 12916 fadfeb60bc75a059ef782479975950a8 || fail package
file_ok "$P/native-restore.elf" 12916 f1efa38c6e76ff3b5d51ac8fa5b08ebf || fail package
file_ok "$P/read-31.elf" 702 ffeca81627e66e55ce0582066659b239 || fail package
file_ok "$P/apply-31.elf" 870 70a827f26edbdc60ff335d6a3d7e03c7 || fail package
file_ok "$P/read-32.elf" 514 a83a0de64e0c1133ae3c329a00a7dba1 || fail package
file_ok "$P/apply-32.elf" 680 87ba99f34ea44ebe4bdb410ac1ffb9be || fail package
file_ok "$P/read-33.elf" 514 d3a1c29095d883f8d529be9f4f4b566e || fail package
file_ok "$P/apply-33.elf" 680 0ef0f2e6d88dfaa3236b2855e9f5af3e || fail package
file_ok "$P/read-34.elf" 896 ad8f1dbc26a4c79f6179eda7961cfb8c || fail package
file_ok "$P/apply-34.elf" 1064 78d366d37265ab6a5fce32b07049bbd2 || fail package
file_ok "$P/read-35.elf" 504 57dba8c037fd2e7e1fbef93338fefb59 || fail package
file_ok "$P/apply-35.elf" 672 2b9cadb9a0ea9158bbf6a1dbc1be234e || fail package
file_ok "$P/settings.expected" 406 ebabc28eb19a06f3f6653e690353cd67 || fail package
identity() {
 local line rest a b c d e f rx=0 rw=0
 [ ! -e /setting/csboot-v1/enabled ] && [ ! -L /setting/csboot-v1/enabled ] || return 1
 [ ! -e /tmp_bt/csboot-v1 ] && [ ! -L /tmp_bt/csboot-v1 ] || return 1
 IFS= read -r line </proc/158/stat || return 1
 case "$line" in '158 (im.elf) '*) ;; *) return 1 ;; esac
 rest=${line##*) }; set -- $rest
 [ "$#" -ge 20 ] || return 1
 shift 19; [ "$1" = 125 ] || return 1
 while read -r a b c d e f; do
  case "$a $b $c $f" in
   '151d6000-15a09000 r-xp 00000000 /usr/lib/viewUnified2.so') rx=1 ;;
   '15a10000-15c1f000 rw-p 00832000 /usr/lib/viewUnified2.so') rw=1 ;;
  esac
 done </proc/158/maps
 [ "$rx $rw" = '1 1' ] || return 1
 IFS= read -r line </proc/sys/kernel/random/boot_id || return 1
 [ "$line" = "$BOOT" ] || return 1
}
settings() {
 local rc
 /usr/bin/bk.elf r 0x01070175 0x01070178 0x01070187 0x0107018a 0x0107031c 0x0107075c 0x0107075d 0x01070762 0x01070a0f 0x01070a10 0x01070a15 0x01070a16 0x01070a1b 0x01070a1c >"$R/settings.txt"
 rc=$?
 echo "BK_READ_EXIT=$rc"
 # This firmware's bk read returns 255 even with the exact complete output
 # (captured 2026-11-27). Neither code is accepted without byte validation.
 case "$rc" in 0|255) ;; *) return 1 ;; esac
 [ "$("$BB" wc -c <"$R/settings.txt")" -eq 406 ] || return 1
 local got
 got=$("$BB" md5sum "$R/settings.txt") || return 1
 CURRENT_SETTINGS_HASH=${got%% *}
 case "$CURRENT_SETTINGS_HASH" in
  ebabc28eb19a06f3f6653e690353cd67) CURRENT_PROFILE=standard; SOURCE_WIRE_HASH=f1d3ff8443297732862df21dc4e57262 ;;
  e887e5fa42583af8861dd88e211c37f0) CURRENT_PROFILE=cc-cold; SOURCE_WIRE_HASH=1036e3dddc89a4e68d8a33f3823a180e ;;
  b7517779084e79150fab25e5b1243580) CURRENT_PROFILE=cc; SOURCE_WIRE_HASH=740bab4f9ec8808aedb68d6b1281aeb2 ;;
  c49fc5c3f507e25df8213251da89b222) CURRENT_PROFILE=rvp-cold; SOURCE_WIRE_HASH=4352d88a78aa39750bf70cd6f27bcaa5 ;;
  ae836be693b5d429bbb75d06273eee5d) CURRENT_PROFILE=rvp; SOURCE_WIRE_HASH=a5403c7d81b2c8a123c847982165418b ;;
  *) echo "SETTINGS_UNSUPPORTED=$CURRENT_SETTINGS_HASH"; return 1 ;;
 esac
 echo "SELECTION=$CURRENT_PROFILE"
 [ -z "$PINNED_SETTINGS" ] || [ "$CURRENT_SETTINGS_HASH" = "$PINNED_SETTINGS" ]
}
hash_ok /usr/lib/viewUnified2.so 642ec1fe93e49f02fe19f4455bd429b8 || fail firmware
hash_ok /usr/share/app/string_simplifiedchinese.uxc a93646cb3495574c92ccc31be6b83544 || fail firmware
hash_ok /usr/bin/bk.elf 906081a186bdd76caa4df7bf6b33f2eb || fail firmware
IFS= read -r BOOT </proc/sys/kernel/random/boot_id || fail boot
echo "$BOOT" >"$R/boot-id"
# Complete classification below performs all readiness reads; no settings-only admission.
# All fields and both complete images must validate; exit code alone is insufficient.
scene_frame() {
 local got
 # Scene captures follow the fixed 10516-byte guard: first at 10580, last at 21152.
 "$BB" dd if="$R/native.bin" of="$R/segment.bin" bs=1 skip=10580 count=12 2>/dev/null || return 1
 [ "$("$BB" wc -c <"$R/segment.bin")" -eq 12 ] || return 1
 got=$("$BB" md5sum "$R/segment.bin") || return 1
 CURRENT_SCENE_HASH=${got%% *}
 segment "$R/native.bin" 21152 12 "$CURRENT_SCENE_HASH" || return 1
 # Exact first eight bytes admit only P/A/S/M with movie=0. Aux is frozen too.
 "$BB" dd if="$R/native.bin" of="$R/segment.bin" bs=1 skip=10580 count=8 2>/dev/null || return 1
 [ "$("$BB" wc -c <"$R/segment.bin")" -eq 8 ] || return 1
 got=$("$BB" md5sum "$R/segment.bin") || return 1
 case "${got%% *}" in
  7dea362b3fac8e00956a4952a3d4f474) CURRENT_MODE=P ;;
  33cdeccccebe80329f1fdbee7f5874cb) CURRENT_MODE=A ;;
  69c1753bd5f81501d95132d08af04464) CURRENT_MODE=S ;;
  7d2d5fca80364273fb07d5820a76fef4) CURRENT_MODE=M ;;
  *) echo SOURCE_MODE_UNSUPPORTED; return 1 ;;
 esac
 echo "EXPOSURE_MODE=$CURRENT_MODE"
 [ -z "$PINNED_SCENE" ] || [ "$CURRENT_SCENE_HASH" = "$PINNED_SCENE" ]
}
native_frame() {
 local kind=$1 armed=$2 origin=$3 target=$4
 [ "$("$BB" wc -c <"$R/native.bin")" -eq 21208 ] || return 1
 # Camera BusyBox has no od. Compare exact fixed header bytes instead.
 case "$kind:$armed" in
 1:0) segment "$R/native.bin" 0 52 578ba212b93677a703927208ff05752f ;;
 2:0) segment "$R/native.bin" 0 52 b1feefdaa556672df0cc3c9a228015c2 ;;
 1:1) segment "$R/native.bin" 0 52 1b24d1f31bf5c551a46e25cccaa905d6 ;;
 *) return 1 ;;
 esac || return 1
 segment "$R/native.bin" 56 8 7a4463a978ae7b6e7b46254898b1aa3e || return 1
 scene_frame || return 1
 # Initial and final captured source-style must match the exact settings pair.
 segment "$R/native.bin" 10592 4 "$SOURCE_WIRE_HASH" || return 1
 segment "$R/native.bin" 21164 4 "$SOURCE_WIRE_HASH" || return 1
 segment "$R/native.bin" 64 10516 "$origin" || return 1
 segment "$R/native.bin" 10636 10516 "$target" || return 1
 "$BB" dd if="$R/native.bin" of="$R/native-body.bin" bs=1 skip=10636 count=8732 2>/dev/null || return 1
 [ "$("$BB" wc -c <"$R/native-body.bin")" -eq 8732 ]
}
native_read() {
 if [ "$1" = cold ]; then
  "$P/native-apply.elf" >"$R/native.bin" || return 1
  native_frame 1 0 eede44c89454378700edf2acc6ee3aea eede44c89454378700edf2acc6ee3aea
 else
  "$P/native-restore.elf" >"$R/native.bin" || return 1
  native_frame 2 0 bb5370076bf3c6fbb3f5a0a6e21fd187 bb5370076bf3c6fbb3f5a0a6e21fd187
 fi
}
ui_frame() {
 local address=$1 n=$2 before=$3 after=$4 mode=$5
 [ "$("$BB" wc -c <"$R/ui.bin")" -eq "$((32+2*n))" ] || return 1
 # Helpers are fresh processes with stdin/out/err open. All 39 saved frames
 # used fd=3. An unexpected descriptor is rejected rather than inferred.
 case "$address:$n:$mode" in
 358520680:102:read) segment "$R/ui.bin" 0 32 afe85be7f1a0c51dfad587f853881c91 ;;
 358520680:102:write) segment "$R/ui.bin" 0 32 d5bdfd191544c88199cbeddd1d3ee224 ;;
 358511416:8:read) segment "$R/ui.bin" 0 32 46e944090eeb95b4f57470b4db0e6084 ;;
 358511416:8:write) segment "$R/ui.bin" 0 32 77946a106577796812b64883acb73d1d ;;
 358520010:8:read) segment "$R/ui.bin" 0 32 dffe65de27b4fe4fdc97193ea6872c0d ;;
 358520010:8:write) segment "$R/ui.bin" 0 32 5c9be4ef9affa7b265a818859b5244e1 ;;
 362841600:200:read) segment "$R/ui.bin" 0 32 231fe369440fd8517cbea1f8360f9ed7 ;;
 362841600:200:write) segment "$R/ui.bin" 0 32 2c1dea1efc5cab6b2a85ed12f6b8ccfe ;;
 360158336:4:read) segment "$R/ui.bin" 0 32 0f977fbf505e112c7122d3c6594636b3 ;;
 360158336:4:write) segment "$R/ui.bin" 0 32 9b84cdbc5e93c8ef01a015167eb5da6b ;;
 *) return 1 ;;
 esac || return 1
 segment "$R/ui.bin" 32 "$n" "$before" || return 1
 segment "$R/ui.bin" "$((32+n))" "$n" "$after"
}
capture_ui() {
 local index=$1
 if [ "$index" -gt 31 ]; then wanted=664358f5452713e6eb92435145cfd275; else wanted=2a0aa9cc2a8343cb7ad8b3774c96fc99; fi
 "$P/read-31.elf" >"$R/ui.bin" || return 1
 ui_frame 358520680 102 "$wanted" f5e502b5576c2ceb07f0f03afdede1f7 read || return 1
 "$BB" dd if="$R/ui.bin" bs=1 skip=32 count=102 2>/dev/null >>"$R/complete.bin" || return 1
 if [ "$index" -gt 32 ]; then wanted=2907d4bf7992b306e2ac8c68143f683a; else wanted=dbb82be9bad3287f9d80ea5f302e61dd; fi
 "$P/read-32.elf" >"$R/ui.bin" || return 1
 ui_frame 358511416 8 "$wanted" 7dea362b3fac8e00956a4952a3d4f474 read || return 1
 "$BB" dd if="$R/ui.bin" bs=1 skip=32 count=8 2>/dev/null >>"$R/complete.bin" || return 1
 if [ "$index" -gt 33 ]; then wanted=911ca82b323a74f864b4b0bb2ba5c188; else wanted=a5c4e4312060e835c1eb2675fd27c1da; fi
 "$P/read-33.elf" >"$R/ui.bin" || return 1
 ui_frame 358520010 8 "$wanted" 7dea362b3fac8e00956a4952a3d4f474 read || return 1
 "$BB" dd if="$R/ui.bin" bs=1 skip=32 count=8 2>/dev/null >>"$R/complete.bin" || return 1
 if [ "$index" -gt 34 ]; then wanted=f7233e3419c41a3dda28ace0cfa86226; else wanted=306846c640765d94af0618920e87793e; fi
 "$P/read-34.elf" >"$R/ui.bin" || return 1
 ui_frame 362841600 200 "$wanted" fbaf48ec981a5eecdb57b929fdd426e8 read || return 1
 "$BB" dd if="$R/ui.bin" bs=1 skip=32 count=200 2>/dev/null >>"$R/complete.bin" || return 1
 if [ "$index" -gt 35 ]; then wanted=4954933bb014e8444e8ebc529054d8d6; else wanted=7619bd799104e93fb139aefe07478756; fi
 "$P/read-35.elf" >"$R/ui.bin" || return 1
 ui_frame 360158336 4 "$wanted" f1d3ff8443297732862df21dc4e57262 read || return 1
 "$BB" dd if="$R/ui.bin" bs=1 skip=32 count=4 2>/dev/null >>"$R/complete.bin" || return 1
}
whole() {
 identity && settings || return 1
 if [ "$1" = 0 ]; then native_read cold; else native_read target; fi || return 1
 "$BB" cp "$R/native-body.bin" "$R/complete.bin" || return 1
 capture_ui "$1" || return 1
 case "$1" in
 0) file_ok "$R/complete.bin" 9054 6592d033c1113217c6bb5ec3d13f0e31 ;;
 31) file_ok "$R/complete.bin" 9054 b260d00c382e5a9638e31bdac279e7ac ;;
 32) file_ok "$R/complete.bin" 9054 9bd89d8fc875ddc3c23d43384808609e ;;
 33) file_ok "$R/complete.bin" 9054 853f0f543976ad17b5a4136be15fc79a ;;
 34) file_ok "$R/complete.bin" 9054 28963bde24436001da305cb588d37122 ;;
 35) file_ok "$R/complete.bin" 9054 3ee30734dd91287210c65a9e9c13be3e ;;
 36) file_ok "$R/complete.bin" 9054 42d400832f34fd16798de25ce748127c ;;
 *) return 1 ;;
 esac
}
PINNED_SETTINGS=
PINNED_SCENE=
PINNED_MODE=
READY=
COUNT=0
while [ "$COUNT" -lt 60 ]; do
 COUNT=$((COUNT+1))
 echo "CLASSIFY_ATTEMPT=$COUNT"
 "$BB" dd if=/proc/uptime bs=1 count=80 2>/dev/null || fail readiness-clock
 echo
 if whole 36; then PINNED_SETTINGS=$CURRENT_SETTINGS_HASH; PINNED_SCENE=$CURRENT_SCENE_HASH; PINNED_MODE=$CURRENT_MODE; if whole 36; then READY=TARGET; break; fi; fi
 PINNED_SETTINGS=
PINNED_SCENE=
PINNED_MODE=
 if whole 0; then PINNED_SETTINGS=$CURRENT_SETTINGS_HASH; PINNED_SCENE=$CURRENT_SCENE_HASH; PINNED_MODE=$CURRENT_MODE; if whole 0; then READY=COLD; break; fi; fi
 PINNED_SETTINGS=
PINNED_SCENE=
PINNED_MODE=
 echo "CLASSIFY=UNKNOWN_NO_WRITE"
 "$BB" usleep 250000 || fail readiness-sleep
done
[ -n "$READY" ] || fail unknown-state
echo "CLASSIFY=$READY"
"$BB" cp "$R/settings.txt" "$R/settings-before.txt" || fail record
if [ "$READY" = TARGET ]; then status already-complete; exit 0; fi
if [ "$MODE" = inspect ]; then status cold-ready; exit 0; fi
# All later failures leave this run directory for supervised inspection.
status pending-native
identity && settings || fail before-native
"$P/native-apply.elf" "--execute-fixed-native-probe-$PINNED_MODE" >"$R/native.bin" || fail native-execution
native_frame 1 1 eede44c89454378700edf2acc6ee3aea bb5370076bf3c6fbb3f5a0a6e21fd187 || fail native-frame
status verified-native
whole 31 || fail before-ui-31
status pending-ui-31
"$P/apply-31.elf" >"$R/ui.bin" || fail ui-31-execution
ui_frame 358520680 102 2a0aa9cc2a8343cb7ad8b3774c96fc99 664358f5452713e6eb92435145cfd275 write || fail ui-31-frame
status verified-ui-31
whole 32 || fail before-ui-32
status pending-ui-32
"$P/apply-32.elf" >"$R/ui.bin" || fail ui-32-execution
ui_frame 358511416 8 dbb82be9bad3287f9d80ea5f302e61dd 2907d4bf7992b306e2ac8c68143f683a write || fail ui-32-frame
status verified-ui-32
whole 33 || fail before-ui-33
status pending-ui-33
"$P/apply-33.elf" >"$R/ui.bin" || fail ui-33-execution
ui_frame 358520010 8 a5c4e4312060e835c1eb2675fd27c1da 911ca82b323a74f864b4b0bb2ba5c188 write || fail ui-33-frame
status verified-ui-33
whole 34 || fail before-ui-34
status pending-ui-34
"$P/apply-34.elf" >"$R/ui.bin" || fail ui-34-execution
ui_frame 362841600 200 306846c640765d94af0618920e87793e f7233e3419c41a3dda28ace0cfa86226 write || fail ui-34-frame
status verified-ui-34
whole 35 || fail before-ui-35
status pending-ui-35
"$P/apply-35.elf" >"$R/ui.bin" || fail ui-35-execution
ui_frame 360158336 4 7619bd799104e93fb139aefe07478756 4954933bb014e8444e8ebc529054d8d6 write || fail ui-35-frame
status verified-ui-35
whole 36 && whole 36 || fail final
"$BB" cp "$R/settings.txt" "$R/settings-after.txt" || fail final-record
status complete
exit 0
