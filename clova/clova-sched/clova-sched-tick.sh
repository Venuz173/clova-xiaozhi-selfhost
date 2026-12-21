#!/bin/sh
# Runs every minute from crond. Keeps /tmp/clova-times (the UTC minutes at which a reminder is due:
# prayer times, sahur, imsak, dzikir), fetched from the server twice an hour, and presses the
# Action button when the current minute is one of them. Every minute it also asks whether a family
# message from Telegram is waiting (/clova/inbox answers 1 or 0) and presses for it. The server
# decides what to say once Clova connects. The URL (with the server's secret path) lives only on the device:
#   /etc/xiaozhi/clova-sched.url   e.g. http://IP_VPS/PATH_RAHASIA/clova/schedule
F=/tmp/clova-times
URL_FILE=/etc/xiaozhi/clova-sched.url
LOG=/tmp/clova-sched.log

now=$(date -u +%H:%M)
min=${now#*:}
mac=$(cat /sys/class/net/wlan0/address 2>/dev/null)
if [ ! -s "$F" ] || [ "$min" = "07" ] || [ "$min" = "37" ]; then
  if [ -s "$URL_FILE" ]; then
    url=$(head -n1 "$URL_FILE")
    if wget -q -T 15 -t 2 -O "$F.new" --header "Device-Id: $mac" "$url?mac=$mac" 2>/dev/null \
       && ! grep -qvE '^[0-2][0-9]:[0-5][0-9]$' "$F.new"; then
      mv "$F.new" "$F"
    else
      rm -f "$F.new"
      echo "$(date -u '+%F %T') UTC schedule fetch failed, keeping the old list" >> "$LOG"
    fi
  fi
fi

if grep -qx "$now" "$F" 2>/dev/null; then
  /usr/local/bin/clova-press-action.sh
elif [ -s "$URL_FILE" ]; then
  inbox=$(head -n1 "$URL_FILE"); inbox="${inbox%/schedule}/inbox"
  if [ "$(wget -q -T 10 -t 1 -O - --header "Device-Id: $mac" "$inbox?mac=$mac" 2>/dev/null)" = "1" ]; then
    /usr/local/bin/clova-press-action.sh
  fi
fi

# keep the log short
[ -f "$LOG" ] && [ "$(wc -l < "$LOG")" -gt 300 ] && tail -n 100 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
exit 0
