# Jadwal dzikir pagi dan petang di Clova

Server tidak bisa menghubungi Clova lebih dulu: Clova baru tersambung setelah kata "Alexa" atau tombol
Action. Folder ini memasang `crond` (busybox) di Clova yang "menekan" tombol Action pukul 06.00 dan
17.00 WIB. Begitu Clova tersambung di jendela jadwal itu, server (`SCHEDULE` di
`server/overrides/clova_audio.py`, dipanggil dari `helloHandle.py`) langsung memutar rekaman dzikir,
sekali per hari.

| Berkas | Tujuan di Clova |
|---|---|
| `clova-press-action.sh` | `/usr/local/bin/clova-press-action.sh` (menulis event tombol 114 ke `/dev/input/event0`) |
| `root.crontab` | `/etc/crontabs/root` (jam Clova memakai UTC: 23:00 dan 10:00 UTC) |
| `S90clova-sched` | `/etc/init.d/S90clova-sched` (menyalakan `crond` saat boot) |

Pasang (dari laptop, Clova tanpa sftp):

```sh
ssh root@IP_CLOVA 'cat > /usr/local/bin/clova-press-action.sh' < clova-press-action.sh
ssh root@IP_CLOVA 'mkdir -p /etc/crontabs && cat > /etc/crontabs/root' < root.crontab
ssh root@IP_CLOVA 'cat > /etc/init.d/S90clova-sched' < S90clova-sched
ssh root@IP_CLOVA 'chmod 755 /usr/local/bin/clova-press-action.sh /etc/init.d/S90clova-sched; chmod 600 /etc/crontabs/root; /etc/init.d/S90clova-sched start'
```

Uji tombol: `ssh root@IP_CLOVA /usr/local/bin/clova-press-action.sh` (Clova mulai mendengarkan).
Lepas: `rm /etc/init.d/S90clova-sched /etc/crontabs/root /usr/local/bin/clova-press-action.sh; killall crond`.

Catatan: busybox di Clova 32-bit, jadi event ditulis dalam format 16 byte, utuh dalam satu tulisan.
