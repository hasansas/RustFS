# Panduan Integrasi API RustFS

**Ditinjau: 18 Desember 2026.** Panduan untuk menghubungkan backend, client HTTP, dan browser ke object storage RustFS melalui API S3. Akun AWS tidak diperlukan: endpoint, bucket, dan kredensial semuanya milik RustFS Anda.

Penggunaan Console dibahas di [Panduan Dashboard](PANDUAN-PENGGUNAAN.md); instalasi Docker dan `.env` deployment ada di [README](README.md). Contoh utama memakai RustFS `1.0.7`, API `http://localhost:9000`, region `us-east-1`, dan path-style URL. Sesuaikan port dengan `RUSTFS_API_PORT`.

Untuk aplikasi yang sudah menyimpan file lokal, mulai dari [pergantian provider dengan URL tetap](#0-mengganti-storage-lokal-ke-rustfs-dengan-url-tetap). Bagian berikutnya berisi referensi S3 langsung, termasuk [request HTTP/cURL](#3-request-http-langsung-metode-header-dan-body), [AWS SDK](#5-integrasi-nodejs-dengan-aws-sdk-v3), dan [migrasi serta pengujian](#9-migrasi-dari-penyimpanan-lokal-rest-api).

## 0. Mengganti storage lokal ke RustFS dengan URL tetap

Bagian ini adalah jalur utama untuk developer REST API yang sudah mempunyai util `getFileInfo()`, upload `POST /v1/upload`, dan alamat media `APP_URL/media/...`. Frontend tetap mengirim file ke REST API dan membaca field `url`; backend yang memilih penyimpanan berdasarkan `DISK_STORAGE`.

**Target:** mengganti backend storage tanpa mengganti alamat media yang sudah digunakan aplikasi. Ini memerlukan implementasi provider pada backend. Mengisi `DISK_STORAGE=rustfs` saja tidak membuat kode yang masih memakai `file.mv()`, `fs.readFile()`, atau `res.sendFile()` otomatis beralih ke S3. Contoh SDK pada bagian 5 hanya mengakses S3; contoh tersebut belum merupakan adapter dua provider untuk REST API Anda.

### 0.1 Bedakan object key, URL aplikasi, dan URL RustFS

Contoh satu file yang sama:

| Bagian | Nilai contoh |
| --- | --- |
| Lokasi lokal | `<STORAGE_ROOT>/users/42/images/1734500000000-123-avatar.jpg` |
| Nama bucket RustFS | `app-media` |
| Object key RustFS | `users/42/images/1734500000000-123-avatar.jpg` |
| URL yang dikembalikan REST API | `https://api.example.com/media/users/42/images/1734500000000-123-avatar.jpg` |
| Alamat S3 untuk backend | `http://rustfs:9000/app-media/users/42/images/1734500000000-123-avatar.jpg` |

**Object key adalah path relatif terhadap root storage lokal**, tanpa awalan `storage/`, `/media/`, nama bucket, domain, atau slash di depan. Bucket dapat memakai nama apa pun yang sesuai konfigurasi; nama bucket tidak harus sama dengan nama folder lokal.

Contoh pemetaan yang benar:

```text
Lokal:  storage/blog/images/artikel.jpg
RustFS: bucket app-media, key blog/images/artikel.jpg
URL:    https://api.example.com/media/blog/images/artikel.jpg
```

Mengunggah ke key `storage/blog/images/artikel.jpg`, `app-media/blog/images/artikel.jpg`, atau hanya `artikel.jpg` menghasilkan lokasi yang berbeda. Nama file yang sama belum cukup: prefix, huruf besar/kecil, dan byte file juga harus sesuai.

### 0.2 Cara mendapatkan URL setelah upload

Untuk mempertahankan URL lama, **REST API membentuk URL sendiri dari object key**. Tidak perlu meminta RustFS membuat URL permanen. `getFileInfo()` dapat tetap sinkron karena membentuk URL ini tidak membutuhkan request jaringan.

```text
URL aplikasi = APP_URL + /media/ + object key yang di-encode per segmen
```

Contoh helper TypeScript mandiri berikut tidak memeriksa keberadaan file; panggil setelah upload berhasil atau untuk metadata file yang memang sudah tercatat:

```typescript
export function buildMediaUrl(appUrl: string, storageKey: string): string {
  const segments = storageKey.split('/');
  if (!storageKey || storageKey.includes('\\') || /[\u0000-\u001f\u007f]/.test(storageKey)
      || segments.some(segment => !segment || segment === '.' || segment === '..')) {
    throw new Error('Invalid storage key');
  }
  const encodedKey = segments.map(segment => encodeURIComponent(segment)).join('/');
  return `${appUrl.replace(/\/+$/, '')}/media/${encodedKey}`;
}
```

Hasil helper sama untuk `DISK_STORAGE=local` dan `DISK_STORAGE=rustfs`. Jangan memasukkan query/token ke `storageKey` dan jangan meng-encode seluruh path sekaligus sehingga pemisah `/` berubah. Route penerima harus menangani decoding tepat sekali serta memvalidasi key sebelum dipakai untuk akses file.

Contoh data respons, dengan nama field yang bisa dipertahankan saat mengganti provider:

```json
{
  "name": "avatar.jpg",
  "fileName": "1734500000000-123-avatar.jpg",
  "url": "https://api.example.com/media/users/42/images/1734500000000-123-avatar.jpg",
  "originalFileName": "avatar.jpg",
  "mimeType": "image/jpeg",
  "fileSize": 12480,
  "storageProvider": "rustfs",
  "storageKey": "users/42/images/1734500000000-123-avatar.jpg"
}
```

Data ini adalah payload media di dalam envelope respons yang sudah digunakan project; tidak perlu mengganti format respons seluruh API. Saat masih lokal, `storageProvider` menjadi `local`, sedangkan `fileName`, `storageKey`, dan `url` tetap mengikuti kontrak yang sama. Frontend menggunakan `url` tanpa merangkai alamat berdasarkan provider.

### 0.3 Apa yang terjadi saat URL tersebut dibuka?

Gunakan route media yang tetap, dengan pembacaan storage di belakangnya:

```mermaid
flowchart LR
    C[Browser / frontend] -->|GET URL media yang tetap| M[REST API: /media/key]
    M --> V[Validasi key dan izin akses]
    V --> P{Provider aktif}
    P -->|local| L[Baca file pada STORAGE_ROOT/key]
    P -->|rustfs| R[GetObject: bucket + key]
    L --> B[Kirim byte dan header file]
    R --> B
    B --> C
```

Contoh perilaku untuk URL yang sama:

| Pengaturan | Yang dilakukan route `/media/<key>` | Yang dilihat client |
| --- | --- | --- |
| `DISK_STORAGE=local` | Baca file pada root storage lokal | Isi gambar/PDF/file |
| `DISK_STORAGE=rustfs` | Request GetObject dengan key yang sama, lalu stream body ke respons HTTP | Isi gambar/PDF/file yang sama |

Bucket RustFS boleh tetap privat. Backend memakai key aplikasi untuk membaca objek; browser tidak membutuhkan kredensial RustFS atau koneksi ke port internal RustFS jika file di-stream melalui REST API.

Route yang saat ini hanya memanggil `res.sendFile()` ke disk lokal **harus** ditambahkan cabang RustFS. Mengubah `getStorageUrl()` saja hanya mengganti teks URL, tidak mengganti sumber byte file. `res.sendFile()` juga tidak dapat dipakai dengan URL S3 sebagai pengganti path file lokal.

Untuk implementasi streaming, perhatikan:

- Validasi key dan pastikan path lokal tetap berada di dalam root storage. Jangan menggabungkan wildcard request mentah ke filesystem.
- Periksa akses sebelum membaca atau mengirim file. Pertahankan `/media/...` anonim hanya untuk media yang memang publik; dokumen privat memerlukan route/otorisasi yang sesuai. Bucket privat tidak membuat endpoint proxy yang anonim otomatis menjadi privat.
- Teruskan Content-Type, Content-Length, ETag, Last-Modified, dan Content-Disposition bila tersedia. Tangani GET/HEAD serta Range/conditional request yang diperlukan pemutar video, PDF, dan cache.
- Gunakan stream dengan backpressure dan penanganan error/disconnect; hindari membaca seluruh file besar ke Buffer. Error setelah header dikirim tidak boleh diubah menjadi respons JSON kedua.
- Pertahankan header cache dan kebijakan embed lintas origin yang sesuai. Media publik yang digunakan pada domain frontend lain mungkin memerlukan CORP/CORS pada respons API. Jangan menerapkan header publik itu ke dokumen privat tanpa pemeriksaan.
- Gunakan status HTTP sebenarnya, misalnya `404` untuk file yang tidak ditemukan. Jangan mengirim teks `404 - Not found` dengan status `200`.

Kontrak byte/header GetObject tersedia pada [S3 GetObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html); pengiriman stream dijelaskan pada [Node.js streams](https://nodejs.org/api/stream.html#streamspromises-api).

Konsekuensinya, transfer file masih melalui REST API, sementara data disimpan di RustFS. Untuk mengurangi bandwidth API, route tetap dapat merespons redirect sementara ke presigned URL **setelah otorisasi**; uji dukungan client, cache, dan CORS sebelum memilihnya. Pola streaming di atas lebih langsung untuk mempertahankan respons byte pada alamat media lama.

### 0.4 Environment untuk pergantian provider

Konfigurasi berikut adalah **kontrak yang perlu dibaca adapter backend**, bukan konfigurasi otomatis dari paket SDK atau Docker RustFS.

Saat masih lokal:

```dotenv
APP_URL=https://api.example.com
DISK_STORAGE=local
```

Setelah adapter dan migrasi file siap:

```dotenv
APP_URL=https://api.example.com
DISK_STORAGE=rustfs
S3_ENDPOINT=http://rustfs:9000
S3_REGION=us-east-1
S3_BUCKET=app-media
S3_ACCESS_KEY=ISI_ACCESS_KEY_APLIKASI
S3_SECRET_KEY=ISI_SECRET_KEY_APLIKASI
```

`APP_URL` tetap sama untuk mempertahankan URL. Gunakan `http://localhost:9000` pada `S3_ENDPOINT` jika backend berjalan langsung di host. `S3_PUBLIC_ENDPOINT` hanya dibutuhkan pada alur presigned URL untuk browser di bagian berikutnya; untuk streaming lewat REST API, browser cukup menjangkau `APP_URL`.

Validasi `DISK_STORAGE` saat startup. Dukung `local` dan `rustfs` secara eksplisit; jika ada nilai lama `disk`, tetapkan pemetaan ke `local` secara sengaja. Jangan mengabaikan nilai yang tidak dikenal dan diam-diam menyimpan ke lokal. Kredensial S3 hanya perlu divalidasi/dimuat saat provider RustFS dipakai.

Terapkan perubahan environment dengan mekanisme proses backend: misalnya recreate container API atau reload proses dengan environment baru. Mengubah environment RustFS tidak mengubah environment REST API; keduanya aplikasi berbeda.

### 0.5 Tanggung jawab util, upload controller, dan route media

| Bagian | Tanggung jawab |
| --- | --- |
| Resolver object key | Membentuk satu key yang konsisten dari direktori bisnis, kategori file, dan nama file |
| Util `getStorageUrl()` | Mengembalikan base URL media aplikasi yang tetap, misalnya `APP_URL/media` |
| Util `getFileInfo()` | Menghasilkan metadata dan URL dari key; tidak mengunggah file |
| Storage adapter | Memilih provider dan menjalankan put/read/head/delete |
| Upload controller/service | Validasi file dan pengguna, tentukan key, **await** penyimpanan, baru kirim respons sukses |
| Route media | Membaca file melalui adapter, menerapkan izin, lalu mengirim byte/redirect yang sesuai |
| Job pembuat thumbnail/gambar/dokumen | Membaca/menulis melalui adapter, tidak mengasumsikan semua data ada pada path lokal |

Gunakan resolver key yang sama untuk penulisan dan pembacaan. Jika upload menyimpan ke `users/42/images/...`, pembentukan URL dan object key tidak boleh memakai `users/user-id/images/...` atau `users/images/...`. Segmen identitas pengguna harus berasal dari konteks pengguna yang sah; jangan menyimpan literal placeholder `user-id`.

Untuk aplikasi yang mengelompokkan file berdasarkan ekstensi, pertahankan kategori yang sudah dipakai, misalnya `image → images`, `document → documents`, dan `video → videos`. Jangan memindahkan kategori atau menamai ulang file lama ketika beralih provider.

Contoh interface TypeScript sebagai rancangan adapter; ini perlu diimplementasikan dan dipasang pada project backend:

```typescript
import type { Readable } from 'node:stream';

export interface StorageObject {
  body: Readable;
  contentType?: string;
  contentLength?: number;
  etag?: string;
  lastModified?: Date;
}

export interface StorageAdapter {
  put(input: {
    key: string;
    body: Buffer | Readable;
    contentType: string;
    contentLength: number;
  }): Promise<void>;
  read(key: string): Promise<StorageObject>;
  delete(key: string): Promise<void>;
}
```

Adapter lokal menerjemahkan key ke path di root storage; adapter RustFS menerjemahkannya ke `Bucket` dan `Key` pada command SDK. Interface minimal ini perlu diperluas untuk HEAD/Range/conditional request sesuai kebutuhan route. Jangan mengubah semua pemanggil `getFileInfo()` menjadi async hanya untuk membentuk URL yang tetap; operasi jaringan ditempatkan pada adapter.

### 0.6 Upload dari middleware yang memakai file sementara

Client tetap mengirim `multipart/form-data` ke endpoint upload REST API, misalnya field `file` dan `parentDir`. REST API yang menerjemahkannya menjadi PUT S3 berisi byte file. Frontend tidak perlu dipindahkan ke SDK S3 untuk pola ini.

Bila middleware menggunakan `express-fileupload` dengan `useTempFiles: true`, sumber file adalah `file.tempFilePath`; `file.data` merupakan Buffer kosong. Jangan menyalin contoh `uploadedFile.buffer` dari middleware lain tanpa menyesuaikannya. [Rujukan express-fileupload](https://github.com/richardgirges/express-fileupload#using-usetempfiles-and-tempfiledir-options).

Urutan yang perlu diimplementasikan controller/service:

1. Validasi satu file, batas ukuran, konten/MIME, ekstensi, dan direktori bisnis yang diperbolehkan.
2. Tentukan nama file dan key sekali, menggunakan identitas/prefix yang sama dengan resolver pembacaan.
3. Untuk lokal, tunggu `file.mv(pathTujuan)` selesai; untuk RustFS, buka stream dari `tempFilePath`, lalu tunggu PutObject selesai.
4. Setelah penyimpanan berhasil, bentuk `getFileInfo()` dengan nama/key yang benar dan simpan metadata bila diperlukan.
5. Baru kirim sukses. Jika penyimpanan gagal, kirim error melalui mekanisme respons project; jangan sempat mengirim sukses terlebih dahulu.
6. Bersihkan file sementara setelah stream selesai/dihentikan dan file tidak lagi dipakai. Tangani kegagalan cleanup tanpa menghilangkan error penyimpanan utama.

Contoh bagian inti untuk mengirim file sementara ke RustFS menggunakan SDK pada backend. `client` adalah S3Client yang telah dikonfigurasi dan `key` sudah ditetapkan serta divalidasi oleh service:

```typescript
import { createReadStream } from 'node:fs';
import { PutObjectCommand, type S3Client } from '@aws-sdk/client-s3';

export async function uploadTempFile(
  client: S3Client,
  bucket: string,
  key: string,
  tempFilePath: string,
  contentType: string,
  contentLength: number,
): Promise<void> {
  const body = createReadStream(tempFilePath);
  try {
    await client.send(new PutObjectCommand({
      Bucket: bucket, Key: key, Body: body,
      ContentType: contentType, ContentLength: contentLength,
    }));
  } finally {
    body.destroy();
  }
}
```

Caller bertanggung jawab membersihkan file sementara dan menormalisasi error. Jangan log secret atau signature. Gunakan package manager project, misalnya `pnpm add @aws-sdk/client-s3`; tambahkan `@aws-sdk/s3-request-presigner` jika memilih signed URL. Contoh SDK umum dan operasi lainnya tetap tersedia di [bagian 5](#5-integrasi-nodejs-dengan-aws-sdk-v3).

### 0.7 Data lama dan proses di luar endpoint upload

Periksa seluruh jalur media, bukan hanya controller upload:

| Pola lama | Penyesuaian yang diperlukan |
| --- | --- |
| DB hanya menyimpan `fileName` | Rekonstruksi key dengan parentDir/kategori yang sama, atau tambahkan metadata key melalui migrasi terukur |
| Kolom bernama `storageKey` ternyata hanya berisi nama file | Jangan langsung memakainya sebagai Key S3 lengkap; gabungkan konteks direktori yang diketahui |
| DB menyimpan `url` penuh | URL `APP_URL/media/...` tetap dapat berlaku jika route kompatibilitas dipertahankan; URL provider langsung perlu pemetaan/normalisasi |
| DB menyimpan `storageProvider=local` | Tentukan maknanya setelah migrasi; jangan memaksa pembacaan dari lokal yang sudah dipindahkan hanya karena label lama |
| `getFilePath()`, `fs.existsSync()`, `fs.writeFile()`, atau `sharp(...).toFile()` | Berlaku untuk filesystem lokal; pindahkan operasi ke adapter atau gunakan file sementara secara terkontrol |
| Thumbnail, gambar OG, PDF, dan file hasil job | Migrasikan hasilnya serta jalur read/write, termasuk nama turunan seperti `_og.jpg` |
| URL `/media/...` disusun langsung pada modul lain | Pastikan memakai key dan base URL yang sama, serta route membaca provider yang benar |

Untuk migrasi penuh satu aplikasi, provider aktif dapat dipilih global dari `DISK_STORAGE` setelah semua file tersalin. Jika sebagian file sengaja masih berada di provider lama, gunakan metadata lokasi per file dan resolver yang eksplisit. Jangan mencampur dua model ini tanpa aturan; label provider yang usang tidak membuktikan lokasi aktual file.

Pada migrasi, jangan mengubah arti kolom `storageKey` secara massal tanpa memeriksa pemanggilnya. Sebagian model mungkin menyimpan basename dan sebagian menyimpan key lengkap. Standarkan secara bertahap dengan pemetaan yang dapat diverifikasi.

### 0.8 Syarat agar pergantian provider tidak memutus akses

Pergantian dapat mempertahankan kontrak frontend **jika seluruh syarat ini terpenuhi**:

- Provider RustFS sudah diimplementasikan untuk upload, baca, dan operasi terkait; konfigurasi tidak sekadar mengganti label metadata.
- Isi bucket mempertahankan seluruh key dan byte file lokal, termasuk thumbnail/OG/hasil job; tidak ada tambahan prefix `storage/` yang keliru.
- `APP_URL/media/<key>` tetap tersedia, dan route memilih storage yang benar. Domain/path lama tidak dimatikan.
- Pembentuk key untuk upload, DB, respons API, dan route media menghasilkan lokasi yang sama.
- File lama yang dirujuk nama/URL/provider tersimpan sudah dipetakan; akses publik/privat tetap sesuai kebutuhannya.
- Content-Type, nama/encoding file, header penting, dan operasi yang dipakai client sudah diperiksa.
- Cutover mengendalikan upload/job yang masih berjalan, sehingga tidak ada file baru tertinggal pada lokal saat provider berubah.

Langkah migrasi, pemeriksaan, dan rollback ada pada [bagian 9](#9-migrasi-dari-penyimpanan-lokal-rest-api). Uji minimum: URL lama, upload baru, avatar, blog, dokumen, file hasil job, dan varian gambar tetap bekerja setelah lokal tidak lagi menjadi sumber baca.

### 0.9 Kapan memakai URL RustFS langsung atau presigned URL?

| Bentuk URL yang dikembalikan | Cocok untuk | Dampak pergantian provider |
| --- | --- | --- |
| `APP_URL/media/<key>` | Menjaga URL lama dan kontrak frontend | Route backend mengalihkan sumber baca; URL tetap |
| Endpoint publik RustFS + bucket + key | Media yang memang publik dan sengaja diakses langsung | Alamat berubah kecuali memakai domain/proxy media yang stabil; URL lama perlu ditangani |
| Presigned GET URL | Akses langsung sementara ke objek privat | URL berubah dan kedaluwarsa; jangan menyimpannya sebagai alamat permanen |

Field respons `url` tetap bisa dipakai untuk ketiganya, tetapi **nama field yang sama tidak menjamin nilai URL lama tetap berlaku**. Untuk kebutuhan mengganti storage tanpa memutus link yang sudah tersimpan, jadikan URL aplikasi yang stabil sebagai kontrak utama. Alur S3 langsung pada bagian 1–7 adalah pilihan bila client memang diarahkan langsung ke RustFS.


## 1. Alur dan istilah integrasi

Diagram berikut menggambarkan pilihan akses langsung ke S3 melalui presigned URL. Untuk mempertahankan URL media yang sudah ada, gunakan pola route media aplikasi pada bagian 0.

```mermaid
sequenceDiagram
    participant F as Frontend
    participant A as REST API aplikasi
    participant S as RustFS S3 API
    participant D as Database aplikasi
    F->>A: Upload file dengan sesi aplikasi
    A->>A: Validasi pengguna, izin, ukuran, tipe file
    A->>S: PUT objek dengan AWS Signature V4
    S-->>A: Berhasil / error
    A->>D: Simpan bucket, key, pemilik, metadata
    F->>A: Minta akses media
    A->>A: Periksa izin pengguna
    A-->>F: Presigned GET URL sementara
    F->>S: GET menggunakan URL sementara
    S-->>F: Isi file
```

| Istilah | Contoh | Keterangan |
| --- | --- | --- |
| Endpoint | `http://localhost:9000` | Port API S3, bukan port Console |
| Bucket | `app-media` | Dibuat lebih dahulu melalui Console atau API |
| Key | `products/produk-001.jpg` | Nama lengkap objek; peka huruf besar/kecil |
| Path-style URL | `http://localhost:9000/app-media/products/produk-001.jpg` | Bucket menjadi bagian path |
| Region | `us-east-1` | Bagian konfigurasi dan signature; bukan lokasi AWS yang harus disewa |
| Presigned URL | URL dengan parameter `X-Amz-*` | Izin sementara untuk operasi tertentu pada objek tertentu |

Identitas pengguna aplikasi tetap dikelola REST API Anda. JWT/session aplikasi tidak otomatis dikenali sebagai autentikasi RustFS. Simpan bucket/key dan kepemilikan pada database; jangan menjadikan URL sementara sebagai alamat permanen.

RustFS mengimplementasikan subset API S3. Dokumentasi AWS di bawah menjelaskan kontrak protokol, sedangkan dukungan implementasinya perlu dicocokkan dengan versi RustFS. Untuk fitur tambahan, periksa [matriks kompatibilitas resmi](https://docs.rustfs.com/en/reference/s3-compatibility).

## 2. Endpoint dan kredensial

### 2.1 Menentukan alamat

| Lokasi pemanggil | Endpoint contoh |
| --- | --- |
| Backend berjalan langsung pada host Docker | `http://localhost:9000` |
| Backend container pada jaringan Docker RustFS yang sama | `http://rustfs:9000` |
| Browser atau backend pada komputer lain | Alamat server yang dapat dijangkau, misalnya `https://media.example.com` |

Port host dan internal memakai `RUSTFS_API_PORT` yang sama. Jika diganti menjadi `9100`, endpoint internal menjadi `http://rustfs:9100`. Nama `rustfs` hanya dapat di-resolve pada jaringan Docker yang sesuai. `localhost` dalam container backend adalah container backend sendiri.

Untuk berbagi jaringan, tambahkan pada Compose **backend**, sambil mempertahankan konfigurasi service yang sudah ada:

```yaml
services:
  api:
    networks:
      - default
      - storage

networks:
  storage:
    external: true
    name: rustfs_network
```

Sesuaikan `api` dengan service backend dan `rustfs_network` dengan `RUSTFS_NETWORK_NAME`. Kedua deployment harus menggunakan Docker engine yang sama.

### 2.2 Environment backend

[examples/api.env.example](examples/api.env.example) merupakan konfigurasi **aplikasi backend**, terpisah dari `.env` untuk Docker Compose RustFS:

Contoh ini digunakan oleh modul SDK S3 langsung. Untuk memilih `local` atau `rustfs` melalui `DISK_STORAGE`, implementasikan adapter dan konfigurasi pada [bagian 0.4](#04-environment-untuk-pergantian-provider). Modul contoh `examples/storage.mjs` tidak membaca `DISK_STORAGE`.

```dotenv
S3_ENDPOINT=http://localhost:9000
S3_PUBLIC_ENDPOINT=http://localhost:9000
S3_REGION=us-east-1
S3_BUCKET=app-media
S3_ACCESS_KEY=ISI_ACCESS_KEY_APLIKASI
S3_SECRET_KEY=ISI_SECRET_KEY_APLIKASI
S3_DOWNLOAD_TTL_SECONDS=300
```

| Variabel | Kegunaan |
| --- | --- |
| `S3_ENDPOINT` | Tujuan request SDK untuk upload, baca, list, dan hapus |
| `S3_PUBLIC_ENDPOINT` | Alamat yang digunakan saat menandatangani URL untuk browser; tetap dapat menunjuk objek privat |
| `S3_REGION` | Region yang sesuai dengan deployment |
| `S3_BUCKET` | Bucket yang sudah tersedia; tidak otomatis dibuat oleh environment |
| `S3_ACCESS_KEY`, `S3_SECRET_KEY` | Pasangan key identitas aplikasi, dengan policy yang sesuai |
| `S3_DOWNLOAD_TTL_SECONDS` | Masa berlaku URL download, dalam detik |

Misalnya backend memakai `http://rustfs:9000`, tetapi browser harus memakai `https://media.example.com`. Buat signature dengan endpoint yang akan dipakai penerima. **Jangan mengganti hostname, port, skema, path, atau query setelah URL ditandatangani.** Reverse proxy harus mempertahankan Host dan request yang dibutuhkan signature.

Gunakan identitas aplikasi dengan akses terbatas; jangan menanam root key pada frontend. Langkah membuat key dan contoh policy ada pada [pengelolaan identitas di Console](PANDUAN-PENGGUNAAN.md#11-mengelola-identitas-dan-access-key).

Izin dasar yang diperlukan:

| Operasi | Izin S3 umum |
| --- | --- |
| List objek pada bucket | `s3:ListBucket` pada ARN bucket |
| Baca/HEAD objek | `s3:GetObject` pada ARN objek/prefix |
| Upload atau mengganti objek | `s3:PutObject` pada ARN objek/prefix |
| Copy | `s3:GetObject` pada sumber dan `s3:PutObject` pada tujuan |
| Hapus objek | `s3:DeleteObject` |
| List semua bucket | `s3:ListAllMyBuckets`; bukan kebutuhan setiap aplikasi |
| Membuat/menghapus bucket | `s3:CreateBucket` / `s3:DeleteBucket`; biasanya tugas administrator |
| Abort multipart | `s3:AbortMultipartUpload`; tambahkan bila diperlukan |

Key yang baru dibuat dari akun administrator dapat tetap memiliki hak luas. Mengganti label key bukan pembatasan izin. Uji bahwa identitas aplikasi tidak dapat mengakses bucket lain.

## 3. Request HTTP langsung: metode, header, dan body

### 3.1 Metode yang digunakan

Endpoint object storage mengikuti operasi S3, bukan pola CRUD JSON seperti `/files` pada REST API aplikasi.

Request privat pada tabel berikut menggunakan header autentikasi di bagian 3.2. Header khusus operasi dan body-nya dicontohkan pada bagian 4; cURL/SDK menghitung signature baru untuk setiap request.

| Kebutuhan | HTTP dan path relatif | Body | Respons berhasil umum | Dokumentasi protokol |
| --- | --- | --- | --- | --- |
| List bucket | `GET /` | Kosong | `200`, XML | [ListBuckets](https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListBuckets.html) |
| Membuat bucket | `PUT /{bucket}` | Kosong untuk contoh `us-east-1`; XML bila memakai location constraint | `200` | [CreateBucket](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CreateBucket.html) |
| Memeriksa bucket | `HEAD /{bucket}` | Kosong | `200`, header | [HeadBucket](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadBucket.html) |
| List file | `GET /{bucket}?list-type=2&prefix=products%2F` | Kosong | `200`, XML | [ListObjectsV2](https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListObjectsV2.html) |
| Upload/mengganti file | `PUT /{bucket}/{key}` | Byte asli file | `200`, header ETag | [PutObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html) |
| Download | `GET /{bucket}/{key}` | Kosong | `200`, byte file | [GetObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html) |
| Membaca metadata | `HEAD /{bucket}/{key}` | Kosong | `200`, header | [HeadObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html) |
| Copy objek | `PUT /{bucket}/{key-tujuan}` dan header `x-amz-copy-source` | Kosong | `200`, XML | [CopyObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CopyObject.html) |
| Hapus objek | `DELETE /{bucket}/{key}` | Kosong | `204` | [DeleteObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_DeleteObject.html) |
| Hapus bucket kosong | `DELETE /{bucket}` | Kosong | `204` | [DeleteBucket](https://docs.aws.amazon.com/AmazonS3/latest/API/API_DeleteBucket.html) |
| Mulai multipart upload | `POST /{bucket}/{key}?uploads` | Kosong | `200`, XML berisi UploadId | [CreateMultipartUpload](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CreateMultipartUpload.html) |
| Upload satu part | `PUT /{bucket}/{key}?partNumber=1&uploadId=...` | Byte part | `200`, header ETag | [UploadPart](https://docs.aws.amazon.com/AmazonS3/latest/API/API_UploadPart.html) |
| Selesaikan multipart | `POST /{bucket}/{key}?uploadId=...` | XML daftar part dan ETag | `200`, XML | [CompleteMultipartUpload](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CompleteMultipartUpload.html) |
| Batalkan multipart | `DELETE /{bucket}/{key}?uploadId=...` | Kosong | `204` | [AbortMultipartUpload](https://docs.aws.amazon.com/AmazonS3/latest/API/API_AbortMultipartUpload.html) |

**PATCH:** tidak ada operasi S3 standar untuk mengedit sebagian isi objek seperti `PATCH /bucket/file`. Upload ulang isi lengkap dengan `PUT`. Untuk mengganti metadata, gunakan mekanisme CopyObject dengan `x-amz-metadata-directive: REPLACE` dan kirim ulang metadata yang harus dipertahankan. Periksa dukungan versi sebelum menggunakannya. [Kontrak PutObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html).

**POST:** bukan pengganti `PUT` untuk upload byte file biasa. Multipart upload S3 berbeda dari body HTML `multipart/form-data`. S3 juga mendefinisikan POST Object berbasis form/policy, tetapi dukungan setiap perilakunya tidak boleh diasumsikan tersedia di RustFS. Contoh di sini menggunakan PUT biasa atau presigned PUT; lihat [batas kompatibilitas](https://docs.rustfs.com/en/reference/s3-compatibility).

### 3.2 Autentikasi AWS Signature Version 4

Request privat ditandatangani memakai **AWS Signature Version 4 (SigV4)** dengan service `s3`. Kata “AWS” di sini menunjuk protokol autentikasi; request tetap dikirim ke RustFS lokal.

| Header | Isi |
| --- | --- |
| `Host` | Host dan port API, misalnya `localhost:9000`; biasanya diisi client HTTP |
| `x-amz-date` | Waktu UTC, format `YYYYMMDDTHHMMSSZ` |
| `x-amz-content-sha256` | Hash SHA-256 payload; untuk body kosong hash dari byte kosong. Beberapa alur S3 memakai `UNSIGNED-PAYLOAD` sesuai protokol |
| `Authorization` | `AWS4-HMAC-SHA256 Credential=.../tanggal/region/s3/aws4_request, SignedHeaders=..., Signature=...` |
| `Content-Type` | MIME file untuk PUT; `application/xml` untuk body XML |
| `Content-Length` | Panjang body dalam byte; biarkan client menghitungnya |
| `x-amz-meta-*` | Metadata objek tambahan, opsional pada upload |
| `x-amz-security-token` | Hanya untuk kredensial sementara STS; harus ikut ditandatangani bila digunakan |

Secret Key tidak dikirim sebagai header; digunakan untuk menghitung signature. `Authorization: Bearer ...`, cookie login Console, atau Basic Auth biasa bukan pengganti SigV4. Presigned URL menggunakan parameter signature pada query sehingga penerima tidak perlu membawa key.

Bentuk request upload lengkap berikut bersifat ilustrasi: `<...>` harus dihasilkan dari request sebenarnya, bukan disalin sebagai nilai literal. Header Authorization ditulis satu baris. Body contoh adalah tepat 11 byte `halo rustfs`, tanpa newline:

```http
PUT /app-media/examples/hello.txt HTTP/1.1
Host: localhost:9000
Content-Type: text/plain
Content-Length: 11
x-amz-meta-source: manual-demo
x-amz-date: <WAKTU_UTC_SAAT_REQUEST>
x-amz-content-sha256: <SHA256_DARI_11_BYTE_BODY>
Authorization: AWS4-HMAC-SHA256 Credential=<ACCESS_KEY>/<YYYYMMDD>/us-east-1/s3/aws4_request, SignedHeaders=content-type;host;x-amz-content-sha256;x-amz-date;x-amz-meta-source, Signature=<SIGNATURE_HEX>

halo rustfs
```

Untuk download, gunakan method `GET`, path objek yang sama, body kosong, dan **signature baru untuk GET**. Untuk DELETE, method juga menjadi bagian signature. Signature PUT tidak dapat dipakai ulang untuk GET/DELETE atau objek lain.

Perhitungan manual mencakup canonical request, hash payload, scope tanggal/region/service, string-to-sign, dan turunan HMAC dari Secret Key. Rincian algoritma ada pada [panduan resmi SigV4](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_sigv-create-signed-request.html). Contoh berikut memakai signer cURL agar Anda dapat fokus pada method, header, dan body HTTP.

## 4. Praktik manual menggunakan cURL

### 4.1 Menyiapkan terminal

Gunakan **Bash** pada Linux/WSL/macOS dan cURL yang mendukung `--aws-sigv4` serta `--fail-with-body` (cURL 7.76 atau lebih baru). Periksa:

```bash
curl --version
```

Contoh berikut khusus bucket latihan. Jika identitas Anda hanya mendapat akses `app-media`, gunakan bucket tersebut dan **lewati operasi membuat/menghapus bucket**. Jangan menguji penghapusan pada data produksi.

Di sesi Bash yang sama, isi parameter koneksi. Prompt key tidak menaruh nilai literal key pada command history:

```bash
set +x
S3_ENDPOINT=http://localhost:9000
S3_REGION=us-east-1
S3_BUCKET=rustfs-api-demo
read -r -s -p 'Access Key: ' S3_ACCESS_KEY
printf '\n'
read -r -s -p 'Secret Key: ' S3_SECRET_KEY
printf '\n'
```

Definisikan fungsi berikut **di terminal**, bukan sebagai script startup Docker. Kredensial dikirim ke konfigurasi cURL melalui pipe descriptor, sehingga tidak ditempatkan sebagai argumen `--user` pada process list. Contoh ini memakai key statis; STS memerlukan token tambahan.

```bash
s3curl() {
  local login="${S3_ACCESS_KEY:?Access Key belum diisi}:${S3_SECRET_KEY:?Secret Key belum diisi}"
  if [[ "$login" == *$'\n'* || "$login" == *$'\r'* ]]; then
    printf '%s\n' 'Key tidak boleh mengandung newline.' >&2
    return 1
  fi
  login=${login//\\/\\\\}
  login=${login//\"/\\\"}
  curl --disable \
    --config <(printf 'user = "%s"\n' "$login") \
    --aws-sigv4 "aws:amz:${S3_REGION}:s3" \
    --silent --show-error --fail-with-body "$@"
}
```

cURL menambahkan header signature sesuai request yang dikirim. Jangan mengaktifkan `set -x`, `--verbose`, atau trace saat membagikan hasil karena output dapat berisi informasi autentikasi. Host pada URL harus sesuai dengan endpoint RustFS. [Rujukan cURL SigV4](https://curl.se/docs/manpage.html#--aws-sigv4) dan [config cURL](https://curl.se/docs/manpage.html#--config).

### 4.2 GET: daftar bucket dan objek

List bucket, jika diizinkan policy:

```bash
s3curl "$S3_ENDPOINT/"
```

Untuk menyiapkan bucket latihan yang belum ada, gunakan bagian 4.3. Setelah bucket tersedia, list file di bawah prefix `examples/`:

```bash
s3curl "$S3_ENDPOINT/$S3_BUCKET?list-type=2&prefix=examples%2F&max-keys=100"
```

Request GET tidak memiliki body. Respons berupa XML, bukan JSON. Gunakan `delimiter=%2F` bila ingin pengelompokan folder/prefix. Jika `IsTruncated` bernilai `true`, ambil `NextContinuationToken`, URL-encode token tersebut, lalu lanjutkan dengan parameter `continuation-token`. Satu halaman bukan jaminan seluruh file sudah terbaca. [ListObjectsV2](https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListObjectsV2.html).

### 4.3 PUT: membuat bucket

Untuk region contoh `us-east-1`, body kosong:

```bash
s3curl --request PUT "$S3_ENDPOINT/$S3_BUCKET" --include
```

Pada konfigurasi region yang menggunakan location constraint, body CreateBucket berupa XML, misalnya berikut; sesuaikan `S3_REGION` dan lokasi yang didukung deployment sebelum menggunakannya:

```xml
<CreateBucketConfiguration xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
  <LocationConstraint>REGION_DEPLOYMENT_ANDA</LocationConstraint>
</CreateBucketConfiguration>
```

Kirim XML tersebut dengan `Content-Type: application/xml` dan `--data-binary @nama-file.xml`. Membuat bucket memerlukan izin tersendiri; identitas upload biasa tidak harus memilikinya. [CreateBucket](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CreateBucket.html).

### 4.4 PUT: upload atau mengganti file

Buat payload kecil tanpa newline dan upload byte aslinya:

```bash
printf '%s' 'halo rustfs' > hello.txt
s3curl --request PUT \
  "$S3_ENDPOINT/$S3_BUCKET/examples/hello.txt" \
  --header 'Content-Type: text/plain' \
  --header 'x-amz-meta-source: manual-demo' \
  --data-binary @hello.txt \
  --dump-header upload.headers
```

Body PUT adalah isi file, bukan JSON `{"file": ...}`, bukan base64, dan bukan form field. cURL menghitung panjang dan signature payload. Respons normal `200` biasanya memiliki header `ETag`. Ulangi PUT pada key yang sama untuk mengganti objek; versioning menentukan apakah versi lama masih disimpan.

Untuk gambar, ganti file sumber dan `Content-Type`, misalnya `image/jpeg`. URL-encode spasi/karakter khusus pada key; `foto produk.jpg` menjadi `foto%20produk.jpg`. Jangan mengganti encoding setelah signature dibuat. [PutObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html).

### 4.5 GET dan HEAD: download serta metadata

Download file dan bandingkan dengan sumber:

```bash
s3curl "$S3_ENDPOINT/$S3_BUCKET/examples/hello.txt" --output downloaded.txt
cmp hello.txt downloaded.txt
```

Baca header tanpa mengunduh body:

```bash
s3curl --head "$S3_ENDPOINT/$S3_BUCKET/examples/hello.txt"
```

Header dapat berisi Content-Type, Content-Length, ETag, Last-Modified, dan `x-amz-meta-source`. Jika diperlukan, request `GET` dengan header `Range: bytes=0-3` meminta empat byte awal; response yang mendukungnya adalah `206 Partial Content`. ETag tidak selalu merupakan MD5 seluruh file.

Rujukan: [GetObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html) dan [HeadObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html).

### 4.6 PUT: copy dan mengganti nama

Copy file ke key baru tanpa mengirim ulang isi file dari komputer Anda:

```bash
s3curl --request PUT \
  "$S3_ENDPOINT/$S3_BUCKET/examples/hello-copy.txt" \
  --header "x-amz-copy-source: /$S3_BUCKET/examples/hello.txt"
```

Body request kosong; sumber ditentukan oleh `x-amz-copy-source`. Untuk key kompleks, URL-encode path sumber. Response sukses berisi XML `CopyObjectResult`. Baca seluruh body dan periksa tidak ada elemen `Error`: pada protokol S3, HTTP `200` saja belum cukup memastikan copy sukses.

Rename/move biasanya dilakukan dengan **copy → verifikasi tujuan → delete sumber**, bukan PATCH. Copy dan delete bukan satu transaksi atomik. Jangan menghapus sumber jika copy atau verifikasinya gagal. [CopyObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CopyObject.html).

### 4.7 POST dan PUT: multipart upload

Multipart digunakan untuk upload dalam beberapa part. Contoh ini memakai satu part kecil supaya alurnya mudah dicoba; pada file besar, part selain part terakhir umumnya minimal 5 MiB. Jangan menyamakan multipart S3 dengan `multipart/form-data` pada framework backend.

**A. Mulai upload, POST dengan body kosong:**

```bash
s3curl --request POST \
  "$S3_ENDPOINT/$S3_BUCKET/examples/multipart.txt?uploads" \
  --header 'Content-Type: text/plain' \
  --data-binary '' \
  --output multipart-init.xml
```

Ambil `UploadId` dari XML, lalu encode untuk query. Dua perintah berikut memakai Python 3:

```bash
UPLOAD_ID=$(python3 -c 'import sys, xml.etree.ElementTree as E; r=E.parse(sys.stdin).getroot(); print(next(x.text for x in r.iter() if x.tag.split("}")[-1]=="UploadId"))' < multipart-init.xml)
UPLOAD_ID_ENCODED=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1], safe=""))' "$UPLOAD_ID")
```

**B. Upload part pertama, PUT dengan body byte file:**

```bash
s3curl --request PUT \
  "$S3_ENDPOINT/$S3_BUCKET/examples/multipart.txt?partNumber=1&uploadId=$UPLOAD_ID_ENCODED" \
  --header 'Content-Type: application/octet-stream' \
  --data-binary @hello.txt \
  --dump-header multipart-part.headers
PART_ETAG=$(awk 'tolower($1)=="etag:" {gsub("\r", "", $2); print $2}' multipart-part.headers)
```

Pastikan `PART_ETAG` berisi nilai dari response upload part, bukan ETag objek lain. Untuk beberapa part, simpan setiap pasangan nomor part/ETag dan susun menurut nomor part.

**C. Selesaikan upload, POST dengan body XML:**

```bash
cat > multipart-complete.xml <<EOF_XML
<CompleteMultipartUpload>
  <Part>
    <PartNumber>1</PartNumber>
    <ETag>${PART_ETAG}</ETag>
  </Part>
</CompleteMultipartUpload>
EOF_XML
s3curl --request POST \
  "$S3_ENDPOINT/$S3_BUCKET/examples/multipart.txt?uploadId=$UPLOAD_ID_ENCODED" \
  --header 'Content-Type: application/xml' \
  --data-binary @multipart-complete.xml \
  --output multipart-result.xml
s3curl "$S3_ENDPOINT/$S3_BUCKET/examples/multipart.txt" --output multipart-downloaded.txt
cmp hello.txt multipart-downloaded.txt
```

Periksa `multipart-result.xml`: keberhasilan normal menghasilkan `CompleteMultipartUploadResult`; jangan abaikan XML error walaupun HTTP `200`. Jika proses gagal sebelum selesai, batalkan upload tersebut agar part yang tidak terpakai tidak terus tersimpan:

```bash
s3curl --request DELETE \
  "$S3_ENDPOINT/$S3_BUCKET/examples/multipart.txt?uploadId=$UPLOAD_ID_ENCODED"
```

Abort digunakan pada upload yang belum diselesaikan; setelah Complete berhasil, gunakan DeleteObject untuk menghapus objeknya. Rujukan: [mulai multipart](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CreateMultipartUpload.html), [upload part](https://docs.aws.amazon.com/AmazonS3/latest/API/API_UploadPart.html), [complete](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CompleteMultipartUpload.html), dan [abort](https://docs.aws.amazon.com/AmazonS3/latest/API/API_AbortMultipartUpload.html).

### 4.8 DELETE: objek latihan dan bucket kosong

Perintah ini hanya untuk objek latihan yang dibuat di atas. Pastikan `S3_BUCKET` menunjuk bucket yang benar:

```bash
s3curl --request DELETE "$S3_ENDPOINT/$S3_BUCKET/examples/hello.txt" --include
s3curl --request DELETE "$S3_ENDPOINT/$S3_BUCKET/examples/hello-copy.txt" --include
s3curl --request DELETE "$S3_ENDPOINT/$S3_BUCKET/examples/multipart.txt" --include
```

DeleteObject berhasil biasanya `204`, termasuk untuk key yang sudah tidak ada; status tersebut bukan bukti file sebelumnya memang ada. Tanpa versioning, penghapusan dapat permanen. Dengan versioning, penghapusan biasa dapat membuat delete marker dan versi lama tetap disimpan. [DeleteObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_DeleteObject.html).

Hanya jika **seluruh** isi bucket latihan sudah tidak diperlukan dan bucket benar-benar kosong:

```bash
s3curl --request DELETE "$S3_ENDPOINT/$S3_BUCKET" --include
unset S3_ACCESS_KEY S3_SECRET_KEY
```

`BucketNotEmpty` berarti masih ada isi/versi yang perlu diperiksa; jangan mengganti contoh ini menjadi penghapusan massal data aplikasi. [DeleteBucket](https://docs.aws.amazon.com/AmazonS3/latest/API/API_DeleteBucket.html).

### 4.9 Request menggunakan Postman atau client HTTP lain

Pada client yang menyediakan signer **AWS Signature**, isi:

| Field autentikasi | Nilai |
| --- | --- |
| Access Key | Key RustFS identitas yang sesuai |
| Secret Key | Secret pasangan key tersebut |
| AWS Region | `us-east-1` atau region deployment |
| Service Name | `s3` |
| Session Token | Kosong untuk key statis; isi hanya untuk STS |

Gunakan URL RustFS, bukan endpoint AWS. Untuk PUT file, pilih body **binary/file** dan set Content-Type sesuai MIME; untuk CompleteMultipartUpload, pilih body XML. Biarkan signer menghitung date, hash payload, dan Authorization. Jika client tidak mendukung SigV4 S3, gunakan cURL/SDK; menyalin Authorization dari request lama tidak cukup. Simpan secret pada secret/local environment client, bukan collection yang dibagikan.

Langkah pengaturan client tersedia pada [dokumentasi autentikasi AWS Signature Postman](https://learning.postman.com/latest-v-12/docs/use/send-requests/authorization/aws-signature).

## 5. Integrasi Node.js dengan AWS SDK v3

### 5.1 Instalasi pada project backend

Jalankan di folder **REST API Anda**, bukan sebagai syarat menjalankan container RustFS:

```bash
npm install @aws-sdk/client-s3 @aws-sdk/s3-request-presigner
```

`@aws-sdk/client-s3` menyediakan client dan operasi S3; `@aws-sdk/s3-request-presigner` membuat URL sementara. SDK menandatangani request secara otomatis. Tidak diperlukan koneksi ke AWS jika client memakai endpoint RustFS. [SDK JavaScript RustFS](https://docs.rustfs.com/en/developer/sdk/javascript).

Gunakan Node.js yang masih didukung project dan dependensinya. Contoh memakai `.mjs` agar ES modules tidak memerlukan perubahan `type` pada `package.json`. Muat environment aplikasi sebelum mengimpor modul.

### 5.2 Client dan fungsi yang dapat dipakai ulang

Buat `s3-client.mjs` dalam project backend. Kode berikut menangani byte file kecil dalam Buffer; untuk file besar, gunakan stream/multipart dan pembatasan ukuran yang sesuai.

```javascript
import {
  S3Client, PutObjectCommand, GetObjectCommand, HeadObjectCommand,
  ListObjectsV2Command, CopyObjectCommand, DeleteObjectCommand,
} from '@aws-sdk/client-s3';
import { getSignedUrl } from '@aws-sdk/s3-request-presigner';

function required(name) {
  const value = process.env[name];
  if (!value) throw new Error(`Missing configuration: ${name}`);
  return value;
}

const bucket = required('S3_BUCKET');
const endpoint = required('S3_ENDPOINT');
const options = {
  region: required('S3_REGION'),
  forcePathStyle: true,
  credentials: {
    accessKeyId: required('S3_ACCESS_KEY'),
    secretAccessKey: required('S3_SECRET_KEY'),
  },
};
const client = new S3Client({ ...options, endpoint });
const browserClient = new S3Client({
  ...options, endpoint: required('S3_PUBLIC_ENDPOINT'),
});
const ttl = Number(process.env.S3_DOWNLOAD_TTL_SECONDS || 300);
if (!Number.isInteger(ttl) || ttl < 1 || ttl > 604800) {
  throw new Error('S3_DOWNLOAD_TTL_SECONDS must be between 1 and 604800.');
}

// Caller harus memvalidasi pengguna, kepemilikan key, ukuran, dan tipe file.
export async function uploadObject(key, body, contentType) {
  await client.send(new PutObjectCommand({
    Bucket: bucket, Key: key, Body: body, ContentType: contentType,
  }));
  return { bucket, key };
}

export async function downloadObject(key) {
  const response = await client.send(new GetObjectCommand({
    Bucket: bucket, Key: key,
  }));
  return {
    bytes: await response.Body.transformToByteArray(),
    contentType: response.ContentType,
  };
}

export async function headObject(key) {
  return client.send(new HeadObjectCommand({ Bucket: bucket, Key: key }));
}

// Satu halaman, bukan seluruh isi bucket.
export async function listObjects(prefix = '', continuationToken) {
  const page = await client.send(new ListObjectsV2Command({
    Bucket: bucket, Prefix: prefix, MaxKeys: 100,
    ContinuationToken: continuationToken,
  }));
  return { objects: page.Contents || [], nextToken: page.NextContinuationToken };
}

export async function copyObject(sourceKey, destinationKey) {
  const source = [bucket, ...sourceKey.split('/')]
    .map(segment => encodeURIComponent(segment)).join('/');
  return client.send(new CopyObjectCommand({
    Bucket: bucket, Key: destinationKey, CopySource: source,
  }));
}

export async function deleteObject(key) {
  await client.send(new DeleteObjectCommand({ Bucket: bucket, Key: key }));
}

export async function createDownloadUrl(key) {
  return getSignedUrl(browserClient,
    new GetObjectCommand({ Bucket: bucket, Key: key }),
    { expiresIn: ttl });
}

export async function createUploadUrl(key, contentType) {
  return getSignedUrl(browserClient,
    new PutObjectCommand({ Bucket: bucket, Key: key, ContentType: contentType }),
    { expiresIn: 300 });
}
```

Semua fungsi bekerja pada satu bucket dari environment. Key tidak otomatis aman hanya karena berasal dari parameter HTTP. Backend harus memilih prefix/key berdasarkan pengguna dan memeriksa izin sebelum memanggil fungsi. Modul sengaja tidak otomatis membuat bucket, membuka policy publik, atau menghapus data lain.

Contoh dasar yang lebih ringkas juga tersedia pada [examples/storage.mjs](examples/storage.mjs), dengan `uploadMedia()` yang membuat key UUID dan `createDownloadUrl()` untuk download.

### 5.3 Mencoba upload, list, metadata, download, copy, dan delete

Pastikan bucket sudah dibuat dan identitas mempunyai izin baca/tulis/hapus yang diperlukan. Di project backend, buat `demo.mjs` berikut di samping `s3-client.mjs`:

```javascript
import { randomUUID } from 'node:crypto';
import { writeFile } from 'node:fs/promises';
import {
  uploadObject, downloadObject, headObject, listObjects,
  copyObject, deleteObject, createDownloadUrl,
} from './s3-client.mjs';

const prefix = `integration-demo/${randomUUID()}`;
const key = `${prefix}/hello.txt`;
const copyKey = `${prefix}/hello-copy.txt`;
const payload = Buffer.from('halo rustfs');
try {
  await uploadObject(key, payload, 'text/plain');
  const metadata = await headObject(key);
  console.log('Ukuran:', metadata.ContentLength);
  const page = await listObjects(`${prefix}/`);
  console.log('Key pada halaman:', page.objects.map(object => object.Key));
  const downloaded = await downloadObject(key);
  if (!Buffer.from(downloaded.bytes).equals(payload)) throw new Error('Isi berbeda');
  await writeFile('downloaded.txt', downloaded.bytes);
  await copyObject(key, copyKey);
  const copied = await downloadObject(copyKey);
  if (!Buffer.from(copied.bytes).equals(payload)) throw new Error('Copy berbeda');
  const signedUrl = await createDownloadUrl(key);
  const response = await fetch(signedUrl);
  if (!response.ok) throw new Error(`Signed GET HTTP ${response.status}`);
  if (!Buffer.from(await response.arrayBuffer()).equals(payload)) {
    throw new Error('Isi signed GET berbeda');
  }
  console.log('Upload, list, metadata, download, copy, dan signed GET berhasil.');
} finally {
  await Promise.all([deleteObject(key), deleteObject(copyKey)]);
}
```

Contoh membuat prefix UUID sendiri dan menghapus kedua objek latihan pada akhir proses. Jangan mengubah key contoh menjadi key data aktif. Pada bucket berversi, penghapusan biasa dapat meninggalkan versi; gunakan bucket latihan tanpa versioning untuk uji yang ingin dibersihkan sepenuhnya.

Simpan environment backend pada `.env.storage` atau gunakan sistem konfigurasi aplikasi Anda. Jika Node yang dipakai mendukung `--env-file`, jalankan:

```bash
node --env-file=.env.storage demo.mjs
```

Tambahkan file secret tersebut ke `.gitignore` backend dan batasi hak bacanya. Jangan menyalin `.env` Docker Compose sebagai pengganti `.env.storage`: nama variabel dan tujuan keduanya berbeda. Untuk endpoint internal/container, uji download URL dari lokasi browser yang sebenarnya juga; `fetch` di backend belum membuktikan URL dapat dijangkau pengguna.

Rujukan pemuatan environment: [Node.js --env-file](https://nodejs.org/api/cli.html#--env-filefile). Jika project sudah memakai pemuat konfigurasi sendiri, gunakan mekanisme yang sudah ada.

Referensi tambahan: [contoh resmi SDK JavaScript v3](https://docs.aws.amazon.com/sdk-for-javascript/v3/developer-guide/javascript_s3_code_examples.html).

### 5.4 Menghubungkan dengan handler upload REST API

Setelah middleware autentikasi dan validasi file pada framework Anda, alurnya seperti berikut:

Pseudocode ini mengasumsikan middleware menyediakan Buffer. Jika project memakai `express-fileupload` dengan `useTempFiles: true`, gunakan sumber file sementara dan alur pada [bagian 0.6](#06-upload-dari-middleware-yang-memakai-file-sementara).

```javascript
// Pseudocode: sesuaikan currentUser, uploadedFile, dan database milik aplikasi.
const key = `users/${currentUser.id}/${crypto.randomUUID()}`;
await uploadObject(key, uploadedFile.buffer, uploadedFile.mimetype);
// Simpan bucket/key, owner ID, original filename, MIME, dan size ke database.
// Kembalikan ID record media aplikasi; URL sementara dibuat saat diperlukan.
```

Jangan hanya mempercayai ekstensi atau MIME dari client. Terapkan batas ukuran, pemeriksaan konten yang sesuai, dan pemilihan prefix oleh server. Tulis metadata DB setelah upload berhasil; siapkan penanganan bila upload berhasil tetapi penyimpanan DB gagal, agar objek tidak menjadi yatim. Hubungan objek dan transaksi bisnis tetap tanggung jawab REST API.

Saat membaca atau menghapus, cari record media berdasarkan ID aplikasi, periksa pemilik/hak pengguna, baru gunakan key dari record tersebut. Jangan menerima key arbitrary lalu langsung membuat signed URL atau menghapus objek.

## 6. Upload langsung dari browser dengan presigned PUT

Backend memeriksa pengguna, menentukan key, lalu memanggil `createUploadUrl(key, contentType)` dari contoh SDK. Endpoint backend Anda dapat mengembalikan JSON seperti berikut; route ini **milik aplikasi**, bukan endpoint bawaan RustFS:

```json
{
  "bucket": "app-media",
  "key": "users/USER_ID/UUID",
  "uploadUrl": "URL_PUT_SEMENTARA_DARI_BACKEND",
  "expiresIn": 300,
  "headers": { "Content-Type": "image/jpeg" }
}
```

Frontend memakai URL tersebut dengan method PUT dan body byte file:

```javascript
// grant adalah respons endpoint backend setelah autentikasi/otorisasi.
const response = await fetch(grant.uploadUrl, {
  method: 'PUT',
  headers: grant.headers,
  body: file,
});
if (!response.ok) throw new Error(`Upload gagal: HTTP ${response.status}`);
```

Jangan tambahkan header Authorization JWT aplikasi ke request RustFS. Request backend untuk memperoleh grant tetap memakai autentikasi aplikasi. Body ke RustFS berupa `File`/`Blob`, bukan `FormData`, dan header yang disepakati saat signing harus dikirim sesuai nilainya.

Presigned PUT memberikan izin menulis ke key tersebut selama URL berlaku dan dapat digunakan ulang selama belum kedaluwarsa. Signing Content-Type bukan verifikasi isi file atau jaminan batas ukuran bisnis. Gunakan key unik, masa berlaku singkat, dan endpoint konfirmasi backend untuk memeriksa HEAD/ukuran serta memvalidasi file sebelum record diaktifkan. Jangan langsung menyatakan file valid hanya karena browser melaporkan sukses.

Untuk file besar atau retry per part, pertimbangkan `@aws-sdk/lib-storage` dan alur multipart. Lihat [panduan multipart SDK RustFS](https://docs.rustfs.com/en/developer/sdk/javascript#upload-an-object-in-parts); uji terhadap versi deployment sebelum menggunakannya pada data aktif.

## 7. Download privat, publik, dan CORS

### 7.1 Objek privat

REST API memeriksa hak pengguna lalu memanggil `createDownloadUrl(key)`. Browser dapat memakai hasil URL itu sebagai `src` gambar, link download, atau fetch selama masih valid. URL merupakan izin akses sementara bagi pemegangnya; hindari mencatat query signature pada log/analitik.

Jangan menyimpan URL sementara pada database sebagai identitas file. Simpan bucket/key, lalu buat ulang URL sesuai kebutuhan. Jika key dicabut, endpoint berubah, atau URL kedaluwarsa, akses dapat gagal.

### 7.2 Media yang memang publik

Gunakan bucket/prefix khusus dan policy anonymous baca yang disengaja. Contoh URL setelah policy tersedia:

```text
https://media.example.com/public-media/products/produk-001.jpg
```

Policy baca publik tidak boleh ikut mengizinkan anonymous upload/hapus. Mengetahui URL tidak membuat objek privat menjadi publik. Langkah UI tersedia pada [pengaturan akses dashboard](PANDUAN-PENGGUNAAN.md#10-mengatur-akses-privat-dan-publik) dan kontrak policy pada [dokumentasi RustFS](https://docs.rustfs.com/en/administration/data/bucket/policy).

### 7.3 CORS

Request backend-ke-RustFS tidak memerlukan CORS browser. CORS diperlukan untuk akses programatis lintas origin dari browser, misalnya fetch dan presigned upload. Menampilkan gambar melalui `img` atau mengikuti link download biasa tidak selalu memerlukan CORS. Pada `.env` deployment RustFS, sesuaikan origin yang benar:

```dotenv
RUSTFS_CORS_ALLOWED_ORIGINS=http://localhost:9001,http://127.0.0.1:9001,http://localhost:3000
RUSTFS_CONSOLE_CORS_ALLOWED_ORIGINS=http://localhost:9001,http://127.0.0.1:9001
```

Gunakan origin frontend sebenarnya pada deployment HTTPS. Jika port Console berubah, sesuaikan origin Console juga. Terapkan `.env` dengan `docker compose up -d`; bukan rebuild image. Untuk aturan CORS per bucket dan detail dukungan, lihat [panduan CORS resmi](https://docs.rustfs.com/en/administration/cors).

CORS tidak memberi izin S3, tidak mengubah objek privat menjadi publik, dan tidak melindungi storage dari client non-browser. Bila aplikasi perlu membaca ETag pada respons upload browser, periksa exposed response headers dalam konfigurasi CORS yang digunakan.

## 8. Error dan troubleshooting integrasi

| Gejala / kode | Penyebab umum | Pemeriksaan |
| --- | --- | --- |
| `Connection refused` | Host/port salah, service berhenti, atau localhost container | Gunakan port API dan endpoint sesuai lokasi pemanggil |
| `AccessDenied` | Policy tidak memberi operasi/resource yang diminta | Bedakan list bucket, list objek, baca, tulis, dan admin |
| `InvalidAccessKeyId` | Key tidak dikenal atau sudah dicabut | Periksa deployment tujuan dan key aktif |
| `SignatureDoesNotMatch` | Secret/region/request berbeda dari yang ditandatangani | Periksa endpoint, Host, encoding, query, metode, header, dan proxy |
| `RequestTimeTooSkewed` / request kedaluwarsa | Jam client/server tidak sesuai atau URL sudah lewat | Sinkronkan waktu dan buat signature/URL baru |
| `NoSuchBucket` | Nama bucket salah atau belum dibuat | Environment backend tidak membuat bucket otomatis |
| `NoSuchKey` | Key salah, beda huruf besar/kecil, atau sudah dihapus | Gunakan key lengkap dari metadata database |
| `HEAD` memberi `403` | Bisa terkait izin; bukan selalu bukti objek ada | Periksa izin baca dan list, lalu key yang benar |
| `BucketNotEmpty` | Masih ada objek/versi/delete marker | Periksa seluruh isi; hindari penghapusan paksa data aktif |
| `NoSuchUpload` | UploadId salah, sudah selesai, atau sudah dibatalkan | Cocokkan UploadId, bucket, key, dan query encoding |
| `EntityTooSmall` | Part non-terakhir terlalu kecil | Ikuti batas part dan urutan multipart |
| HTTP `200` tetapi copy/complete gagal | XML respons berisi error | Parse seluruh XML atau gunakan SDK yang menanganinya |
| Browser gagal, cURL berhasil | CORS, mixed content, atau URL internal | Uji preflight, skema HTTPS, dan endpoint untuk browser |
| Upload byte berubah/preview gagal | Body/form salah atau Content-Type tidak sesuai | PUT byte asli; gunakan MIME yang benar |
| `PATCH` ditolak | Tidak ada operasi patch objek S3 | Gunakan PUT penuh atau operasi CopyObject sesuai kebutuhan |

Catat operasi, kode error S3, HTTP status, dan request ID bila tersedia. Hindari mencatat Secret Key, Authorization, session token, atau query lengkap presigned URL. SDK error dapat diperiksa melalui `error.name` dan `error.$metadata?.httpStatusCode`; jangan otomatis mencetak seluruh objek error/request.

## 9. Migrasi dari penyimpanan lokal REST API

### 9.1 Persiapan kode dan inventaris

1. Implementasikan adapter `local`/`rustfs`, pembentuk key bersama, dan route media yang membaca provider aktif. Pertahankan format `getFileInfo()` serta kontrak respons upload. Ini dilakukan sebelum mengubah provider produksi.
2. Cari seluruh penggunaan `file.mv()`, `fs.*`, `getFilePath()`, pembentukan URL `/media/`, dan pemrosesan gambar/dokumen pada backend. Sesuaikan penulisan maupun pembacaan yang masih bergantung pada disk.
3. Catat root penyimpanan lokal yang sebenarnya dari konfigurasi/runtime, bukan dari asumsi lokasi source code. File sementara upload bukan root media permanen.
4. Buat backup file dan database. Inventarisasi jumlah file, ukuran, key relatif, metadata penting, file turunan, dan referensi dalam DB. Bedakan kolom yang berisi basename, key lengkap, dan URL.
5. Siapkan bucket dan identitas aplikasi dengan izin yang diperlukan. Uji koneksi pada data sementara terlebih dahulu.

### 9.2 Menyalin isi storage tanpa mengubah key

Untuk menyalin folder tanpa membuat script upload sendiri, ikuti [panduan singkat rclone](setup-rclone.md). Panduan mencakup koneksi RustFS, Web UI, dan `rclone copy` dengan pratinjau `--dry-run`.

Salin **isi** root storage ke root bucket. Jangan menambahkan folder `storage/` sebagai prefix dan jangan membuat UUID/nama baru untuk file yang sudah ada.

| Path lokal relatif terhadap root storage | Bucket tujuan | Key yang harus tersedia |
| --- | --- | --- |
| `users/42/images/avatar.jpg` | `app-media` | `users/42/images/avatar.jpg` |
| `blog/images/artikel.jpg` | `app-media` | `blog/images/artikel.jpg` |
| `withdrawal/documents/bukti.pdf` | `app-media` | `withdrawal/documents/bukti.pdf` |
| `reports/images/hasil.jpg` | `app-media` | `reports/images/hasil.jpg` |
| `reports/images/hasil_og.jpg` | `app-media` | `reports/images/hasil_og.jpg` |

Nama dan kategori pada tabel adalah contoh; gunakan struktur aktual yang sudah dipakai aplikasi. Jika inventaris menunjukkan path upload tidak sama dengan path yang dibentuk util/DB, selesaikan pemetaan tersebut secara eksplisit. Migrasi satu banding satu mempertahankan path; migrasi tidak otomatis memperbaiki ketidaksesuaian yang sudah ada.

Untuk setiap file, kirim byte asli dengan key relatif yang sama dan Content-Type yang benar. Jika membuat script copy menggunakan SDK, lewati symlink atau tangani secara eksplisit agar tidak mengambil file di luar root. Catat kegagalan per objek dan ulangi hanya yang belum terverifikasi. Jangan langsung menghapus sumber.

### 9.3 Verifikasi salinan dan kendalikan cutover

1. Bandingkan inventaris key, jumlah file, dan ukuran. Untuk memastikan isi, download objek dan bandingkan hash yang dihitung dengan algoritma yang sama; jangan menganggap ETag selalu MD5.
2. Uji backend yang sudah mendukung RustFS di staging menggunakan salinan data. Pertahankan path URL media yang sama; jika domain staging berbeda, periksa bahwa path/key tetap konsisten.
3. Periksa record lama dengan filename, URL tersimpan, `storageKey` basename, dan label provider lama. Pastikan resolver mengambil lokasi yang sudah dimigrasikan.
4. Saat cutover, hentikan sementara upload, overwrite, delete, dan job pembuat file. Selesaikan atau batalkan pekerjaan yang sedang berjalan secara terkontrol.
5. Salin perubahan terakhir dan rekonsiliasi perubahan/penghapusan berdasarkan inventaris. Jangan menyalin ulang file lama yang sebenarnya sudah dihapus dari aplikasi.
6. Set `DISK_STORAGE=rustfs` pada **REST API**, lalu restart/reload dengan environment baru. `APP_URL` dan route media tetap tersedia.
7. Jalankan smoke test akses dan upload baru, lalu aktifkan kembali penulisan setelah hasilnya benar. Pantau error serta file yang belum terpetakan.

Jika tidak memungkinkan menghentikan penulisan, diperlukan mekanisme sinkronisasi perubahan/dual write yang dapat direkonsiliasi. Mengganti environment di tengah upload tanpa mekanisme tersebut dapat meninggalkan file hanya pada salah satu provider.

### 9.4 Pengujian yang menentukan kompatibilitas

Gunakan data uji dan pemeriksaan berikut sebelum menyatakan pergantian storage selesai:

| Skenario | Hasil yang diharapkan |
| --- | --- |
| URL lama yang disimpan sebelum migrasi | URL tetap membuka byte file yang sama setelah provider berubah |
| Respons upload baru | Field lama tetap tersedia; sukses dikirim setelah objek tersimpan |
| Lokasi upload baru | File berada di bucket/key yang benar; `storageProvider` sesuai penyimpanan yang benar-benar digunakan |
| Pembacaan tanpa file lokal | Di staging, gunakan root lokal kosong untuk membuktikan pembacaan datang dari RustFS; jangan menghapus data produksi untuk menguji ini |
| Avatar pengguna dan direktori bisnis | Key dari upload sama dengan key yang dibentuk saat membaca profil/record |
| Thumbnail, gambar OG, dan dokumen hasil job | File lama dan hasil baru tersedia melalui jalur yang sama |
| Nama dengan spasi/karakter khusus | URL encoding dan decoding tidak mengubah object key |
| Konten gambar/PDF/video | Content-Type benar; HEAD/Range bekerja jika dipakai client |
| File tidak ada | Status HTTP yang benar; tidak mengembalikan sukses atau isi file lain |
| Akses dokumen privat | Tidak dapat dibaca pengguna yang tidak berwenang meskipun mengetahui key |
| Upload gagal / RustFS tidak tersedia | API tidak mengembalikan sukses palsu dan tidak diam-diam menulis ke lokal |
| Overwrite dan delete data uji | Beroperasi pada provider aktif dan key yang tepat |
| Record dengan provider/key lama | Tidak salah memilih disk atau kehilangan prefix |

Helper [scripts/verify-storage.py](scripts/verify-storage.py) memeriksa S3 langsung. Helper tersebut **tidak** menguji controller, route `/media`, mapping DB, atau kompatibilitas URL pada aplikasi Anda; pengujian API pada tabel tetap diperlukan.

### 9.5 Rollback dan penghapusan sumber

Pertahankan salinan lokal selama periode verifikasi yang disepakati. Jangan menghapusnya bersamaan dengan pergantian provider.

Jika belum ada perubahan data setelah cutover, rollback dapat memakai data lokal yang masih konsisten dan konfigurasi `DISK_STORAGE=local`. Jika sudah ada upload/overwrite/delete di RustFS, hentikan penulisan dan rekonsiliasi perubahan itu ke lokal sebelum rollback. Memulihkan environment saja dapat membuat file baru hilang dari aplikasi atau memunculkan kembali file yang sudah dihapus.

Setelah akses lama/baru, job, backup, dan rencana pemulihan sudah diverifikasi, rencanakan penghapusan sumber sebagai tindakan terpisah. Jika bucket dibuat berversi, perhatikan bahwa overwrite/delete juga dapat meninggalkan versi lama; sesuaikan inventaris dan retensinya.

Panduan ini tidak mengubah backend atau memindahkan file secara otomatis. Integrasi storage tidak menggantikan aturan otorisasi pengguna dan transaksi pada aplikasi.

## 10. Rujukan resmi

Alur cURL PUT/GET/HEAD/list/copy/delete, multipart satu part, serta SDK dan presigned GET/PUT dalam panduan ini telah diuji pada bucket sementara di RustFS `1.0.7`. Data uji dihapus setelah pemeriksaan selesai. Periksa kembali kompatibilitas saat mengganti versi atau memakai fitur tambahan.

Pola adapter/route media pada bagian 0 dan migrasi pada bagian 9 adalah rancangan serta kriteria implementasi backend. Pengujian S3 langsung tidak membuktikan bahwa backend yang masih menulis/membaca disk sudah mendukung pergantian provider.

| Topik | Rujukan |
| --- | --- |
| Dukungan dan batas S3 pada RustFS | [S3 Compatibility Matrix](https://docs.rustfs.com/en/reference/s3-compatibility) |
| Contoh AWS SDK v3 untuk RustFS | [JavaScript SDK Guide](https://docs.rustfs.com/en/developer/sdk/javascript) |
| Seluruh operasi S3, header, query, dan body | [Amazon S3 API Reference](https://docs.aws.amazon.com/AmazonS3/latest/API/Welcome.html) |
| Algoritma signature manual | [Create a signed request](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_sigv-create-signed-request.html) |
| Signer cURL | [--aws-sigv4](https://curl.se/docs/manpage.html#--aws-sigv4) |
| Contoh SDK JavaScript | [S3 examples with SDK v3](https://docs.aws.amazon.com/sdk-for-javascript/v3/developer-guide/javascript_s3_code_examples.html) |
| IAM dan izin operasi | [Users, Groups, and Policies](https://docs.rustfs.com/en/security-compliance/iam/policies) |
| API administrasi pengguna/policy RustFS | [Native admin API pada panduan IAM](https://docs.rustfs.com/en/security-compliance/iam/policies#managing-users) |
| File sementara pada middleware upload | [express-fileupload: useTempFiles](https://github.com/richardgirges/express-fileupload#using-usetempfiles-and-tempfiledir-options) |
| Streaming respons Node.js | [Streams Promises API](https://nodejs.org/api/stream.html#streamspromises-api) |

API administrasi IAM berada di namespace terpisah dari operasi file S3 dan memerlukan izin `admin:*` yang sesuai. Backend upload/download biasa tidak perlu diberi hak tersebut. Link AWS menjelaskan protokol S3; gunakan host RustFS dan key RustFS saat menerapkannya.
