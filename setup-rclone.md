# Setup Rclone untuk RustFS

Rclone menyediakan CLI dan Web UI. GUI dibundel pada versi **1.74 ke atas**. Instal pada komputer/server yang menyimpan folder sumber. Jalankan konfigurasi, GUI, dan upload sebagai user Linux yang sama.

## 1. Instalasi Ubuntu/Linux

```bash
sudo apt update
sudo apt install -y curl unzip

curl -fsSLo /tmp/install-rclone.sh https://rclone.org/install.sh
sudo bash /tmp/install-rclone.sh

rclone version
```

[Panduan instalasi resmi](https://rclone.org/install/).

## 2. Tambahkan koneksi RustFS

```bash
rclone config
```

Pilih **New remote**, lalu isi:

| Pengaturan | Nilai |
| --- | --- |
| Name | `rustfs` |
| Storage type | `s3` / Amazon S3 Compatible Storage |
| Provider | `Other` |
| env_auth | `false` |
| access_key_id | Access Key RustFS |
| secret_access_key | Secret Key RustFS |
| region | `us-east-1`, sesuaikan deployment |
| endpoint | `http://127.0.0.1:9000`, sesuaikan alamat API RustFS |
| force_path_style, pada advanced settings | `true` |

Simpan konfigurasi. Endpoint memakai **port API S3**, bukan port Console. Untuk server berbeda, gunakan alamat API yang dapat dijangkau; gunakan HTTPS untuk akses melalui internet. Akun AWS tidak diperlukan.

[Konfigurasi resmi RustFS–rclone](https://docs.rustfs.com/en/developer/examples/rclone).

### 2.1 Update konfigurasi / region dan endpoint tidak muncul

Pastikan remote dibuat dengan **Storage type `s3`** dan **Provider `Other`**. Jika form region atau endpoint tidak muncul, simpan remote dengan Access Key dan Secret Key terlebih dahulu, lalu jalankan:

```bash
rclone config update rustfs \
  provider Other \
  region us-east-1 \
  endpoint http://127.0.0.1:9000 \
  force_path_style true \
  --no-output
```

- Ganti `rustfs` dengan nama remote yang sudah dibuat.
- Sesuaikan region dengan konfigurasi RustFS.
- Endpoint adalah URL **API S3**, tanpa nama bucket atau path Console. `127.0.0.1` hanya berlaku jika rclone dapat mengakses RustFS pada komputer yang sama.
- Jika alamat atau port API berubah, jalankan kembali perintah di atas dengan endpoint baru. Access Key dan Secret Key yang sudah tersimpan tetap dipakai.

Untuk mengganti kredensial, jalankan `rclone config` → **Edit existing remote** → pilih remote RustFS. Jika Web UI masih memakai konfigurasi lama, hentikan lalu jalankan kembali `rclone gui`.

Tes koneksi menggunakan langkah 3 di bawah. [Dokumentasi resmi update konfigurasi](https://rclone.org/commands/rclone_config_update/).

## 3. Tes koneksi

Buat bucket `app-media` melalui Console RustFS terlebih dahulu, lalu:

```bash
rclone lsf rustfs:app-media
```

Bucket kosong menghasilkan daftar kosong tanpa error.

## 4. Web UI

Pada komputer dengan browser:

```bash
rclone gui
```

Browser terbuka otomatis. Biarkan terminal tetap berjalan.

Untuk **VPS tanpa browser**, jalankan di VPS:

```bash
rclone gui \
  --addr 127.0.0.1:5572 \
  --api-addr 127.0.0.1:5573 \
  --no-open-browser
```

Dari komputer lokal, buka SSH tunnel dan biarkan tersambung:

```bash
ssh -L 5572:127.0.0.1:5572 \
    -L 5573:127.0.0.1:5573 \
    user@alamat-server
```

Buka **URL login GUI yang dicetak terminal VPS** melalui browser lokal. URL memuat kredensial login; jangan dibagikan. Port GUI/API tetap pada localhost. Gunakan Explorer untuk melihat file dan menjalankan transfer.

[Panduan Web UI resmi](https://rclone.org/gui/).

## 5. Upload folder lokal

Pola perintah upload:

```text
rclone copy /srv/rest-api/storage <remote_name>:<bucket_name>
```

- `/srv/rest-api/storage`: folder sumber di komputer yang menjalankan rclone.
- `<remote_name>`: nama remote yang dibuat melalui `rclone config`, misalnya `rustfs`.
- `<bucket_name>`: nama bucket tujuan yang sudah dibuat di RustFS, misalnya `app-media`.

Ganti placeholder beserta tanda `< >` dengan nilai sebenarnya. Untuk menambahkan folder/prefix tujuan, gunakan `<remote_name>:<bucket_name>/<prefix>`.

Contoh upload ke bucket `app-media` melalui remote `rustfs`:

```bash
# Pratinjau
rclone copy /srv/rest-api/storage rustfs:app-media --dry-run

# Upload
rclone copy /srv/rest-api/storage rustfs:app-media --progress

# Lihat hasil
rclone lsf rustfs:app-media --recursive
```

Yang disalin adalah **isi folder**, sehingga:

```text
Lokal:  storage/users/42/images/avatar.jpg
RustFS: bucket app-media, key users/42/images/avatar.jpg
```

Jangan menambahkan prefix `storage/` jika aplikasi mengharapkan key tersebut. Perintah `copy` dapat dijalankan ulang; file yang dianggap identik dilewati dan file tambahan pada tujuan tidak dihapus. [Perilaku copy](https://rclone.org/commands/rclone_copy/).

**`sync` berbeda:** dapat menghapus file tujuan yang tidak ada pada sumber. Gunakan `copy` untuk migrasi awal. [Perilaku sync](https://rclone.org/commands/rclone_sync/).

Untuk upload otomatis, jadwalkan perintah `copy` melalui cron/systemd timer selama folder lokal masih menjadi sumber utama. Hentikan penyalinan dari sumber lama setelah aplikasi menulis langsung ke RustFS.

## 6. Notifikasi Telegram

Gunakan [contoh upload dengan notifikasi Telegram](examples/upload-with-telegram/README.md). Tersedia template `.env`, script upload, tes notifikasi, dry-run, dan contoh cron. Pilih notifikasi sukses, gagal, atau keduanya melalui `NOTIFY_ON`.
