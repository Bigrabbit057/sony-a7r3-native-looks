#!/bin/ash
# R3 UI v8 bootstrap; original color bridge preserved byte-for-byte.
[ "$#" = 0 ] || exit 0
P=/setting/r3-five-boot-20261211
BB=/bin/busybox
file_ok() {
 local f=$1 n=$2 want=$3 got
 [ -f "$f" ] && [ ! -L "$f" ] || return 1
 [ "$("$BB" wc -c <"$f")" -eq "$n" ] || return 1
 got=$("$BB" md5sum "$f") || return 1
 [ "${got%% *}" = "$want" ]
}

[ -d "$P" ] && [ ! -L "$P" ] || exit 20
file_ok "$P/legacy-cs.sh" 702 3fec12e816a93584d3bacc5c6894da4a || exit 20
/bin/ash "$P/legacy-cs.sh" 3<&- 8<&- 9<&- </dev/null >/dev/null 2>&1
rc=$?
[ "$rc" = 0 ] || exit "$rc"
file_ok "$P/enabled" 23 7c06ecd530f398251ac8aa3a512c99e3 || exit 0
file_ok "$P/worker.sh" 5218 9078914e735fe060177cd934ec3df71b || exit 21
file_ok "$P/launch.elf" 1120 04aa6f7addd5bba176106456c0c100a5 || exit 21
exec "$P/launch.elf" 3<&- 8<&- 9<&- </dev/null >/dev/null 2>&1
