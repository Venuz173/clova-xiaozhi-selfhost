<p align="center">
  <img src="assets/banner.svg" alt="Clova ON+ × Xiaozhi — asisten suara berbahasa Indonesia di server sendiri" width="100%">
</p>

<p align="center">
  <img alt="Perangkat" src="https://img.shields.io/badge/perangkat-Clova%20ON%2B%20(A113X)-0f5a43">
  <img alt="Server" src="https://img.shields.io/badge/xiaozhi--server-v0.9.4-2bd38f">
  <img alt="LLM" src="https://img.shields.io/badge/LLM-OpenAI-412991?logo=openai&logoColor=white">
  <img alt="TTS" src="https://img.shields.io/badge/TTS-OpenAI%20%2B%20Edge-0078D4">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white">
  <img alt="Bahasa" src="https://img.shields.io/badge/bahasa-Indonesia-red">
  <img alt="Jadwal" src="https://img.shields.io/badge/jadwal%20sholat-Kemenag-1b7f3b">
  <img alt="Lisensi" src="https://img.shields.io/badge/lisensi-MIT-yellow">
</p>

<p align="center">
  <a href="#-fitur">Fitur</a> •
  <a href="#%EF%B8%8F-perintah-suara">Perintah suara</a> •
  <a href="#-arsitektur">Arsitektur</a> •
  <a href="#-cara-pasang">Cara pasang</a> •
  <a href="#-pelajaran-audio-berebet">Audio berebet</a> •
  <a href="#%EF%B8%8F-isi-repo">Isi repo</a>
</p>

---

Speaker bekas **NAVER/LINE Clova ON+** dihidupkan lagi sebagai asisten suara keluarga berbahasa Indonesia. Speakernya memakai firmware [Clova Xiaozhi Edition](https://github.com/bapul-droid/clova-genius) dan tersambung ke **server Xiaozhi milik sendiri** di VPS, bukan ke xiaozhi.me. Otaknya OpenAI, suaranya Edge TTS.

Repo ini berisi **override dan konfigurasi** yang dipasang di atas [xiaozhi-esp32-server](https://github.com/xinnan-tech/xiaozhi-esp32-server) v0.9.4 (fork "s20fe"). Server aslinya tidak disertakan.

## ✨ Fitur

<table>
<tr>
<td width="50%" valign="top">

### 🕌 Murottal per surat
114 surat dari [mp3quran.net](https://mp3quran.net) dengan **246 qari**: Alafasi (bawaan), Sudais, Husary, Minshawi, Ghamdi, Muaiqly, Abdul Basit, Shuraim, dan lainnya. Nama qari dicocokkan walau ejaannya berbeda.

</td>
<td width="50%" valign="top">

### 🎧 Kajian sunnah
Feed favorit dicari lebih dulu (**±9.000 episode**): Ustadz Firanda Andirja, Khalid Basalamah, Syafiq Riza Basalamah, dan Radio Rodja. Kalau tidak ada di sana, baru dicari lewat Apple Podcasts. Judul dibacakan tanpa nomor episode dan gelar.

</td>
</tr>
<tr>
<td valign="top">

### 🕋 Pengingat sholat & Ramadhan
Masuk waktu **Subuh, Dzuhur, Ashar, Maghrib, Isya**, Clova langsung mengingatkan sesuai **jadwal Kemenag** di lokasi masing-masing (WIB/WITA/WIT). Saat **Ramadhan**: panggilan **sahur** 45 menit sebelum imsak, pengumuman **imsak**, dan **waktunya berbuka** saat Maghrib. Hari Jumat ada ajakan sholat Jumat. Ditambah **dzikir pagi (06.00) & petang (17.00)**.

</td>
<td valign="top">

### 📖 Mode cerita anak
Kisah nabi, sahabat, dan hikmah sekitar **5 menit** (~90 kalimat pendek dalam 6 bagian), dengan bahasa sederhana dan pertanyaan ringan untuk anak. Hanya bersumber dari Al-Quran, hadits shahih, dan sirah.

Dongeng dibacakan dari naskah di `server/dongeng/`: delapan dongeng Hans Christian Andersen yang diceritakan ulang untuk anak. Tambah file `.txt` baru untuk menambah dongeng. Dongeng tanpa naskah diceritakan oleh AI.

</td>
</tr>
<tr>
<td colspan="2" valign="top">

### 👨‍👩‍👧‍👦 Agenda keluarga & Google Calendar
Rutinitas harian per jenis hari (hari sekolah, Jum'at, Sabtu, Minggu) di satu file JSON, dengan jam tetap atau **relatif waktu sholat** (`maghrib+15`). Clova membacakan **ringkasan pagi** dan **agenda besok** pukul 21.00, lalu mengingatkan tiap kegiatan: bangun, berangkat sekolah, PR, olahraga, mengaji, membaca buku, jatah main game, dan tidur. Acara **Google Calendar** (lewat alamat rahasia iCal) ikut dibacakan dan diingatkan 15 menit sebelumnya, (bisa diatur agar acara di jam kerja dilewati). Saat **libur nasional** (kalender Google) atau acara seharian berjudul "libur", hari kerja memakai rutinitas akhir pekan.

</td>
</tr>
<tr>
<td colspan="2" valign="top">

### 📨 Pesan dari Telegram
Kirim **pesan suara** atau **tulisan** ke bot Telegram keluarga, dan Clova memutarnya di rumah dalam sekitar satu menit: pesan suara dengan suara pengirimnya sendiri, tulisan dibacakan ("Pesan dari Ayah: …"). Hanya akun Telegram yang diizinkan yang bisa mengirim, pesan di **jam tenang** ditahan sampai pagi, dan bot membalas saat pesan diputar atau kalau Clova sedang mati. Sebaliknya, anak-anak bisa bilang **"kirim pesan ke Abi"** (atau Umma) ke Clova: suara mereka sampai di Telegram orang tua sebagai pesan suara, lengkap dengan tulisannya.

</td>
</tr>
<tr>
<td valign="top">

### 🔊 Kontrol perangkat
`Intent: function_call` memberi AI akses ke alat MCP bawaan Clova: **volume, Bluetooth, jeda/lanjut/stop media**.

</td>
<td valign="top">

### 🗣️ Lafal "Allah" yang benar
Edge TTS membaca "Allah" sebagai "Alah". `edge_trim.py` menebalkan "llah" setelah a/u (*Allah, Subhanallah, Rasulullah*), dan tetap tipis setelah i (*Bismillah, Alhamdulillah*).

</td>
</tr>
<tr>
<td valign="top">

### ⚡ Respons cepat
`reasoning_effort: none` membuat token pertama keluar **2–3 detik lebih cepat**. TTS mengambil 3 kalimat sekaligus (prefetch) dengan urutan tetap.

</td>
<td valign="top">

### 🔒 Aman
Port server hanya terbuka di localhost. nginx memakai **path rahasia** dan **allowlist Device-Id**, jadi hanya Clova milik sendiri yang diterima.

</td>
</tr>
</table>

## 🎙️ Perintah suara

| Ucapkan | Yang terjadi |
|---|---|
| *"Alexa, putar surat Al-Mulk"* | Murottal Al-Mulk, suara Mishary Alafasi |
| *"Alexa, putar surat Yasin suara Sudais"* | Murottal Yasin, suara Abdurrahman As-Sudais |
| *"Alexa, putar kajian"* | Episode terbaru dari ustadz favorit atau Radio Rodja |
| *"Alexa, putar kajian Ustadz Firanda tentang tauhid"* | Episode Ustadz Firanda yang judulnya memuat "tauhid" |
| *"Alexa, putar Radio Rodja"* | Kajian Radio Rodja terbaru |
| *"Alexa"* lalu bertanya, saat audio diputar | Audio dijeda, Clova menjawab, lalu audio lanjut |
| Tekan tombol **Action** sekali | Murottal, kajian, atau dzikir berhenti total. Clova tidak mendengar "Alexa" selama audio berputar |
| *"Alexa, kecilkan volume"* / *"nyalakan Bluetooth"* | Alat bawaan Clova dijalankan |
| *"Alexa, jadwal sholat hari ini"* | Imsak (saat Ramadhan) dan lima waktu untuk lokasi speaker |
| *"Alexa, agenda hari ini apa?"* / *"…agenda besok"* | Rutinitas keluarga + acara Google Calendar |
| *"Alexa, ceritakan kisah Nabi Yunus"* | Cerita anak sekitar 5 menit |
| *"Alexa, ceritakan dongeng Itik Buruk Rupa"* / *"ada dongeng apa saja?"* | Dibacakan dari naskah di server |

> [!NOTE]
> YouTube tidak didukung: YouTube menolak unduhan dari IP data center ("Sign in to confirm you're not a bot"). Untuk YouTube, pakai Bluetooth dari HP.

## 🧭 Arsitektur

```mermaid
flowchart TB
    subgraph rumah["🏠 Rumah"]
        C["🔈 Clova ON+<br/>wake word 'Alexa'<br/>+ cron dzikir"]
    end
    subgraph vps["☁️ VPS"]
        N["🛡️ nginx<br/>path rahasia<br/>+ allowlist Device-Id"]
        subgraph docker["🐳 xiaozhi-server (localhost)"]
            direction LR
            V["VAD<br/>SileroVAD"] --> A["ASR<br/>gpt-4o-mini-transcribe"]
            A --> L["LLM<br/>OpenAI · function_call"]
            L --> T["TTS<br/>OpenAI · cedar<br/>cadangan: Edge"]
            L --> P["🎵 clova_audio<br/>play_audio / stop_audio"]
        end
    end
    subgraph src["🌐 Sumber audio"]
        direction LR
        Q["mp3quran.net"]
        R["Feed kajian RSS<br/>+ Apple Podcasts"]
    end
    C <-->|"websocket · Opus 32 kbps"| N
    N <--> V
    T -->|suara| C
    P -->|"stream ffmpeg"| C
    P -.-> Q
    P -.-> R
```

<details>
<summary><b>🔄 Alur satu permintaan "putar kajian"</b></summary>

```mermaid
sequenceDiagram
    autonumber
    actor U as 👤 Pengguna
    participant C as 🔈 Clova
    participant S as 🐳 Server
    participant O as 🤖 OpenAI
    participant F as 🌐 Feed RSS
    U->>C: "Alexa, putar kajian Ustadz Khalid"
    C->>S: audio Opus (websocket)
    S->>O: transkripsi + LLM
    O-->>S: play_audio(kind=podcast, query="Khalid Basalamah")
    S->>F: cari episode terbaru (cache 6 jam)
    F-->>S: URL MP3
    S-->>C: "Baik, saya putarkan Hari Kembali kepada Allah…"
    S-->>C: stream audio kajian
    U->>C: "Alexa, berhenti"
    C->>S: stop_audio
```

</details>

<details open>
<summary><b>🕋 Alur pengingat sholat, sahur & imsak</b></summary>

```mermaid
sequenceDiagram
    participant K as ⏰ crond di Clova<br/>(tiap menit)
    participant C as 🔈 Clova
    participant S as 🐳 Server
    participant G as 🏛️ Kemenag
    S->>G: jadwal sebulan untuk lokasi (cache)
    K->>S: 2×/jam: GET /clova/schedule (jam UTC 24 jam ke depan)
    S-->>K: 20:52 · 21:37 · 21:47 · 04:51 · …
    Note over K: menit sekarang ada di daftar?
    K->>C: tekan tombol Action (event 114)
    C->>S: buka sesi (hello)
    S->>S: on_hello: pengingat mana yang jatuh waktu?
    S-->>C: "Sahur, sahur. Waktu imsak hari ini pukul 4 tepat…"
```

| Waktu | Isi pengingat | Kapan |
|---|---|---|
| 🌙 Sahur | *"Sahur, sahur. Waktu imsak hari ini pukul …"* | Ramadhan, 45 menit sebelum imsak |
| ⏳ Imsak | *"Waktu imsak telah tiba … Waktu Subuh pukul …"* | Ramadhan |
| 🕋 Lima waktu | *"Sudah masuk waktu sholat … untuk wilayah …"* | Setiap hari |
| 🕌 Dzuhur Jumat | *"… Hari ini hari Jumat, mari bersegera ke masjid"* | Jumat |
| 🍽️ Maghrib | *"… Waktunya berbuka puasa. Jangan lupa membaca doa berbuka."* | Ramadhan |
| 🌅 Dzikir | Rekaman dzikir pagi / petang | 06.00 & 17.00 |

</details>

## 🚀 Cara pasang

<details>
<summary><b>Langkah pemasangan server</b> (klik untuk membuka)</summary>

1. Siapkan source xiaozhi-esp32-server v0.9.4 di `server/server/`. `Dockerfile` menyalin folder itu.
2. Salin `server/data-config.example.yaml` menjadi `server/data-config.yaml`. Isi API key OpenAI di dua tempat, lalu ganti `IP_VPS` dan `PATH_RAHASIA`.
3. Atur izin agar container (uid 10001) bisa membaca config:
   ```sh
   chown $USER:10001 data-config.yaml && chmod 640 data-config.yaml
   ```
   Edit file ini di tempat (in place), jangan membuat ulang filenya.
4. Masukkan isi `prompt/clova-prompt-id.txt` ke bagian `prompt: |` di config.
5. Jalankan server:
   ```sh
   cd server && docker compose up -d --build
   ```
6. Pasang `nginx/xiaozhi-map.conf` di `/etc/nginx/conf.d/`, lalu include `nginx/xiaozhi.conf` di blok server. Ganti MAC dan path rahasia, lalu:
   ```sh
   nginx -t && systemctl reload nginx
   ```
7. Di installer Clova, isi OTA URL `http://IP_VPS/PATH_RAHASIA/ota/`.
8. Atur lokasi jadwal sholat di `docker-compose.yml`: `CLOVA_LOCATION=PROVINSI|KAB/KOTA` (nama persis seperti di situs Kemenag), atau per perangkat lewat `CLOVA_LOCATIONS`.
9. *(Opsional)* Agenda keluarga: salin `server/clova-agenda.example.json` ke `server/clova-data/agenda.json` dan sesuaikan. Untuk Google Calendar, simpan **alamat rahasia dalam format iCal** (Setelan kalender → Integrasikan kalender) ke `server/clova-data/ical.url`, satu URL per baris. Folder itu sebaiknya `chmod 750` dengan grup 10001 (pengguna container); jangan di-commit.
10. *(Opsional)* Pasang pengingat terjadwal di Clova sesuai [clova/clova-sched](clova/clova-sched/README.md), dan tambahkan blok `/clova/schedule` dan `/clova/inbox` dari `nginx/xiaozhi.conf`.
11. *(Opsional)* Pesan Telegram: buat bot di @BotFather, simpan tokennya di `server/clova-data/telegram.token` (jangan di-commit, jangan ditempel di chat mana pun), lalu salin `server/clova-telegram.example.json` ke `server/clova-data/telegram.json` dan isi ID Telegram keluarga. ID bisa dilihat dengan mengirim pesan ke bot: bot membalas dengan ID pengirim yang belum diizinkan.

</details>

> [!IMPORTANT]
> Jangan pernah commit `data-config.yaml`. File itu berisi API key dan sudah masuk `.gitignore`.

## 🩺 Pelajaran: audio "berebet"

**Gejala:** suara di Clova putus-putus setelah pindah ke server sendiri, padahal lancar di xiaozhi.me, dan rekaman audio dari server terdengar lancar di laptop.

**Penyebab:** fork ini memakai bitrate Opus bawaan **160 kbps** (disetel untuk musik). Pemutar di Clova hanya punya buffer ALSA 100 ms, jadi buffer sering kosong (**XRUN**) walaupun data jaringan tiba tepat waktu.

**Solusi:** `OPUS_BITRATE=32000` di `docker-compose.yml`.

| | Sebelum | Sesudah |
|---|---|---|
| Bitrate Opus | 160 kbps | **32 kbps** |
| Ukuran paket | ~1.200 byte `████████████████████` | **245 byte** `████` |
| Buffer kosong (XRUN) | 64 kali dalam satu cerita 🔴 | **0 kali** dalam ~112 detik bicara 🟢 |

<details>
<summary><b>Cara mendiagnosis di perangkat</b></summary>

Jangan menebak dari sisi server. Aktifkan SSH Maintenance di installer Clova, lalu pantau buffer audio sekitar 25 kali per detik:

```sh
ssh root@IP_CLOVA 'cat > /tmp/mon.sh' < diagnostics/clova-audio-monitor.sh
ssh root@IP_CLOVA 'sh /tmp/mon.sh 180' > mon.txt   # ngobrol dengan Clova selama 3 menit
```

Skrip ini membaca `/proc/asound/card0/pcm0p/sub0/status` (state RUNNING/XRUN, isi buffer) dan byte yang diterima `wlan0`. Kalau ada XRUN padahal byte jaringan tetap bertambah, masalahnya ada di cara perangkat memproses audio, bukan di jaringan.

Perbaikan lain yang sempat dicoba (aman dibiarkan, tapi bukan penyebab utama): memangkas jeda hening Edge (~1 detik antarkalimat), mengirim audio 0,8 detik lebih awal, dan downlink 24 kHz.

</details>

## 🗂️ Isi repo

```text
clova-xiaozhi-selfhost/
├── server/
│   ├── docker-compose.yml        # build + mount override (read-only), OPUS_BITRATE=32000
│   ├── Dockerfile
│   ├── data-config.example.yaml  # contoh config, API key & alamat dikosongkan
│   ├── clova-template.txt        # template prompt sistem (pengganti versi bahasa Cina)
│   ├── clova-agenda.example.json # 📅 contoh rutinitas keluarga (salin ke clova-data/agenda.json)
│   ├── dongeng/                  # 📖 naskah dongeng, satu file .txt per dongeng
│   └── overrides/
│       ├── clova_audio.py        # 🎵 murottal, kajian, pengingat terjadwal
│       ├── clova_prayer.py       # 🕋 jadwal Kemenag, Ramadhan, sahur & imsak
│       ├── clova_agenda.py       # 👨‍👩‍👧‍👦 agenda keluarga, Google Calendar (iCal), hari libur
│       ├── clova_story.py        # 📖 pembaca naskah dongeng
│       ├── http_server.py        # endpoint /clova/schedule untuk cron Clova
│       ├── openai_voice.py       # 🗣️ suara OpenAI, dicek per kalimat, cadangan Edge
│       ├── edge_trim.py          # 🗣️ Edge TTS: pangkas hening, lafal Allah, rate
│       ├── openai.py             # ⚡ matikan reasoning
│       ├── base.py               # prefetch TTS 3 kalimat
│       ├── helloHandle.py        # downlink 24 kHz + pemicu jadwal
│       ├── audioRateController.py
│       └── sendAudioHandle.py    # kirim audio 0,8 detik lebih awal
├── clova/clova-sched/            # ⏰ cron tiap menit + penekan tombol Action di Clova
├── nginx/                        # 🛡️ path rahasia + allowlist Device-Id
├── prompt/clova-prompt-id.txt    # 📝 prompt Indonesia + mode cerita
└── diagnostics/                  # 🩺 monitor buffer audio, uji latensi & panjang cerita
```

## 🔈 Catatan suara

Suara utama adalah `cedar` dari OpenAI, diatur di `TTS.OpenAIVoice`. Pilihan lain: `marin`, `sage`, `coral`, `alloy`, `ash`, `ballad`, `echo`, `shimmer`, `verse`.

- **Model:** `gpt-realtime-2.1-mini`. Model TTS OpenAI yang lama (`tts-1`, `gpt-4o-mini-tts`) ditutup 6 Januari 2027.
- **Ketepatan:** model ini bisa mengubah kalimat, jadi setiap kalimat dicocokkan dengan transkripnya. Kalau tidak cocok, diulang sekali, lalu dibaca Edge.
- **Biaya:** sekitar $0,024 per menit suara. Dongeng yang dihentikan tidak terus dibuat suaranya. Murottal, kajian, dan dzikir tidak memakai suara ini.
- **Kembali ke yang gratis:** ganti `selected_module.TTS` menjadi `EdgeTTS`, lalu mulai ulang container.

Suara Edge yang bisa dipakai:

| Suara | Keterangan |
|---|---|
| `id-ID-ArdiNeural` | Laki-laki, Indonesia asli |
| `id-ID-GadisNeural` | Perempuan, Indonesia asli |
| `en-US-BrianMultilingualNeural` | **Dipakai sebagai cadangan.** Multibahasa, sedikit logat asing, `rate: "-25%"` supaya pelan untuk anak |

## 🙏 Terima kasih

- [xinnan-tech/xiaozhi-esp32-server](https://github.com/xinnan-tech/xiaozhi-esp32-server): server Xiaozhi.
- [bapul-droid/clova-genius](https://github.com/bapul-droid/clova-genius): firmware Clova Xiaozhi Edition.
- [Bimas Islam Kemenag](https://bimasislam.kemenag.go.id/jadwal-sholat): jadwal sholat. Ide awal dari [api-jadwal-shalat-kemenag](https://github.com/Venuz173/api-jadwal-shalat-kemenag); endpoint lamanya sudah diganti Kemenag, jadi `clova_prayer.py` memakai API `/api/sihat` yang baru.
- [mp3quran.net](https://mp3quran.net) dan para pengelola feed kajian sunnah.

## 📄 Lisensi

File override diturunkan dari [xiaozhi-esp32-server](https://github.com/xinnan-tech/xiaozhi-esp32-server) (MIT License, © xinnan-tech) dan tetap mengikuti lisensinya. File lain di repo ini juga berlisensi MIT, lihat [`LICENSE`](LICENSE).
