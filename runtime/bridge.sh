#!/bin/ash
# startBTCore invokes this in the background; do not revive Recipe Lab AWB.
[ "$#" = 0 ] || exit 0
P=/setting/r3-simple-boot-20261128
BB=/bin/busybox
file_ok() {
 local f=$1 n=$2 want=$3 got
 [ -f "$f" ] && [ ! -L "$f" ] || return 1
 [ "$("$BB" wc -c <"$f")" -eq "$n" ] || return 1
 got=$("$BB" md5sum "$f") || return 1
 [ "${got%% *}" = "$want" ]
}
[ -d "$P" ] && [ ! -L "$P" ] || exit 20
[ -e "$P/enabled" ] || exit 0
file_ok "$P/enabled" 32 bb63f3c6c709d122a301e72b28b14b03 || exit 20
file_ok "$P/worker.sh" 11058 86bef73741b163822f444e93e51ca0b7 || exit 20
file_ok "$P/launch.elf" 764 5ad7def4de8f4440f01427954ae11777 || exit 20
exec "$P/launch.elf" 3<&- 9<&- </dev/null >/dev/null 2>&1
