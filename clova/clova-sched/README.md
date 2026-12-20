# Pengingat terjadwal di Clova (sholat, sahur, imsak, dzikir)

Server tidak bisa menghubungi Clova lebih dulu: Clova baru tersambung setelah kata "Alexa" atau tombol
Action. Folder ini memasang `crond` (busybox) di Clova yang menjalankan `clova-sched-tick.sh` setiap
menit:

1. Dua kali per jam (menit 07 dan 37), skrip mengambil daftar jam pengingat 24 jam ke depan dari
   server (`GET /PATH_RAHASIA/clova/schedule`, dalam UTC) ke `/tmp/clova-times`.
2. Kalau menit sekarang ada di daftar, skrip "menekan" tombol Action (`clova-press-action.sh`).
3. Clova tersambung, dan server (`on_hello` di `clova_audio.py`) mengucapkan atau memutar pengingat
   yang sedang jatuh waktu: sholat lima waktu (jadwal Kemenag sesuai lokasi), sahur dan imsak saat
   Ramadhan, dzikir pagi dan petang. Masing-masing sekali per hari.

| Berkas | Tujuan di Clova |
|---|---|
| `clova-sched-tick.sh` | `/usr/local/bin/clova-sched-tick.sh` |
| `clova-press-action.sh` | `/usr/local/bin/clova-press-action.sh` (event tombol 114 ke `/dev/input/event0`) |
| `root.crontab` | `/etc/crontabs/root` (`* * * * *`) |
| `S90clova-sched` | `/etc/init.d/S90clova-sched` (menyalakan `crond` saat boot) |
| *(buat sendiri)* | `/etc/xiaozhi/clova-sched.url` berisi `http://IP_VPS/PATH_RAHASIA/clova/schedule` |

Pasang (dari laptop, Clova tanpa sftp):

```sh
for f in clova-sched-tick.sh clova-press-action.sh; do ssh root@IP_CLOVA "cat > /usr/local/bin/$f" < $f; done
ssh root@IP_CLOVA 'mkdir -p /etc/crontabs && cat > /etc/crontabs/root' < root.crontab
ssh root@IP_CLOVA 'cat > /etc/init.d/S90clova-sched' < S90clova-sched
echo "http://IP_VPS/PATH_RAHASIA/clova/schedule" | ssh root@IP_CLOVA 'cat > /etc/xiaozhi/clova-sched.url'
ssh root@IP_CLOVA 'chmod 755 /usr/local/bin/clova-*.sh /etc/init.d/S90clova-sched; chmod 600 /etc/crontabs/root /etc/xiaozhi/clova-sched.url; /etc/init.d/S90clova-sched start'
```

Cek: `ssh root@IP_CLOVA 'cat /tmp/clova-times; tail /tmp/clova-sched.log'`.
Uji tombol: `ssh root@IP_CLOVA /usr/local/bin/clova-press-action.sh` (Clova mulai mendengarkan).
Lepas: `rm /etc/init.d/S90clova-sched /etc/crontabs/root /usr/local/bin/clova-*.sh /etc/xiaozhi/clova-sched.url; killall crond`.

Catatan: busybox di Clova 32-bit, jadi event ditulis dalam format 16 byte, utuh dalam satu tulisan.
Jam Clova memakai UTC; server yang mengubah jadwal WIB/WITA/WIT ke UTC.
