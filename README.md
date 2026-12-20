# Clova ON+ + Server Xiaozhi Sendiri (OpenAI + Edge TTS)

Catatan dan file konfigurasi untuk menjalankan speaker **NAVER/LINE Clova ON+** (Amlogic A113X) sebagai asisten suara berbahasa Indonesia. Speakernya memakai firmware [Clova Xiaozhi Edition](https://github.com/bapul-droid/clova-genius) dan tersambung ke **server Xiaozhi yang di-host sendiri** di VPS, bukan ke xiaozhi.me.

Isi repo ini adalah **override** dan konfigurasi yang dipasang di atas [xiaozhi-esp32-server](https://github.com/xinnan-tech/xiaozhi-esp32-server) v0.9.4 (varian fork "s20fe"). Server aslinya tidak disertakan.

## Arsitektur

```
Clova ON+ ──websocket──> nginx (path rahasia + allowlist Device-Id) ──> xiaozhi-server (Docker, localhost)
                                                                          ├─ VAD   : SileroVAD
                                                                          ├─ ASR   : OpenAI gpt-4o-mini-transcribe
                                                                          ├─ LLM   : OpenAI (reasoning dimatikan)
                                                                          ├─ TTS   : Edge TTS (gratis)
                                                                          └─ Intent: function_call (alat bawaan Clova)
```

## Fitur

- **Bahasa Indonesia saja.** Prompt melarang aksara Arab dan kalimat bahasa Inggris, supaya mesin suara tidak tersendat.
- **Mode cerita untuk anak.** Kisah nabi, sahabat, dan cerita hikmah sekitar 5 menit (6 babak, ~90 kalimat pendek), mengikuti Al-Quran, hadits shahih, dan sirah, tanpa mengarang kejadian.
- **Lafal "Allah" diperbaiki.** Suara Edge membaca "Allah" sebagai "Alah". `edge_trim.py` mengganti ejaan sebelum dibacakan: "llah" setelah a/u menjadi tebal (Allah, Subhanallah, Rasulullah, shallallahu), sedangkan setelah i tetap tipis (Bismillah, Alhamdulillah). Ejaannya diatur lewat `allah_spelling`.
- **Kontrol perangkat lewat suara.** Dengan `Intent: function_call`, AI bisa memakai alat MCP bawaan firmware Clova: volume, Bluetooth, dan media. Contoh: "Alexa, kecilkan volume".
- **Putar murottal dan podcast lewat suara.** `clova_audio.py` menambah alat `play_audio` dan `stop_audio`. Murottal per surat diambil dari [mp3quran.net](https://mp3quran.net) (246 qari, bawaan Mishary Alafasi), sedangkan kajian dicari lebih dulu di daftar feed favorit (`FAVORITE_FEEDS`: Kumpulan Dakwah Sunnah, Firanda Andirja Official, Kajian Khalid Basalamah, Podcast Dakwah Sunnah, Radio Rodja, sekitar 9.000 episode) lalu lewat Apple Podcasts bila nama ustadznya tidak ada di sana. "Putar kajian" tanpa nama memutar episode terbaru dari Ustadz Firanda Andirja, Khalid Basalamah, Syafiq Riza Basalamah atau Radio Rodja. Contoh: "Alexa, putar surat Yasin suara Sudais", "Alexa, putar kajian Ustadz Firanda tentang tauhid", "Alexa, berhenti". Audio dialirkan oleh pemutar bawaan server, dijeda saat ada pertanyaan, lalu lanjut lagi, dan tidak menyambung ke lagu terkait. YouTube tidak didukung karena YouTube menolak unduhan dari IP data center.
- **Dzikir pagi dan petang terjadwal.** Pukul 06.00 dan 17.00 WIB, cron di Clova menekan tombol Action dan server langsung memutar dzikir pagi/petang (bawaan: Zain Abu Kautsar), sekali per hari. Lihat [clova/clova-sched](clova/clova-sched/README.md).
- **Respons cepat.** `reasoning_effort: none` untuk api.openai.com membuat token pertama keluar 2–3 detik lebih cepat.
- **Aman.** Port server hanya di localhost. nginx memakai path rahasia dan hanya menerima Device-Id Clova milik sendiri.

## Isi repo

| Path | Fungsi |
|---|---|
| `server/docker-compose.yml`, `server/Dockerfile` | Build dan jalankan server, dengan file override di-mount read-only |
| `server/data-config.example.yaml` | Contoh konfigurasi (API key dan alamat dikosongkan) |
| `server/clova-template.txt` | Template prompt sistem pengganti template bawaan berbahasa Cina |
| `server/overrides/edge_trim.py` | Provider Edge TTS: pangkas jeda hening, tolak audio terpotong, perbaikan lafal Allah, kecepatan (`rate`) |
| `server/overrides/clova_audio.py` | Plugin putar murottal (mp3quran.net) dan podcast (Apple Podcasts + RSS) |
| `server/overrides/openai.py` | Mematikan reasoning untuk api.openai.com |
| `server/overrides/base.py` | Pipeline TTS dengan prefetch 3 kalimat sekaligus (urutan tetap) |
| `server/overrides/audioRateController.py`, `sendAudioHandle.py` | Kirim audio 0,8 detik lebih awal (`CLOVA_AUDIO_LEAD_MS`) sebagai cadangan jaringan |
| `server/overrides/helloHandle.py` | Audio keluar memakai sample rate server (24 kHz), sedangkan audio masuk tetap 16 kHz |
| `nginx/` | Snippet path rahasia dan allowlist Device-Id |
| `prompt/clova-prompt-id.txt` | Prompt Clova berbahasa Indonesia, termasuk mode cerita |
| `diagnostics/` | Pemantau buffer audio di Clova dan skrip uji latensi atau panjang cerita |

## Cara pasang (ringkas)

1. Siapkan source xiaozhi-esp32-server v0.9.4 di `server/server/`. `Dockerfile` menyalin folder itu.
2. Salin `server/data-config.example.yaml` menjadi `server/data-config.yaml`. Isi API key OpenAI di dua tempat dan ganti `IP_VPS` serta `PATH_RAHASIA`. Atur izin file agar container (uid 10001) bisa membacanya, misalnya `chown $USER:10001` dan `chmod 640`. Edit file ini di tempat (in place), jangan membuat ulang filenya.
3. Masukkan isi `prompt/clova-prompt-id.txt` ke bagian `prompt: |` di config.
4. `docker compose up -d --build` di folder `server/`.
5. Pasang `nginx/xiaozhi-map.conf` di `/etc/nginx/conf.d/`, lalu include `nginx/xiaozhi.conf` di blok server. Ganti MAC dan path rahasia, lalu `nginx -t && systemctl reload nginx`.
6. Di installer Clova, isi OTA URL `http://IP_VPS/PATH_RAHASIA/ota/`.

## Pelajaran penting: audio Clova "berebet"

Gejalanya: suara di Clova putus-putus, padahal lancar saat memakai xiaozhi.me, dan rekaman audio dari server terdengar lancar di laptop.

**Penyebab:** fork server ini memakai bitrate Opus bawaan **160 kbps** (disetel untuk musik). Pemutar di firmware Clova hanya punya buffer ALSA 100 ms (`aplay -B 100000`) dan tidak sanggup memproses paket sebesar itu. Data dari jaringan tiba tepat waktu, tetapi buffer pemutar sering kosong (XRUN).

**Solusi:** `OPUS_BITRATE=32000` di `docker-compose.yml`. Ukuran paket turun dari sekitar 1.200 byte menjadi 245 byte. Hasil ukur di perangkat: buffer kosong 64 kali dalam satu cerita sebelum diperbaiki, dan 0 kali dalam ~112 detik bicara sesudahnya.

**Cara mendiagnosis:** jangan menebak dari sisi server. Aktifkan SSH Maintenance di installer Clova, lalu jalankan `diagnostics/clova-audio-monitor.sh` di Clova. Skrip ini membaca `/proc/asound/card0/pcm0p/sub0/status` (state RUNNING atau XRUN, isi buffer) dan byte yang diterima `wlan0` sekitar 25 kali per detik:

```sh
ssh root@IP_CLOVA 'cat > /tmp/mon.sh' < diagnostics/clova-audio-monitor.sh
ssh root@IP_CLOVA 'sh /tmp/mon.sh 180' > mon.txt   # ngobrol dengan Clova selama 3 menit
```

Kalau ada XRUN padahal byte jaringan tetap bertambah, masalahnya ada di cara perangkat memproses audio, bukan di jaringan.

Perbaikan lain yang dicoba (aman dibiarkan, tapi bukan penyebab utama): memangkas jeda hening Edge (~1 detik antarkalimat), mengirim audio 0,8 detik lebih awal, dan downlink 24 kHz.

## Catatan Edge TTS

- Suara bahasa Indonesia asli hanya `id-ID-ArdiNeural` (laki-laki) dan `id-ID-GadisNeural` (perempuan).
- Suara multibahasa seperti `en-US-BrianMultilingualNeural` juga bisa berbahasa Indonesia, dengan sedikit logat asing.
- `rate: "-25%"` membuat suara lebih pelan, cocok untuk anak.

## Lisensi

File override diturunkan dari [xiaozhi-esp32-server](https://github.com/xinnan-tech/xiaozhi-esp32-server) (MIT License, © xinnan-tech) dan tetap mengikuti lisensinya. File lain di repo ini juga berlisensi MIT, lihat `LICENSE`.
