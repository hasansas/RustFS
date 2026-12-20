# RustFS: Setup Global dengan Docker Compose

**Ditinjau: 18 Desember 2026.** Object storage mandiri untuk memisahkan file dari REST API. Data disimpan pada server/Docker engine Anda; akun AWS tidak diperlukan. API aplikasi memakai protokol S3 dan kredensial RustFS. Setup ini menggunakan image `rustfs/rustfs:1.0.7`, satu node, dan satu volume data.

| Kebutuhan | Dokumen / file |
| --- | --- |
| Instalasi, environment, lifecycle, update, troubleshooting | README ini |
| Penggunaan dashboard: bucket, file, akses, dan Access Key | [PANDUAN-PENGGUNAAN.md](PANDUAN-PENGGUNAAN.md) |
| Integrasi HTTP/cURL, header/body S3, dan AWS SDK Node.js | [PANDUAN-INTEGRASI-API.md](PANDUAN-INTEGRASI-API.md) |
| Setup rclone, Web UI, dan upload folder lokal ke RustFS | [setup-rclone.md](setup-rclone.md) |
| Upload folder lokal dengan notifikasi Telegram | [examples/upload-with-telegram/README.md](examples/upload-with-telegram/README.md) |
| Contoh konfigurasi deployment | [.env.example](.env.example) |
| Contoh environment REST API | [examples/api.env.example](examples/api.env.example) |
| Fungsi upload dan URL download untuk Node.js | [examples/storage.mjs](examples/storage.mjs) |

```mermaid
flowchart LR
    F[Frontend] -->|Upload| A[REST API]
    A -->|S3 API| S[RustFS]
    A --> D[Database: metadata file]
    F -->|URL media sementara| S
    U[Administrator] --> C[Console RustFS]
    C --> S
```

Nama `RESTful-API`, bucket `app-media`, path `/srv/RustFS`, dan domain `example.com` adalah contoh umum. Setup tidak mengubah kode atau memindahkan file aplikasi secara otomatis.

## 1. Instalasi baru

Siapkan Docker Engine/Desktop, Compose v2, dan OpenSSL. Dari folder yang berisi `docker-compose.yml`:

```bash
docker context show
docker context ls
```

Pilih engine yang ingin dipakai. Contoh untuk Docker Desktop di Linux:

```bash
export DOCKER_CONTEXT=desktop-linux
```

Untuk Docker Engine native, gunakan `export DOCKER_CONTEXT=default`. Named volume dan daftar container pada kedua engine berbeda. Variabel context dipilih pada terminal, bukan melalui `.env` Compose.

Untuk **instalasi baru** yang belum memiliki `.env`:

```bash
cp -n .env.example .env
chmod 600 .env
openssl rand -hex 10
openssl rand -hex 32
```

Isi `RUSTFS_ACCESS_KEY` dengan hasil pertama dan `RUSTFS_SECRET_KEY` dengan hasil kedua. Setup lokal yang disiapkan dari folder ini sudah memiliki `.env` privat dengan kredensial acak; baca melalui editor untuk login. Jangan menimpa file itu saat menerapkan contoh baru.

```bash
docker compose config --quiet
docker compose pull
docker compose up -d --wait --wait-timeout 120
docker compose ps
```

Nilai wajib yang kosong membuat validasi gagal. Named volume dipakai agar tidak memerlukan File Sharing path proyek pada Docker Desktop. Image berjalan sebagai pengguna non-root; jangan menambahkan `PUID`/`PGID` dari aplikasi lain dan menganggapnya didukung. [Panduan instalasi resmi](https://docs.rustfs.com/en/installation/container/docker).

## 2. Alamat dan login

Dengan port contoh:

| Komponen | Alamat |
| --- | --- |
| S3 API | [http://localhost:9000](http://localhost:9000) |
| Console yang diuji pada 1.0.7 | [http://localhost:9001/rustfs/console/](http://localhost:9001/rustfs/console/) |
| Health API | [http://localhost:9000/health](http://localhost:9000/health) |
| Health Console | [http://localhost:9001/rustfs/console/health](http://localhost:9001/rustfs/console/health) |

Login Console memakai **Key Login**, dengan Access Key dan Secret Key dari `.env`. Membuka root API tanpa signature dapat menghasilkan `AccessDenied`; itu tidak membuktikan server rusak. Pada image yang diuji, root port Console `/` juga memberi `403`; gunakan path `/rustfs/console/` di atas. UI dapat berubah antarversi. [Console resmi](https://docs.rustfs.com/en/administration/console).

Binding host bawaan `127.0.0.1` membatasi akses langsung ke komputer server. Untuk VPS, Anda dapat mengakses melalui SSH tunnel:

```bash
ssh -L 9000:127.0.0.1:9000 -L 9001:127.0.0.1:9001 pengguna@server
```

Untuk deployment publik, sediakan HTTPS/reverse proxy dan alamat S3 yang dapat dijangkau client. Setup bawaan menjalankan HTTP lokal. Admin Console dan akses media mempunyai kebutuhan jaringan yang berbeda; contoh penerapan tersedia pada [panduan integrasi API](PANDUAN-INTEGRASI-API.md#2-endpoint-dan-kredensial).

## 3. Pengaturan environment

Semua pengaturan deployment yang biasa diubah tersedia di `.env`. Path internal `/data` dan `/logs` mengikuti mount yang ditetapkan Compose; topologi satu volume ini dipertahankan.

| Variabel | Fungsi / nilai contoh |
| --- | --- |
| `COMPOSE_PROJECT_NAME` | Project Compose; `rustfs` |
| `RUSTFS_IMAGE`, `RUSTFS_VERSION` | Image dan tag; `rustfs/rustfs`, `1.0.7` |
| `RUSTFS_CONTAINER_NAME` | Nama container; `rustfs` |
| `RUSTFS_RESTART_POLICY`, `RUSTFS_STOP_GRACE_PERIOD` | `unless-stopped`, waktu stop `2m` |
| `RUSTFS_API_HOST`, `RUSTFS_API_PORT` | Host binding API `127.0.0.1`; port `9000` dipakai di host, listener container, dan healthcheck |
| `RUSTFS_CONSOLE_HOST`, `RUSTFS_CONSOLE_PORT` | Host binding Console `127.0.0.1`; port `9001` dipakai di host, listener container, dan healthcheck |
| `RUSTFS_CONSOLE_ENABLE` | Aktifkan Console; `true` |
| `RUSTFS_ACCESS_KEY`, `RUSTFS_SECRET_KEY` | Kredensial root; wajib diisi dan tidak memakai default publik |
| `RUSTFS_REGION`, `TZ` | Region S3 `us-east-1`, timezone proses `Asia/Jakarta` |
| `RUSTFS_CORS_ALLOWED_ORIGINS` | Origin browser yang boleh mengakses S3 |
| `RUSTFS_CONSOLE_CORS_ALLOWED_ORIGINS` | Origin untuk Console; sesuaikan skema, hostname, dan port |
| `RUSTFS_DATA_VOLUME`, `RUSTFS_LOGS_VOLUME` | Named volume data/metadata dan log; `rustfs_data`, `rustfs_logs` |
| `RUSTFS_NETWORK_NAME` | Jaringan Docker untuk koneksi aplikasi; `rustfs_network` |
| `RUSTFS_CHECK_UPDATE` | `false`; menonaktifkan request pemeriksaan versi saat startup |
| `RUSTFS_LOG_LEVEL`, `RUSTFS_LOG_ROTATION_TIME` | `info`, rotasi file `daily` |
| `RUSTFS_LOG_KEEP_FILES`, `RUSTFS_LOG_MAX_TOTAL_SIZE_BYTES` | Batas file log `14`, anggaran file log `536870912` byte |
| `DOCKER_LOG_DRIVER`, `DOCKER_LOG_MAX_SIZE`, `DOCKER_LOG_MAX_FILES` | Rotasi log Docker; `json-file`, `10m`, `3` |
| `RUSTFS_HEALTHCHECK_INTERVAL`, `RUSTFS_HEALTHCHECK_TIMEOUT` | Interval/timeout probe; `15s`, `5s` |
| `RUSTFS_HEALTHCHECK_RETRIES`, `RUSTFS_HEALTHCHECK_START_PERIOD` | Toleransi gagal `5`, periode awal `60s` |

### Satu pengaturan port untuk host dan container

Cukup isi dua variabel port berikut. Port API dan Console harus berbeda karena keduanya berjalan dalam satu container. Gunakan port di atas `1023` agar sesuai dengan proses container yang berjalan tanpa root.

```dotenv
RUSTFS_API_PORT=9100
RUSTFS_CONSOLE_PORT=9101
```

Dengan contoh ini, Docker memetakan port host `9100` ke port container `9100`, serta port host `9101` ke port container `9101`. API diakses melalui `http://localhost:9100`, sedangkan dashboard melalui `http://localhost:9101/rustfs/console/`. Contoh lain dalam dokumen ini memakai port bawaan `9000` dan `9001`.

Jika port diubah, sesuaikan juga:

- Endpoint pada client REST API dan reverse proxy. Client dalam jaringan Docker yang sama menggunakan `http://rustfs:9100` pada contoh di atas.
- Origin Console dalam `RUSTFS_CORS_ALLOWED_ORIGINS` dan `RUSTFS_CONSOLE_CORS_ALLOWED_ORIGINS`, misalnya `http://localhost:9101,http://127.0.0.1:9101`. Pertahankan origin frontend lain yang masih diperlukan.
- URL browser, SSH tunnel, dan aturan jaringan yang memakai port lama. URL media bertanda tangan yang sudah terbit dengan port lama perlu dibuat ulang jika endpoint lama tidak lagi tersedia.

Penyederhanaan ini tidak mengubah izin bucket, kredensial, atau data. Akses dari luar tetap ditentukan oleh host binding, firewall, dan jaringan. Terapkan perubahan port dengan recreate container seperti pada bagian berikut.

Tidak ada collector OTLP eksternal pada Compose ini. Pengaturan pemeriksaan versi dan logging mengikuti [referensi environment RustFS](https://docs.rustfs.com/en/reference/environment-variables). Penonaktifan pemeriksaan versi bukan audit seluruh lalu lintas keluar dari aplikasi.

## 4. Menerapkan perubahan dan memeriksa nilai

Perubahan `.env` membutuhkan recreate container, bukan rebuild image:

```bash
docker compose --env-file .env config --quiet
docker compose --env-file .env up -d
```

Jika perlu memaksa recreate:

```bash
docker compose --env-file .env up -d --force-recreate
```

Environment yang diekspor pada terminal dapat menimpa `.env`. `restart`/`start` tidak menerapkan environment baru. Mengganti root key memerlukan pembaruan client yang memakai key tersebut; jangan menerapkan prosedur reset akun milik aplikasi lain ke RustFS. [Referensi Compose](https://docs.docker.com/reference/cli/docker/compose/up/).

Periksa hanya nilai non-rahasia dari file:

```bash
grep -E '^(RUSTFS_VERSION|RUSTFS_API_PORT|RUSTFS_CONSOLE_PORT|RUSTFS_REGION)=' .env
```

Periksa nilai container yang berjalan:

```bash
docker compose exec rustfs printenv RUSTFS_ADDRESS RUSTFS_CONSOLE_ADDRESS RUSTFS_REGION RUSTFS_CHECK_UPDATE
docker inspect "$(docker compose ps -q rustfs)" --format '{{range .Mounts}}{{.Name}} -> {{.Destination}}{{println}}{{end}}'
```

Jangan menampilkan seluruh environment atau membagikan hasil render Compose karena berisi root secret.

## 5. Verifikasi penyimpanan

```bash
curl --fail http://localhost:9000/health
curl --fail http://localhost:9001/rustfs/console/health
python3 scripts/verify-storage.py
```

Script memakai Python 3 tanpa dependency tambahan. Ia membuat bucket acak dan file sintetis, memeriksa upload/download, akses anonim yang ditolak, serta presigned URL; kemudian membersihkan bucket/file miliknya. Root credentials dibaca dari hasil render Compose dalam memori, tanpa dicetak. Gunakan context yang sama dengan deployment.

Untuk menguji persistensi dengan **jeda layanan singkat**:

```bash
python3 scripts/verify-storage.py --recreate
```

Opsi tersebut membuat ulang container RustFS saat file uji masih ada, lalu memeriksa isinya dan membersihkan data uji. Kegagalan cleanup akan menyebut nama bucket uji yang perlu diperiksa. Ini bukan uji beban atau validasi seluruh fitur S3.

## 6. Stop, start, dan update manual

| Tujuan | Perintah |
| --- | --- |
| Status, termasuk container berhenti | `docker compose ps -a` |
| Hentikan sementara | `docker compose stop` |
| Jalankan container yang sudah ada | `docker compose start` |
| Hapus container/jaringan Compose, pertahankan volume | `docker compose down` |
| Jalankan kembali setelah down / terapkan konfigurasi | `docker compose up -d` |
| Baca log terbaru | `docker compose logs --since=30m --tail=100 rustfs` |
| Ikuti log | `docker compose logs -f rustfs` |

`docker compose down -v` menghapus volume Compose, termasuk objek dan metadata. Untuk update, buat backup, baca [rilis RustFS](https://github.com/rustfs/rustfs/releases), ubah `RUSTFS_VERSION` secara sengaja bila diperlukan, lalu:

```bash
docker compose pull
docker compose up -d --wait --wait-timeout 120
python3 scripts/verify-storage.py
```

Image dipin; tidak ada container auto-updater dalam setup ini. Rollback versi bisa memerlukan pemulihan snapshot jika metadata berubah.

## 7. Backup dan pemulihan

Cadangkan seluruh volume data, bukan hanya file yang tampak pada browser: objek, bucket, IAM, dan metadata storage harus konsisten. Snapshot offline memakai helper berikut:

```bash
python3 scripts/backup-state.py
```

Helper membaca volume aktif dari Compose, menghentikan RustFS bila sedang berjalan, membuat `backups/<timestamp-UTC>/state.tar.gz`, lalu menjalankan kembali container yang sebelumnya aktif. Direktori mode `700`, arsip mode `600`. Arsip juga berisi `.env`, log, konfigurasi, dan contoh integrasi; simpan salinan di storage terpisah. Pastikan perintah selesai sukses dan service kembali sehat.

Isi volume dialirkan melalui Docker CLI, sehingga helper tidak memerlukan File Sharing folder proyek pada Docker Desktop. Arsip memakai direktori `data/`, `logs/`, dan `config/`. Membaca arsip yang berhasil dibuat belum membuktikan bahwa pemulihan lengkap telah diuji; lakukan latihan restore sebelum mengandalkannya untuk produksi.

Untuk pemulihan, gunakan versi image yang sesuai dan environment terpisah. Hentikan target, ekstrak isi `data/` dan `logs/` ke named volume tujuan dengan ownership pengguna image yang benar, lalu gunakan konfigurasi/kunci yang dicadangkan. Jangan menimpa volume aktif atau mengubah topologi disk tanpa rencana migrasi. Uji login dan download objek yang sudah dikenal sebelum mengarahkan client ke target pemulihan.

Satu node/satu disk tidak menyediakan redundansi. Memisahkan storage dari REST API membantu pengelolaan, tetapi backup dan kapasitas disk tetap diperlukan; perluasan topologi bukan sekadar mengganti jumlah folder pada `.env`. [Topologi dan batas perluasan](https://github.com/rustfs/rustfs#quickstart).

## 8. Troubleshooting

| Gejala | Pemeriksaan / tindakan |
| --- | --- |
| Port `9000`/`9001` sudah dipakai, tetapi Compose kosong | `docker context show`, `docker compose ps -a`; bandingkan container di `default` dan `desktop-linux` |
| Image terlihat pada engine lain | Image/volume bersifat per-engine; pilih context deployment yang sama |
| UI root `/` memberi `403` | Pada 1.0.7 yang diuji gunakan `/rustfs/console/` pada port Console |
| S3 API memberi `AccessDenied` di browser | Request API privat memerlukan signature; login melalui Console atau gunakan SDK/presigned URL |
| Login gagal | Key Login, pasangan key dari `.env`, port Console, dan container/context yang benar |
| Console meminta alamat server | Gunakan Server Configuration dan alamat S3 yang dapat dijangkau browser sesuai deployment |
| `permission denied` pada storage | Named volume bawaan mengikuti ownership image; jika beralih ke bind mount, siapkan hak akses UID/GID image, bukan `chmod 777` |
| `.env` berubah tetapi nilai lama tetap dipakai | Periksa override terminal, lalu `docker compose --env-file .env up -d --force-recreate` |
| Data terlihat kosong setelah mengganti nama volume/context | Periksa volume lama; volume baru tidak otomatis mengimpor data. Jangan menghapus volume lama |
| `NoSuchBucket` | Buat bucket sesuai `S3_BUCKET`; mengisi nama pada `.env` API tidak membuat bucket |
| `SignatureDoesNotMatch` | Endpoint/hostname, region, key, jam server/client, URL kedaluwarsa, dan proxy yang mengubah request |
| API bisa upload tetapi browser tidak bisa membuka media | Endpoint pada URL harus dapat dijangkau browser; periksa policy/presigned URL serta CORS untuk fetch lintas origin |
| `localhost` gagal dari container REST API | Di container, localhost adalah container itu sendiri; gunakan jaringan bersama dan `http://rustfs:9000` dengan port internal yang sesuai |

## 9. Struktur folder

```text
RustFS/
├── docker-compose.yml
├── .env.example
├── .env                    # Privat; bukan untuk Git
├── .gitignore
├── README.md
├── PANDUAN-PENGGUNAAN.md
├── PANDUAN-INTEGRASI-API.md
├── setup-rclone.md
├── examples/
│   ├── api.env.example
│   ├── storage.mjs
│   └── upload-with-telegram/
│       ├── .env.example
│       ├── README.md
│       └── upload.sh
└── scripts/
    ├── verify-storage.py
    └── backup-state.py
```
