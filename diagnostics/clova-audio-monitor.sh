#!/bin/sh
# Read-only monitor: ALSA playback status + wlan rx bytes + TCP rx queue, every ~20 ms
S=/proc/asound/card0/pcm0p/sub0/status
end=$(( $(cut -d. -f1 /proc/uptime) + ${1:-150} ))
while [ $(cut -d. -f1 /proc/uptime) -lt $end ]; do
  t=$(cut -d" " -f1 /proc/uptime)
  st=$(awk '/^state/{s=$2}/^delay/{d=$3}/^avail /{a=$3}END{printf "%s %s %s",s,d,a}' $S 2>/dev/null)
  rx=$(awk '/wlan0/{sub(/.*wlan0:/,"");print $1}' /proc/net/dev)
  q=$(awk 'NR>1 && $4=="01" && $2 !~ /:0016$/ {printf "%s ", $5}' /proc/net/tcp)
  echo "$t ${st:-closed} $rx $q"
  usleep 20000 2>/dev/null || sleep 0.02
done
