#!/bin/ash
# Fixed entry only, called under launcher flock inherited on fd9.
# No automatic selection messages, arbitrary paths, bootID lock, or permanent claim.
[ "$#" = 0 ] || exit 20
P=/setting/r3-simple-boot-20261128
W=/tmp_bt/r3-simple-boot-20261128
BB=/bin/busybox
TOKEN=R3_SIMPLE_BOOT_RUNTIME_20261128
umask 077
trap '' HUP
[ -e /proc/$$/fd/9 ] || exit 21
ulimit -f 128 || exit 21
file_ok() {
 local path=$1 size=$2 wanted=$3 got count
 [ -f "$path" ] && [ ! -L "$path" ] || return 1
 count=$("$BB" wc -c <"$path") || return 1
 [ "$count" -eq "$size" ] || return 1
 got=$("$BB" md5sum "$path") || return 1
 [ "${got%% *}" = "$wanted" ]
}
[ -d "$P" ] && [ ! -L "$P" ] || exit 22
file_ok "$P/enabled" 32 bb63f3c6c709d122a301e72b28b14b03 || exit 0
file_ok "$P/native-apply.elf" 12916 fadfeb60bc75a059ef782479975950a8 || exit 24
file_ok "$P/native-restore.elf" 12916 f1efa38c6e76ff3b5d51ac8fa5b08ebf || exit 24
file_ok "$P/read-31.elf" 702 ffeca81627e66e55ce0582066659b239 || exit 24
file_ok "$P/apply-31.elf" 870 70a827f26edbdc60ff335d6a3d7e03c7 || exit 24
file_ok "$P/read-32.elf" 514 a83a0de64e0c1133ae3c329a00a7dba1 || exit 24
file_ok "$P/apply-32.elf" 680 87ba99f34ea44ebe4bdb410ac1ffb9be || exit 24
file_ok "$P/read-33.elf" 514 d3a1c29095d883f8d529be9f4f4b566e || exit 24
file_ok "$P/apply-33.elf" 680 0ef0f2e6d88dfaa3236b2855e9f5af3e || exit 24
file_ok "$P/read-34.elf" 896 ad8f1dbc26a4c79f6179eda7961cfb8c || exit 24
file_ok "$P/apply-34.elf" 1064 dcff6ce0e19efd74bb3f7837f47542df || exit 24
file_ok "$P/read-35.elf" 504 57dba8c037fd2e7e1fbef93338fefb59 || exit 24
file_ok "$P/apply-35.elf" 672 2b9cadb9a0ea9158bbf6a1dbc1be234e || exit 24
file_ok "$P/settings.expected" 406 ebabc28eb19a06f3f6653e690353cd67 || exit 24
file_ok "$P/runner.sh" 14125 b698fc6cd7ab058f3643a5c72fc6f97a || exit 24
if [ ! -e "$W" ] && [ ! -L "$W" ]; then
 "$BB" mkdir -m 700 "$W" || exit 23
 echo "$TOKEN" >"$W/owner" || exit 23
fi
[ -d "$W" ] && [ ! -L "$W" ] || exit 23
[ -f "$W/owner" ] && [ ! -L "$W/owner" ] || exit 23
[ "$("$BB" cat "$W/owner")" = "$TOKEN" ] || exit 23
for f in "$W"/* "$W"/.[!.]* "$W"/..?*; do
 [ ! -e "$f" ] && [ ! -L "$f" ] && continue
 case "${f##*/}" in owner|pkg|run|previous|result) ;; *) exit 23 ;; esac
 [ ! -L "$f" ] || exit 23
done
for d in pkg run previous; do
 if [ ! -e "$W/$d" ] && [ ! -L "$W/$d" ]; then "$BB" mkdir -m 700 "$W/$d" || exit 23; fi
 [ -d "$W/$d" ] && [ ! -L "$W/$d" ] || exit 23
done
for f in "$W/pkg"/* "$W/pkg"/.[!.]* "$W/pkg"/..?*; do
 [ ! -e "$f" ] && [ ! -L "$f" ] && continue
 case "${f##*/}" in native-apply.elf|native-restore.elf|read-31.elf|apply-31.elf|read-32.elf|apply-32.elf|read-33.elf|apply-33.elf|read-34.elf|apply-34.elf|read-35.elf|apply-35.elf|settings.expected|runner.sh) ;; *) exit 25 ;; esac
 [ -f "$f" ] && [ ! -L "$f" ] || exit 25
done
if [ -e "$W/pkg/native-apply.elf" ] || [ -L "$W/pkg/native-apply.elf" ]; then
 file_ok "$W/pkg/native-apply.elf" 12916 fadfeb60bc75a059ef782479975950a8 || exit 25
else
 "$BB" cp "$P/native-apply.elf" "$W/pkg/native-apply.elf" || exit 25
 file_ok "$W/pkg/native-apply.elf" 12916 fadfeb60bc75a059ef782479975950a8 || exit 25
fi
"$BB" chmod 700 "$W/pkg/native-apply.elf" || exit 25
if [ -e "$W/pkg/native-restore.elf" ] || [ -L "$W/pkg/native-restore.elf" ]; then
 file_ok "$W/pkg/native-restore.elf" 12916 f1efa38c6e76ff3b5d51ac8fa5b08ebf || exit 25
else
 "$BB" cp "$P/native-restore.elf" "$W/pkg/native-restore.elf" || exit 25
 file_ok "$W/pkg/native-restore.elf" 12916 f1efa38c6e76ff3b5d51ac8fa5b08ebf || exit 25
fi
"$BB" chmod 700 "$W/pkg/native-restore.elf" || exit 25
if [ -e "$W/pkg/read-31.elf" ] || [ -L "$W/pkg/read-31.elf" ]; then
 file_ok "$W/pkg/read-31.elf" 702 ffeca81627e66e55ce0582066659b239 || exit 25
else
 "$BB" cp "$P/read-31.elf" "$W/pkg/read-31.elf" || exit 25
 file_ok "$W/pkg/read-31.elf" 702 ffeca81627e66e55ce0582066659b239 || exit 25
fi
"$BB" chmod 700 "$W/pkg/read-31.elf" || exit 25
if [ -e "$W/pkg/apply-31.elf" ] || [ -L "$W/pkg/apply-31.elf" ]; then
 file_ok "$W/pkg/apply-31.elf" 870 70a827f26edbdc60ff335d6a3d7e03c7 || exit 25
else
 "$BB" cp "$P/apply-31.elf" "$W/pkg/apply-31.elf" || exit 25
 file_ok "$W/pkg/apply-31.elf" 870 70a827f26edbdc60ff335d6a3d7e03c7 || exit 25
fi
"$BB" chmod 700 "$W/pkg/apply-31.elf" || exit 25
if [ -e "$W/pkg/read-32.elf" ] || [ -L "$W/pkg/read-32.elf" ]; then
 file_ok "$W/pkg/read-32.elf" 514 a83a0de64e0c1133ae3c329a00a7dba1 || exit 25
else
 "$BB" cp "$P/read-32.elf" "$W/pkg/read-32.elf" || exit 25
 file_ok "$W/pkg/read-32.elf" 514 a83a0de64e0c1133ae3c329a00a7dba1 || exit 25
fi
"$BB" chmod 700 "$W/pkg/read-32.elf" || exit 25
if [ -e "$W/pkg/apply-32.elf" ] || [ -L "$W/pkg/apply-32.elf" ]; then
 file_ok "$W/pkg/apply-32.elf" 680 87ba99f34ea44ebe4bdb410ac1ffb9be || exit 25
else
 "$BB" cp "$P/apply-32.elf" "$W/pkg/apply-32.elf" || exit 25
 file_ok "$W/pkg/apply-32.elf" 680 87ba99f34ea44ebe4bdb410ac1ffb9be || exit 25
fi
"$BB" chmod 700 "$W/pkg/apply-32.elf" || exit 25
if [ -e "$W/pkg/read-33.elf" ] || [ -L "$W/pkg/read-33.elf" ]; then
 file_ok "$W/pkg/read-33.elf" 514 d3a1c29095d883f8d529be9f4f4b566e || exit 25
else
 "$BB" cp "$P/read-33.elf" "$W/pkg/read-33.elf" || exit 25
 file_ok "$W/pkg/read-33.elf" 514 d3a1c29095d883f8d529be9f4f4b566e || exit 25
fi
"$BB" chmod 700 "$W/pkg/read-33.elf" || exit 25
if [ -e "$W/pkg/apply-33.elf" ] || [ -L "$W/pkg/apply-33.elf" ]; then
 file_ok "$W/pkg/apply-33.elf" 680 0ef0f2e6d88dfaa3236b2855e9f5af3e || exit 25
else
 "$BB" cp "$P/apply-33.elf" "$W/pkg/apply-33.elf" || exit 25
 file_ok "$W/pkg/apply-33.elf" 680 0ef0f2e6d88dfaa3236b2855e9f5af3e || exit 25
fi
"$BB" chmod 700 "$W/pkg/apply-33.elf" || exit 25
if [ -e "$W/pkg/read-34.elf" ] || [ -L "$W/pkg/read-34.elf" ]; then
 file_ok "$W/pkg/read-34.elf" 896 ad8f1dbc26a4c79f6179eda7961cfb8c || exit 25
else
 "$BB" cp "$P/read-34.elf" "$W/pkg/read-34.elf" || exit 25
 file_ok "$W/pkg/read-34.elf" 896 ad8f1dbc26a4c79f6179eda7961cfb8c || exit 25
fi
"$BB" chmod 700 "$W/pkg/read-34.elf" || exit 25
if [ -e "$W/pkg/apply-34.elf" ] || [ -L "$W/pkg/apply-34.elf" ]; then
 file_ok "$W/pkg/apply-34.elf" 1064 dcff6ce0e19efd74bb3f7837f47542df || exit 25
else
 "$BB" cp "$P/apply-34.elf" "$W/pkg/apply-34.elf" || exit 25
 file_ok "$W/pkg/apply-34.elf" 1064 dcff6ce0e19efd74bb3f7837f47542df || exit 25
fi
"$BB" chmod 700 "$W/pkg/apply-34.elf" || exit 25
if [ -e "$W/pkg/read-35.elf" ] || [ -L "$W/pkg/read-35.elf" ]; then
 file_ok "$W/pkg/read-35.elf" 504 57dba8c037fd2e7e1fbef93338fefb59 || exit 25
else
 "$BB" cp "$P/read-35.elf" "$W/pkg/read-35.elf" || exit 25
 file_ok "$W/pkg/read-35.elf" 504 57dba8c037fd2e7e1fbef93338fefb59 || exit 25
fi
"$BB" chmod 700 "$W/pkg/read-35.elf" || exit 25
if [ -e "$W/pkg/apply-35.elf" ] || [ -L "$W/pkg/apply-35.elf" ]; then
 file_ok "$W/pkg/apply-35.elf" 672 2b9cadb9a0ea9158bbf6a1dbc1be234e || exit 25
else
 "$BB" cp "$P/apply-35.elf" "$W/pkg/apply-35.elf" || exit 25
 file_ok "$W/pkg/apply-35.elf" 672 2b9cadb9a0ea9158bbf6a1dbc1be234e || exit 25
fi
"$BB" chmod 700 "$W/pkg/apply-35.elf" || exit 25
if [ -e "$W/pkg/settings.expected" ] || [ -L "$W/pkg/settings.expected" ]; then
 file_ok "$W/pkg/settings.expected" 406 ebabc28eb19a06f3f6653e690353cd67 || exit 25
else
 "$BB" cp "$P/settings.expected" "$W/pkg/settings.expected" || exit 25
 file_ok "$W/pkg/settings.expected" 406 ebabc28eb19a06f3f6653e690353cd67 || exit 25
fi
"$BB" chmod 700 "$W/pkg/settings.expected" || exit 25
if [ -e "$W/pkg/runner.sh" ] || [ -L "$W/pkg/runner.sh" ]; then
 file_ok "$W/pkg/runner.sh" 14125 b698fc6cd7ab058f3643a5c72fc6f97a || exit 25
else
 "$BB" cp "$P/runner.sh" "$W/pkg/runner.sh" || exit 25
 file_ok "$W/pkg/runner.sh" 14125 b698fc6cd7ab058f3643a5c72fc6f97a || exit 25
fi
"$BB" chmod 700 "$W/pkg/runner.sh" || exit 25
# Two bounded output generations. Never recurse or delete unknown files.
outputs='log.txt status boot-id settings.txt settings-before.txt settings-after.txt segment.bin native.bin native-body.bin ui.bin complete.bin'
check_outputs() {
 local dir=$1 f name limit count
 for f in "$dir"/* "$dir"/.[!.]* "$dir"/..?*; do
  [ ! -e "$f" ] && [ ! -L "$f" ] && continue
  [ -f "$f" ] && [ ! -L "$f" ] || return 1
  name=${f##*/}
  case "$name" in
   log.txt) limit=65536 ;; status) limit=128 ;; boot-id) limit=80 ;;
   settings.txt|settings-before.txt|settings-after.txt) limit=406 ;;
   segment.bin) limit=10516 ;; native.bin) limit=21208 ;; native-body.bin) limit=8732 ;;
   ui.bin) limit=432 ;; complete.bin) limit=9054 ;; *) return 1 ;;
  esac
  count=$("$BB" wc -c <"$f") || return 1
  [ "$count" -le "$limit" ] || return 1
 done
}
check_outputs "$W/run" && check_outputs "$W/previous" || exit 26
if [ -e "$W/result" ] || [ -L "$W/result" ]; then
 [ -f "$W/result" ] && [ ! -L "$W/result" ] || exit 26
 [ "$("$BB" wc -c <"$W/result")" -le 128 ] || exit 26
fi
for n in $outputs; do
 if [ -e "$W/previous/$n" ]; then "$BB" rm "$W/previous/$n" || exit 26; fi
 if [ -e "$W/run/$n" ]; then
  "$BB" cp "$W/run/$n" "$W/previous/$n" || exit 26
  a=$("$BB" md5sum "$W/run/$n") || exit 26
  b=$("$BB" md5sum "$W/previous/$n") || exit 26
  [ "${a%% *}" = "${b%% *}" ] || exit 26
  "$BB" rm "$W/run/$n" || exit 26
 fi
done
echo running >"$W/result" || exit 27
# All helpers retain fd9; it does not occupy their required first free fd3.
# Classification is from two current complete images, never last result/status.
/bin/ash "$W/pkg/runner.sh" apply
rc=$?
echo "exit $rc" >"$W/result" || exit 27
# Only this run's successful reconstruction can emit feedback. TARGET no-op
# returns already-complete and stays silent. Sound errors do not change rc.
if [ "$rc" = 0 ] && file_ok "$W/run/status" 9 c514939fdd61df26b103925a5122b356 && file_ok "$W/run/complete.bin" 9054 c38bce5c285625576f4e6da6bfcf5814; then
 (
# Stock focus tone, three requests maximum. Called only after verified restore.
# Respects the user's Audio Signals setting; never changes it.
completion_tone() {
 local tone_hash tone_i tone_pid tone_n tone_rc tone_time tone_rest
 [ -f /usr/bin/testcmd.elf ] && [ ! -L /usr/bin/testcmd.elf ] || return 0
 tone_hash=$("$BB" md5sum /usr/bin/testcmd.elf) || return 0
 [ "${tone_hash%% *}" = 06d8dfbacdb9fd23b73734ba076c6bea ] || return 0
 tone_i=1
 while [ "$tone_i" -le 3 ]; do
  if read tone_time tone_rest </proc/uptime; then echo "SOUND_REQUEST=$tone_i UPTIME=$tone_time"; fi
  /usr/bin/testcmd.elf --sync 0x83014b 0x11004003 0x1 0x6 0x0 0x1 0x7 0x5 0x1 0x8 0x12005002 0x1 0x100 0x5 3<&- 9<&- </dev/null >/dev/null 2>&1 &
  tone_pid=$!
  tone_n=0
  while kill -0 "$tone_pid" 2>/dev/null && [ "$tone_n" -lt 50 ]; do
   "$BB" usleep 100000 || break
   tone_n=$((tone_n+1))
  done
  if kill -0 "$tone_pid" 2>/dev/null; then
   echo "SOUND_TIMEOUT=$tone_i"
   kill -KILL "$tone_pid" 2>/dev/null || :
   wait "$tone_pid" 2>/dev/null || :
   return 0
  fi
  if wait "$tone_pid"; then tone_rc=0; else tone_rc=$?; fi
  echo "SOUND_REQUEST_RC=$tone_rc INDEX=$tone_i"
  [ "$tone_rc" = 0 ] || return 0
  if [ "$tone_i" -lt 3 ]; then "$BB" usleep 350000 || return 0; fi
  tone_i=$((tone_i+1))
 done
 return 0
}

completion_tone
 ) >>"$W/run/log.txt" 2>&1
fi
exit "$rc"
