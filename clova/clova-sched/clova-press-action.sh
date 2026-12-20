#!/bin/sh
# Press Clova's Action button once, as a finger would: the xiaozhi client then opens a session and
# the server plays whatever is scheduled for this time (dzikir pagi/petang). Writing an input_event
# to /dev/input/event0 reaches every reader of the device, the client included.
# Busybox here is a 32-bit program, so the kernel reads its writes as the 32-bit input_event: 8 bytes
# time (left zero, the kernel stamps it), u16 type, u16 code, s32 value. Key 114 is the Action ('o')
# button. Each write must carry whole events, so they are built in a file and written in one go.
KEYCODE=${KEYCODE:-114}
DEV=/dev/input/event0
LOG=/tmp/clova-sched.log
TMP=/tmp/clova-press.$$

oct() { printf '\\%03o' "$1"; }
ev() { # type code value
  printf '\000\000\000\000\000\000\000\000'
  printf "$(oct $1)\\000$(oct $(($2 & 255)))$(oct $(($2 >> 8)))$(oct $3)\\000\\000\\000"
}

{ ev 1 "$KEYCODE" 1; ev 0 0 0; } > "$TMP.down"
{ ev 1 "$KEYCODE" 0; ev 0 0 0; } > "$TMP.up"
dd if="$TMP.down" of="$DEV" bs=32 count=1 2>/dev/null
usleep 120000 2>/dev/null || sleep 1
dd if="$TMP.up" of="$DEV" bs=32 count=1 2>/dev/null
rm -f "$TMP.down" "$TMP.up"
echo "$(date -u '+%F %T') UTC pressed Action (key $KEYCODE)" >> "$LOG"
