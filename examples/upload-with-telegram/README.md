# Upload RustFS dengan notifikasi Telegram

Upload isi folder lokal memakai `rclone copy`, lalu kirim hasil akhirnya ke Telegram. Pilih notifikasi **sukses**, **gagal**, atau **keduanya**. Script dijalankan pada komputer/server yang menyimpan folder sumber.

## 1. Persiapan

- Instal rclone dan buat remote sesuai [panduan rclone](../../setup-rclone.md). Buat bucket tujuan di RustFS.
- Siapkan **Bash** dan **Python 3**; Python hanya memakai pustaka bawaan. Ubuntu: `sudo apt install -y python3`.
- Buat bot melalui [@BotFather](https://t.me/BotFather) → `/newbot` → isi nama dan username → simpan Bot Token.
- Chat pribadi: buka bot, lalu **Start**. Grup: tambahkan bot ke grup. Channel: tambahkan bot sebagai admin dengan izin mengirim pesan.
- Dapatkan **Chat ID** sesuai [panduan Telegram](../../../DBackup/panduan-notifikasi-telegram-slack.md). Untuk channel publik, dapat memakai `@username_channel`; grup/channel privat biasanya memakai ID negatif seperti `-1001234567890`.

Jalankan script sebagai user Linux yang sama dengan konfigurasi rclone. Jangan memakai `sudo` jika remote dibuat oleh user biasa.

## 2. Isi konfigurasi

Dari folder contoh ini, pada penggunaan pertama:

```bash
cp -n .env.example .env
chmod 600 .env
```

Edit `.env`:

```dotenv
SOURCE_DIR='/srv/rest-api/storage'
DESTINATION='rustfs:app-media'
TELEGRAM_BOT_TOKEN='ISI_BOT_TOKEN'
TELEGRAM_CHAT_ID='ISI_CHAT_ID'
NOTIFY_ON='all'
```

| Pengaturan | Isi |
| --- | --- |
| `SOURCE_DIR` | Path absolut folder sumber; spasi diperbolehkan di dalam kutip |
| `DESTINATION` | `<remote_name>:<bucket_name>`, contoh `rustfs:app-media`; tambah `/backup` jika perlu prefix |
| `RCLONE_CONFIG_FILE` | Opsional: path absolut `rclone.conf`; kosong memakai konfigurasi user saat ini |
| `LOG_FILE` | Default `logs/upload.log`, relatif terhadap folder script; boleh path absolut |
| `TELEGRAM_BOT_TOKEN` | Token bot dari BotFather |
| `TELEGRAM_CHAT_ID` | ID chat/grup/channel penerima atau `@username_channel` |
| `TELEGRAM_MESSAGE_THREAD_ID` | Opsional: ID topik forum grup; kosong jika tidak dipakai |
| `NOTIFY_ON` | `all`, `failed`, atau `success` |

Konfigurasi ini terpisah dari `.env` Docker RustFS; tidak perlu restart/rebuild Docker. Kredensial S3 tetap disimpan pada remote rclone. `.env` dimuat sebagai konfigurasi Bash; gunakan hanya file milik sendiri. `.env` dan folder log sudah diabaikan oleh `.gitignore` RustFS.

## 3. Tes lalu upload

```bash
# Kirim satu pesan tes ke Telegram; tidak upload file
bash upload.sh --test-notification

# Pratinjau upload; tidak mengubah bucket dan tidak mengirim Telegram
bash upload.sh --dry-run

# Upload sungguhan, lalu kirim hasil sesuai NOTIFY_ON
bash upload.sh

# Lihat log
tail -n 50 logs/upload.log
```

Contoh notifikasi:

```text
✅ Upload RustFS berhasil
Server: production
Tujuan: rustfs:app-media
Durasi: 720 detik
Exit code: 0
```

Pesan dikirim sekali setelah upload dan retry selesai, bukan setiap file. Exit code `0` berarti berhasil, termasuk ketika semua file sudah identik. Exit code selain `0` berarti ada error atau proses belum selesai. Jika gagal, jalankan ulang perintah yang sama: file identik dilewati, file yang belum ada/berubah diupload; file yang terputus dapat diulang dari awal untuk file tersebut. `copy` tidak menghapus file tambahan pada tujuan.

**Jika Telegram gagal:** script menampilkan peringatan dan tetap mengembalikan exit code upload. Mode `--test-notification` mengembalikan nonzero jika pengiriman gagal. Periksa koneksi internet, token, Chat ID, izin bot, dan ID topik. Script tidak mengirim log atau isi file ke Telegram; pesan hanya memuat status, hostname, tujuan, durasi, dan exit code.

Error persiapan (misalnya `.env` belum diisi atau rclone belum terinstal), terminal ditutup, server mati, atau proses dihentikan paksa tidak dijamin mengirim notifikasi. Log ditambahkan ke file yang sama; atur rotasi jika dipakai rutin.

## 4. Jadwal harian (opsional)

Jalankan `crontab -e` sebagai user pemilik konfigurasi rclone. Contoh setiap pukul 02.00, mengikuti zona waktu cron server:

```cron
PATH=/usr/local/bin:/usr/bin:/bin
0 2 * * * /bin/bash /srv/RustFS/examples/upload-with-telegram/upload.sh >> /srv/RustFS/examples/upload-with-telegram/logs/cron.log 2>&1
```

Ganti `/srv/RustFS` dengan lokasi instalasi. Buat folder log sebelum memasang cron:

```bash
mkdir -p logs
chmod 700 logs
```

Pastikan upload sebelumnya selesai sebelum jadwal berikutnya. Hentikan penyalinan dari folder lama setelah aplikasi menulis langsung ke RustFS.

Rujukan: [rclone copy](https://rclone.org/commands/rclone_copy/), [exit code rclone](https://rclone.org/docs/#exit-code), [Telegram sendMessage](https://core.telegram.org/bots/api#sendmessage).
