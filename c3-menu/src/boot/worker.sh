#!/bin/ash
# Versioned UI loader; existing CC/RVP runtime remains the dependency.
[ "$#" = 0 ] || exit 20
[ -e /proc/$$/fd/8 ] || exit 21
P=/setting/r3-five-boot-20261211
R=/tmp_bt/r3ui-five-boot
BB=/bin/busybox
umask 077
trap '' HUP
ulimit -f 128 || exit 22
file_ok() {
 local f=$1 n=$2 want=$3 got
 [ -f "$f" ] && [ ! -L "$f" ] || return 1
 [ "$("$BB" wc -c <"$f")" -eq "$n" ] || return 1
 got=$("$BB" md5sum "$f") || return 1
 [ "${got%% *}" = "$want" ]
}

[ -d "$P" ] && [ ! -L "$P" ] || exit 23
file_ok "$P/enabled" 23 7c06ecd530f398251ac8aa3a512c99e3 || exit 0
file_ok /setting/r3-simple-boot-20261128/enabled 32 bb63f3c6c709d122a301e72b28b14b03 || exit 24
file_ok /tmp_bt/r3-simple-boot-20261128/run/complete.bin 9054 c38bce5c285625576f4e6da6bfcf5814 || exit 24
if ! file_ok /tmp_bt/r3-simple-boot-20261128/run/status 9 c514939fdd61df26b103925a5122b356; then
 file_ok /tmp_bt/r3-simple-boot-20261128/run/status 17 a1478e8f39ce0e25dd4e66d174b88d7a || exit 24
fi
[ -f /usr/lib/libObj.so ] && [ ! -L /usr/lib/libObj.so ] || exit 25
got=$("$BB" md5sum /usr/lib/libObj.so) || exit 25
[ "${got%% *}" = 67c29ab115c5309dbe3baf667b800eb5 ] || exit 25
[ -f /usr/lib/viewUnified2.so ] && [ ! -L /usr/lib/viewUnified2.so ] || exit 25
got=$("$BB" md5sum /usr/lib/viewUnified2.so) || exit 25
[ "${got%% *}" = 642ec1fe93e49f02fe19f4455bd429b8 ] || exit 25
[ -f /lib/libc-2.11.2.so ] && [ ! -L /lib/libc-2.11.2.so ] || exit 25
got=$("$BB" md5sum /lib/libc-2.11.2.so) || exit 25
[ "${got%% *}" = f25ec0ee09e9d63069c92e1d8d476893 ] || exit 25
[ -f /lib/libdl-2.11.2.so ] && [ ! -L /lib/libdl-2.11.2.so ] || exit 25
got=$("$BB" md5sum /lib/libdl-2.11.2.so) || exit 25
[ "${got%% *}" = c8f7a4214105ce91a31c63848bd730c3 ] || exit 25
[ -f /usr/share/app/style_cmn.uxc ] && [ ! -L /usr/share/app/style_cmn.uxc ] || exit 25
got=$("$BB" md5sum /usr/share/app/style_cmn.uxc) || exit 25
[ "${got%% *}" = f37a713054cbd9e1ef51fad41c67dcff ] || exit 25
[ -f /usr/share/app/lang_cmn.uxc ] && [ ! -L /usr/share/app/lang_cmn.uxc ] || exit 25
got=$("$BB" md5sum /usr/share/app/lang_cmn.uxc) || exit 25
[ "${got%% *}" = dbae69e03c9c8662acd3ab4bb349021d ] || exit 25
[ -f /usr/share/app/fontlist.dat ] && [ ! -L /usr/share/app/fontlist.dat ] || exit 25
got=$("$BB" md5sum /usr/share/app/fontlist.dat) || exit 25
[ "${got%% *}" = 03803d5ee95da82b5fe27f760438c231 ] || exit 25
if [ ! -e "$R" ] && [ ! -L "$R" ]; then "$BB" mkdir -m 700 "$R" || exit 26; fi
[ -d "$R" ] && [ ! -L "$R" ] || exit 26
for f in "$R"/* "$R"/.[!.]* "$R"/..?*; do
 [ ! -e "$f" ] && [ ! -L "$f" ] && continue
 [ -f "$f" ] && [ ! -L "$f" ] || exit 26
 case "${f##*/}" in ui.so|load.elf|status|started|backend.ko|control.elf|backend.log|backend-status|ui-status) ;; *) exit 26 ;; esac
done
if [ -e "$R/status" ]; then [ "$("$BB" wc -c <"$R/status")" -le 128 ] || exit 26; fi
# At most one attempt per cold boot. Never repeat an uncertain load.
if [ -e "$R/started" ]; then
 if [ "$(cat "$R/status")" = loaded ]; then exit 0; fi
 exit 29
fi
for name in r3_five_mvp r3_gamma_mvp r3_nc_backend; do
 [ ! -d /sys/module/$name ] || exit 29
done
file_ok "$P/ui.so" 17802 c4ba7c9708492b2001af8a25cdabfd8e || exit 27
if [ ! -e "$R/ui.so" ]; then "$BB" cp "$P/ui.so" "$R/ui.so" || exit 27; fi
file_ok "$R/ui.so" 17802 c4ba7c9708492b2001af8a25cdabfd8e || exit 27
file_ok "$P/load.elf" 17800 75f76e4da10059b095e274e75b1896e6 || exit 27
if [ ! -e "$R/load.elf" ]; then "$BB" cp "$P/load.elf" "$R/load.elf" || exit 27; fi
file_ok "$R/load.elf" 17800 75f76e4da10059b095e274e75b1896e6 || exit 27
file_ok "$P/backend.ko" 14072 9fccc9ee261d8d1dd71a5df06b5f6ff2 || exit 27
if [ ! -e "$R/backend.ko" ]; then "$BB" cp "$P/backend.ko" "$R/backend.ko" || exit 27; fi
file_ok "$R/backend.ko" 14072 9fccc9ee261d8d1dd71a5df06b5f6ff2 || exit 27
file_ok "$P/control.elf" 2139 ab35ae2acd0d9a843b1f6d4a8ae99f85 || exit 27
if [ ! -e "$R/control.elf" ]; then "$BB" cp "$P/control.elf" "$R/control.elf" || exit 27; fi
file_ok "$R/control.elf" 2139 ab35ae2acd0d9a843b1f6d4a8ae99f85 || exit 27
file_ok "$P/recipes.bin" 12336 279e0ea90cc4b49d43b3d77d661ddf0c || exit 27
if [ ! -e /tmp_bt/r3-five-looks.bin ] && [ ! -L /tmp_bt/r3-five-looks.bin ]; then
 "$BB" cp "$P/recipes.bin" /tmp_bt/r3-five-looks.bin || exit 27
fi
file_ok /tmp_bt/r3-five-looks.bin 12336 279e0ea90cc4b49d43b3d77d661ddf0c || exit 27
"$BB" chmod 700 "$R/load.elf" "$R/control.elf" || exit 28
echo attempt >"$R/started" || exit 28
echo checking >"$R/status" || exit 28
# The existing loader verifies kernel/firmware/CC-RVP pins and process maps.
# UI starts hidden and rejects selections while the backend is absent.
"$R/load.elf" 3<&- 9<&- </dev/null >"$R/ui-status" 2>&1
rc=$?
if [ "$rc" != 0 ]; then echo "ui-failed-$rc" >"$R/status"; exit "$rc"; fi
"$BB" insmod "$R/backend.ko" >"$R/backend.log" 2>&1
rc=$?
if [ "$rc" != 0 ]; then echo "backend-failed-$rc" >"$R/status"; exit "$rc"; fi
"$R/control.elf" status >"$R/backend-status"
rc=$?
if [ "$rc" != 0 ]; then echo "status-failed-$rc" >"$R/status"; exit 30; fi
read magic protocol error selected rest <"$R/backend-status"
if [ "$magic $protocol $error $selected" != "354c5631 00004c35 00000000 00000000" ]; then
 echo backend-not-off >"$R/status"; exit 30
fi
echo loaded >"$R/status"
exit 0
