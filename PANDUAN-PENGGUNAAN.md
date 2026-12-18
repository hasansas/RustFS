# Panduan Penggunaan Dashboard RustFS

**Ditinjau: 18 Desember 2026.** Panduan ini khusus untuk menggunakan Console melalui browser: membuat bucket, mengelola file, mengatur akses, dan memeriksa masalah sehari-hari. Contoh memakai RustFS `1.0.7`; nama tombol/menu dapat berbeda menurut versi dan izin akun.

Instalasi dan pengoperasian Docker tersedia di [README](README.md). Request HTTP, konfigurasi backend, dan AWS SDK dibahas terpisah di [Panduan Integrasi API](PANDUAN-INTEGRASI-API.md).

## 1. Mengenal bucket, folder, dan file

| Istilah | Arti | Contoh |
| --- | --- | --- |
| Bucket | Wadah utama untuk objek, dengan pengaturan aksesnya sendiri | `app-media` |
| Object / objek | File beserta metadata yang disimpan RustFS | Sebuah gambar, PDF, atau arsip |
| Object key | Nama lengkap objek di dalam bucket, termasuk prefix | `products/produk-001.jpg` |
| Folder / directory / prefix | Pengelompokan tampilan berdasarkan bagian awal key | `products/` |
| Metadata | Informasi tentang objek | Ukuran, tipe konten, waktu perubahan |
| Access Key dan Secret Key | Pasangan kredensial untuk masuk dan mengakses storage | Diterbitkan administrator |
| Policy | Aturan operasi dan resource yang boleh diakses suatu identitas | Hanya membaca `app-media` |

Folder di object storage bukan direktori sistem operasi. Objek dengan key `products/produk-001.jpg` akan terlihat di dalam folder `products`, tetapi key lengkapnya tetap `products/produk-001.jpg`. Huruf besar/kecil berbeda: `Foto.jpg` dan `foto.jpg` adalah key yang berbeda.

Contoh susunan untuk latihan:

```text
app-media/
├── products/
│   └── produk-001.jpg
└── documents/
    └── contoh.pdf
```

Gunakan bucket latihan terpisah, misalnya `console-latihan`, saat mencoba upload ulang dan penghapusan. Memisahkan folder saja tidak otomatis memberi izin yang berbeda.

## 2. Membuka Console dan login

1. Pastikan administrator telah menjalankan RustFS.
2. Buka [Console lokal](http://localhost:9001/rustfs/console/). Jika `RUSTFS_CONSOLE_PORT` diganti, sesuaikan port pada URL.
3. Pilih **Key Login**.
4. Isi form berikut, lalu tekan tombol masuk.

| Field | Diisi dengan | Keterangan |
| --- | --- | --- |
| Access Key | Access Key identitas Anda | Untuk administrator awal: `RUSTFS_ACCESS_KEY` dalam `.env` deployment |
| Secret Key | Secret Key pasangan Access Key tersebut | Untuk administrator awal: `RUSTFS_SECRET_KEY`; bukan password komputer |
| Session Token | Hanya bila menggunakan **STS Login** dengan kredensial sementara | Tidak diperlukan untuk Key Login biasa |

Akun AWS tidak diperlukan. Pada versi yang diuji, gunakan path lengkap `/rustfs/console/`; root port Console dapat mengembalikan `403`.

Jika layar meminta **Server Configuration**, isi alamat layanan S3 yang dapat dijangkau browser, misalnya `http://localhost:9000` untuk komputer yang sama. Port ini mengikuti `RUSTFS_API_PORT`. Jalankan pemeriksaan koneksi pada form dan simpan jika berhasil. Jika Console dibuka dari komputer lain, `localhost` menunjuk komputer pengguna; gunakan alamat server yang diberikan administrator.

Menu yang terlihat mengikuti hak akun. Setelah selesai menggunakan komputer bersama, pilih **Sign out / Logout** pada menu akun. [Rujukan login dan Console](https://docs.rustfs.com/en/administration/console).

## 3. Membuat bucket

1. Buka menu **Buckets**.
2. Klik **Create Bucket** di kanan atas.
3. Isi nama bucket, misalnya `console-latihan`.
4. Jika ada opsi tambahan, gunakan pengaturan biasa untuk latihan. Aktifkan versioning atau Object Lock hanya jika sudah memahami dampaknya pada penghapusan dan penyimpanan.
5. Klik **Create**.
6. Pastikan bucket muncul dalam daftar, lalu klik namanya untuk melihat isinya.

| Contoh input | Penjelasan |
| --- | --- |
| `app-media` | Bucket umum untuk media aplikasi |
| `public-media` | Nama yang cocok untuk media publik; namanya sendiri **tidak** membuat bucket publik |
| `private-documents` | Nama untuk dokumen internal; akses tetap bergantung pada policy |
| `console-latihan` | Bucket khusus mencoba fitur Console |

Agar mudah digunakan bersama client S3, pilih nama 3–63 karakter berupa huruf kecil, angka, dan tanda hubung; awali/akhiri dengan huruf atau angka. Hindari spasi, garis bawah, format alamat IP, dan nama yang sudah dipakai dalam deployment yang sama. Nama bucket sebaiknya dianggap tetap: mengganti nama biasanya memerlukan bucket baru dan penyalinan objek.

Jika muncul `AccessDenied`, mintalah administrator memeriksa izin pembuatan bucket. Nama bucket pada konfigurasi aplikasi harus sama persis dengan bucket yang dibuat. [Rujukan pembuatan bucket](https://docs.rustfs.com/en/administration/data/bucket/creation).

## 4. Membuka bucket dan membuat folder

1. Buka **Buckets**, lalu pilih bucket tujuan.
2. Perhatikan nama bucket dan breadcrumb di bagian atas agar tidak bekerja di lokasi yang salah.
3. Pilih **New Directory**, masukkan nama seperti `products`, lalu simpan.
4. Klik folder tersebut untuk membukanya. Gunakan breadcrumb untuk kembali ke tingkat sebelumnya.

Objek yang diunggah di folder `products` akan memiliki key seperti `products/produk-001.jpg`. Untuk memisahkan akses antar-pengguna atau aplikasi, administrator perlu membuat policy yang sesuai; nama folder bukan pengganti policy.

Jika **New Directory** tidak tersedia, pengelompokan prefix tetap dapat terbentuk saat file diunggah dengan struktur folder yang didukung UI. [Rujukan pengelolaan objek](https://docs.rustfs.com/en/administration/data/object/creation).

## 5. Upload file dan folder

### 5.1 Upload satu atau beberapa file

1. Buka bucket dan folder tujuan.
2. Pilih **Upload File/Folder**, lalu pilih file lokal. Untuk latihan, gunakan gambar/PDF kecil yang tidak sensitif.
3. Periksa daftar antrean upload: nama file dan lokasi tujuannya.
4. Klik **Start Upload**.
5. Tunggu setiap file dinyatakan selesai. Jangan menutup tab saat transfer masih berjalan.
6. Segarkan daftar jika perlu dan cocokkan nama serta ukuran objek dengan file lokal.

Contoh: upload `produk-001.jpg` saat sedang berada di `app-media/products/` menghasilkan key `products/produk-001.jpg`.

### 5.2 Upload folder

Jika UI dan browser menyediakan pemilihan folder, pilih **Upload File/Folder** dan gunakan pilihan folder. Sebelum mulai, periksa struktur tujuan yang ditampilkan; sebagian UI memasukkan nama folder sumber sebagai tambahan prefix.

Coba folder kecil dahulu, lalu pastikan struktur hasil sesuai harapan sebelum mengunggah banyak file. Periksa hasil **per file**, karena sebagian upload dapat berhasil walaupun file lain gagal.

### 5.3 Mengganti file yang sudah ada

Mengunggah ke bucket dan key yang sama mengganti isi objek saat ini. Contohnya, upload ulang `products/produk-001.jpg` akan memperbarui objek itu. Jika versioning sudah aktif, versi sebelumnya dapat tersimpan; tanpa versioning, jangan mengandalkan tersedianya versi lama.

Untuk mempertahankan keduanya, gunakan nama baru seperti `produk-001-revisi.jpg`. Setelah mengganti gambar, browser/CDN dapat masih menampilkan cache; muat ulang atau gunakan key baru bila aplikasi membutuhkannya.

### 5.4 Membuat file dari Console

Jika tersedia, **New File** dipakai untuk membuat file teks melalui editor UI. Isi nama dan konten, lalu simpan pada bucket/folder yang sedang dibuka. Gunakan fitur ini untuk file contoh atau catatan; upload file lokal lebih sesuai untuk gambar, PDF, dan arsip.

Langkah upload mengikuti [panduan objek resmi](https://docs.rustfs.com/en/administration/data/object/creation).

## 6. Mencari file dan memeriksa detail

1. Pilih bucket yang benar.
2. Buka folder/prefix tempat file disimpan.
3. Jika ada kolom **Search / Filter**, masukkan nama atau prefix, misalnya `produk-001` atau `products/`.
4. Perhatikan cakupan pencarian pada versi UI Anda: filter daftar yang sedang dibuka belum tentu mencari semua folder atau isi file.
5. Klik objek untuk membuka panel detail.

Periksa informasi berikut bila ditampilkan:

| Informasi | Kegunaan |
| --- | --- |
| Bucket dan object key | Memastikan file yang dibuka benar |
| Size | Membandingkan ukuran dengan file sumber |
| Last modified | Mengetahui kapan objek terakhir ditulis |
| Content-Type | Membantu browser mengenali gambar, PDF, teks, atau data biner |
| ETag | Identifier respons storage; jangan selalu menganggapnya hash MD5 file |
| Version ID | Membedakan versi bila versioning aktif |
| Metadata tambahan | Informasi yang ditetapkan saat upload |

Daftar dapat memakai pagination atau tombol untuk memuat lebih banyak data. Jika file belum terlihat, periksa halaman berikutnya dan hapus filter. Tidak muncul dalam daftar bukan bukti pasti bahwa file sudah terhapus.

## 7. Preview, download, dan membagikan file

### 7.1 Preview dan download

1. Pilih objek.
2. Gunakan **Preview / Open** bila tersedia dan format file didukung browser.
3. Untuk menyimpan salinan lokal, gunakan **Download** pada menu objek atau panel detail.
4. Cocokkan hasil download dengan sumber; bila perlu, buka file untuk memeriksa isinya.

Jika preview tidak tersedia, gunakan download. Tidak semua tipe file dapat ditampilkan langsung. File biner yang terunduh alih-alih tampil biasanya berkaitan dengan tipe konten, Content-Disposition, atau dukungan browser.

### 7.2 Membagikan link sementara

Jika menu **Share / Presigned URL** tersedia:

1. Pilih file dan buka menu berbagi.
2. Pilih masa berlaku yang diperlukan, misalnya 5 menit untuk latihan.
3. Buat dan salin URL yang dihasilkan.
4. Uji pada browser privat sebelum membagikannya kepada penerima.

Siapa pun yang memiliki URL tersebut dapat menggunakannya selama masih valid. Jangan membagikan Access Key/Secret Key bersama link. Link yang kedaluwarsa perlu dibuat ulang. Jika menu ini tidak tersedia, mintalah administrator atau gunakan integrasi backend yang dibahas pada dokumen API.

**Copy URL** biasa belum tentu membuat link sementara. Untuk objek privat, menyalin alamat objek tanpa signature tidak memberikan akses kepada penerima.

## 8. Menyalin atau memindahkan file

Jika versi Console menyediakan **Copy / Move / Rename**, pilih objek, tentukan bucket/key tujuan, lalu periksa hasilnya sebelum menghapus sumber. Nama dan ketersediaan tindakan ini mengikuti versi UI dan izin akun.

Jika tindakan tersebut tidak tersedia:

1. Download objek sumber.
2. Upload kembali ke bucket/folder dengan nama tujuan.
3. Periksa hasil download dari lokasi baru.
4. Bila tujuannya memindahkan, hapus sumber setelah pemindahan benar-benar terverifikasi.

Mengubah nama/prefix menghasilkan key baru. Link aplikasi yang masih menunjuk key lama tidak otomatis mengikuti perpindahan. Untuk banyak file, gunakan proses penyalinan API yang terencana pada [panduan integrasi](PANDUAN-INTEGRASI-API.md).

## 9. Menghapus file, folder, dan bucket

### 9.1 Menghapus objek

1. Buka bucket dan pilih objek yang akan dihapus.
2. Pastikan nama/key dan jumlah pilihan sudah benar.
3. Klik **Delete Selected Items** atau tindakan Delete pada objek.
4. Tinjau dialog dan pilih **Confirm**.
5. Segarkan daftar untuk memeriksa hasilnya.

Console bukan tempat sampah seperti Google Drive. Tanpa versioning atau backup, penghapusan objek dapat permanen. Pada bucket berversi, penghapusan biasa dapat menambahkan delete marker; versi lama mungkin masih tersimpan dan memakai kapasitas. Retention/Object Lock dapat menolak penghapusan. [Rujukan penghapusan objek](https://docs.rustfs.com/en/administration/data/object/deletion), [versioning](https://docs.rustfs.com/en/administration/data/object/versioning), dan [Object Lock](https://docs.rustfs.com/en/administration/data/object/object-lock).

### 9.2 Menghapus folder

Folder merepresentasikan prefix. Periksa apakah dialog menghapus hanya penanda folder atau seluruh objek di bawah prefix tersebut. Jangan melanjutkan jika daftar/jumlah objek tidak sesuai; buka folder dan periksa isinya terlebih dahulu. Penghapusan massal pada bucket besar dapat memerlukan beberapa tahap.

### 9.3 Menghapus bucket

1. Pastikan bucket sudah tidak digunakan aplikasi.
2. Cadangkan data yang masih diperlukan.
3. Kosongkan bucket. Untuk bucket berversi, versi lama dan delete marker juga perlu diperiksa; daftar objek biasa dapat tampak kosong walaupun bucket belum benar-benar kosong.
4. Kembali ke **Buckets**.
5. Pilih **Delete** pada baris bucket, lalu tinjau konfirmasi sebelum menekan **Confirm**.

Jika muncul `BucketNotEmpty`, masih ada data yang harus ditangani. Jangan memakai penghapusan paksa hanya untuk melewati pesan tersebut. [Rujukan penghapusan bucket](https://docs.rustfs.com/en/administration/data/bucket/deletion).

## 10. Mengatur akses privat dan publik

Bucket untuk dokumen pengguna sebaiknya privat. Untuk gambar yang memang boleh dibuka semua orang, gunakan bucket/prefix publik yang terpisah.

1. Buka bucket dan cari halaman **Policy / Access / Permissions** yang tersedia pada versi Console.
2. Tinjau policy yang sudah terpasang sebelum mengubahnya.
3. Untuk media publik, izinkan baca objek hanya pada resource yang dimaksud.
4. Simpan, lalu uji satu objek yang diketahui dari browser privat tanpa sesi login.
5. Pastikan bucket dokumen privat tetap menolak akses tanpa autentikasi.

Nama bucket `public-media` tidak otomatis membuatnya publik. Publik untuk download juga tidak berarti siapa pun boleh upload/hapus. Jangan menambahkan anonymous `PutObject` atau `DeleteObject` untuk kebutuhan berbagi gambar. Jika editor policy tidak tersedia pada UI, perubahan perlu dilakukan administrator dengan client/API yang sesuai. [Rujukan bucket policy](https://docs.rustfs.com/en/administration/data/bucket/policy).

## 11. Mengelola identitas dan Access Key

### 11.1 Membatasi hak akun

Administrator mengelola pengguna, grup, dan policy melalui menu **Identity** yang tersedia. Gunakan identitas berbeda untuk operator dan aplikasi, lalu kaitkan policy yang sesuai dengan tugasnya. Key tambahan dari identitas administrator tidak otomatis menjadi key dengan hak terbatas.

Contoh policy untuk identitas yang hanya boleh melihat daftar, membaca, menulis, dan menghapus objek pada `app-media`. Jika Console menyediakan editor custom policy, isi nama seperti `app-media-read-write`, tempel JSON berikut, simpan, lalu hubungkan ke identitas tujuan:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:ListBucket", "s3:GetBucketLocation"],
      "Resource": ["arn:aws:s3:::app-media"]
    },
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": ["arn:aws:s3:::app-media/*"]
    }
  ]
}
```

Policy ini tidak memberikan administrasi IAM, membuat/menghapus bucket, atau semua operasi tambahan seperti tagging dan abort multipart. Sesuaikan dengan kebutuhan. Sebagian tampilan Console juga memerlukan izin untuk menampilkan daftar bucket; jangan memberi akses administrator hanya agar seluruh menu terlihat. Uji akses silang ke bucket lain untuk memastikan pembatasan bekerja. [Rujukan pengguna, grup, dan policy](https://docs.rustfs.com/en/security-compliance/iam/policies).

### 11.2 Membuat Access Key

1. Login sebagai identitas yang memang akan memiliki key tersebut.
2. Buka **Access Keys → Add Access Key**.
3. Isi form, misalnya:

| Field | Contoh | Arti |
| --- | --- | --- |
| Name | `rest-api-production` | Label agar key mudah dikenali |
| Description | `Upload dan baca media app-media` | Tujuan penggunaan key |
| Expiration | Tanggal sesuai jadwal rotasi organisasi | Tentukan waktu penggantian; jangan memilih tanggal yang segera kedaluwarsa untuk layanan aktif |

4. Pilih **Submit**.
5. Gunakan **Copy / Export** untuk menyimpan pasangan key pada tempat rahasia yang disetujui.
6. Periksa kembali izin identitas pemiliknya sebelum key dipakai.

Jangan mengandalkan Secret Key lama dapat ditampilkan kembali. Buat key pengganti jika salinannya hilang. Jangan memasukkan Secret Key ke screenshot, tiket publik, atau frontend. [Rujukan Access Keys](https://docs.rustfs.com/en/security-compliance/iam/access-token).

### 11.3 Rotasi dan menghapus key

1. Buat key pengganti pada identitas yang benar.
2. Minta pengelola aplikasi mengganti kredensial dan memastikan akses dengan key baru berhasil.
3. Buka **Access Keys**, pilih key lama.
4. Pilih **Delete / Delete Selected Items**, lalu konfirmasi.

Menghapus key tidak menghapus bucket atau objek. Client yang masih memakai key lama akan gagal autentikasi; link bertanda tangan yang bergantung padanya juga dapat terdampak.

## 12. Versioning, kapasitas, dan pengaturan lanjutan

Jika tersedia pada versi dan hak akun, buka halaman pengaturan bucket untuk meninjau versioning, retention, quota, atau lifecycle. Sebelum mengubahnya, periksa dukungan versi yang digunakan dan dokumentasi fitur tersebut. Tidak semua fitur S3 tersedia secara penuh pada setiap rilis RustFS.

### 12.1 Mengaktifkan versioning

Untuk bucket baru, aktifkan **Version** pada form Create Bucket sebelum menyimpan. Untuk bucket yang sudah ada, buka **Buckets → Settings → Data Protection → Versioning** bila tersedia, lalu aktifkan versioning. Periksa status setelah disimpan.

Menangguhkan versioning tidak menghapus versi yang sudah ada. Pastikan pengaturan ini sesuai dengan kebutuhan retensi dan kapasitas sebelum mengubahnya.

### 12.2 Mengambil kembali versi lama

1. Buka bucket. Jika objek tersembunyi karena pernah dihapus, aktifkan **Show Deleted Objects** bila tersedia.
2. Klik nama objek untuk membuka **Object Details**, lalu buka tab **Versions**.
3. Pilih versi berdasarkan waktu dan Version ID; download versi yang dibutuhkan.
4. Periksa isi file hasil download.
5. Untuk menjadikannya isi aktif, upload kembali pada bucket dan key yang sama. Tindakan ini membuat versi terbaru dari konten tersebut.

Pemulihan memerlukan versi lama yang masih tersimpan dan izin baca yang sesuai. Pengaturan versioning tidak mengembalikan data yang sudah terhapus permanen sebelum versi/backup tersedia. [Rujukan versioning dan pemulihan](https://docs.rustfs.com/en/administration/data/object/versioning).

### 12.3 Memantau kapasitas

Versioning dapat membantu mempertahankan versi objek, tetapi menambah pemakaian disk dan tidak menggantikan backup di lokasi terpisah. Menghapus objek aktif belum tentu mengurangi kapasitas jika versi lama masih disimpan. Statistik ukuran/jumlah objek dapat diperbarui secara bertahap; gunakan informasi disk server dari administrator untuk memeriksa sisa kapasitas yang sebenarnya.

Rujukan: [versioning](https://docs.rustfs.com/en/administration/data/object/versioning), [bucket quota](https://docs.rustfs.com/en/administration/data/bucket/quota), dan [matriks kompatibilitas](https://docs.rustfs.com/en/reference/s3-compatibility).

## 13. Troubleshooting di dashboard

| Gejala | Yang diperiksa |
| --- | --- |
| Halaman `/` memberi `403` | Gunakan path `/rustfs/console/` pada port Console |
| Login gagal | Pilih Key Login; cocokkan Access Key/Secret Key dan server tujuan |
| Server Configuration gagal | Alamat S3 harus dapat dijangkau browser; periksa HTTPS/HTTP, port, dan origin bersama administrator |
| Menu atau bucket tidak terlihat | Periksa policy akun, server yang dipilih, filter, dan sesi login |
| Bucket terlihat tetapi isi ditolak | Izin mengetahui bucket berbeda dari `s3:ListBucket` untuk melihat objek |
| Upload gagal sebagian | Lihat status tiap file; ulangi hanya yang gagal setelah memeriksa jaringan dan kapasitas |
| File yang dicari tidak terlihat | Periksa bucket, prefix, huruf besar/kecil, filter, pagination, dan refresh |
| Preview gagal tetapi download berhasil | Periksa tipe file, Content-Type, dan dukungan browser |
| Copy URL memberi `AccessDenied` | Objek privat memerlukan link sementara yang valid atau izin baca publik yang disengaja |
| Link sementara tidak berlaku lagi | Buat link baru; periksa kedaluwarsa, alamat server, dan status key |
| Delete ditolak | Periksa izin, Object Lock/retention, versi, dan ketepatan objek |
| Bucket tidak dapat dihapus | Masih ada objek, versi lama, delete marker, atau upload multipart yang perlu diperiksa |

Untuk masalah container, port, environment, dan backup, gunakan [troubleshooting instalasi](README.md#8-troubleshooting). Penggunaan SDK, request API, CORS, dan endpoint backend ada di [Panduan Integrasi API](PANDUAN-INTEGRASI-API.md).
