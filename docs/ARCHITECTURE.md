# Arsitektur Kode CookFit

## Gambaran umum

CookFit menggunakan **arsitektur monolit berlapis**: satu aplikasi Flask melayani halaman web dan API, sementara logika fitur dipisahkan ke modul service. Ini bukan kumpulan microservice.

```text
Browser
  ├── HTML dari templates/
  ├── CSS/JavaScript dari static/
  └── JavaScript memanggil endpoint JSON
             |
             v
Flask HTTP layer (app.py)
  ├── route halaman dan API
  ├── session dan autentikasi route
  └── meneruskan pekerjaan ke service
             |
             v
Feature services (services/*_service.py)
  ├── auth_service       akun dan profil
  ├── recipe_service     pantry dan pencocokan resep
  ├── calorie_service    nutrisi, BMR, dan TDEE
  ├── tracker_service    jurnal dan ringkasan harian
  └── shopping_service   daftar belanja
             |
             v
Persistence (services/database.py, services/persistent_store.py)
             |
       SQLite lokal / PostgreSQL deployment

Vercel: vercel.json -> api/index.py -> app.py
```

## Struktur folder

```text
Tugasrpl/
├── api/
│   └── index.py                 # Adapter entry point Flask untuk Vercel
├── docs/                        # Panduan, checklist, laporan, dan arsitektur
├── services/
│   ├── auth_service.py          # Akun dan profil pengguna
│   ├── calorie_service.py       # Perhitungan kalori dan nutrisi
│   ├── database.py              # Engine SQLAlchemy, schema, dan konfigurasi DB
│   ├── persistent_store.py      # Operasi penyimpanan fitur yang persisten
│   ├── recipe_service.py        # Katalog pantry dan rekomendasi resep
│   ├── shopping_service.py      # Logika daftar belanja
│   └── tracker_service.py       # Jurnal dan ringkasan nutrisi harian
├── static/
│   ├── css/style.css            # Gaya antarmuka
│   └── js/app.js                # Interaksi browser dan pemanggilan API
├── templates/
│   ├── index.html               # Halaman utama
│   └── login.html               # Halaman login dan registrasi
├── tests/                       # Unit test service dan test endpoint Flask
├── app.py                       # Konfigurasi Flask, route, dan perakitan service
├── requirements.txt             # Dependensi Python
└── vercel.json                  # Routing deployment Vercel
```

## Tanggung jawab dan batas antarbagian

- **`app.py` — lapisan HTTP dan composition root.** Membuat aplikasi Flask dan service yang dipakai bersama, memeriksa session pada route, mengubah request menjadi pemanggilan service, lalu membentuk response HTML/JSON. Aturan bisnis utama sebaiknya tetap berada di service, bukan ditambahkan panjang lebar ke route.
- **`services/*_service.py` — logika per fitur.** Tiap modul mengelompokkan perilaku yang berubah karena alasan fitur yang sama. Modul dapat diuji tanpa harus mengirim request melalui browser.
- **`services/database.py` dan `services/persistent_store.py` — akses data bersama.** Modul database mengatur koneksi dan schema. Persistent store mengelompokkan operasi SQL untuk jurnal, belanja, dan bahan pengguna; `auth_service.py` memakai database untuk data akun.
- **`templates/` dan `static/` — antarmuka.** Template dirender Flask; JavaScript berkomunikasi dengan endpoint Flask. Aset hanya memiliki satu sumber di `static/` agar tidak ada salinan CSS/JS yang mudah berbeda.
- **`api/index.py` dan `vercel.json` — adapter deployment.** Adapter mengekspor objek Flask untuk runtime Vercel. Pengembangan lokal tetap memakai `python app.py`.
- **`tests/` — verifikasi perilaku.** Test service fokus pada logika bisnis; test endpoint memeriksa kontrak HTTP dan integrasi route.
- **`docs/` — dokumentasi proyek.** Isinya tidak diimpor oleh aplikasi saat runtime.

## Alur request

1. Browser meminta halaman atau endpoint API ke aplikasi Flask.
2. Route di `app.py` memeriksa autentikasi dan validasi yang berkaitan dengan protokol HTTP.
3. Route memanggil service yang sesuai dan meneruskan identitas pengguna bila diperlukan.
4. Service menjalankan aturan fitur dan menggunakan persistence untuk membaca atau menyimpan data.
5. Route mengembalikan HTML atau JSON kepada browser.

Saat aplikasi berjalan di Vercel, `vercel.json` mengarahkan request ke `api/index.py`, yang mengimpor objek Flask dari `app.py`. Penyimpanan persisten deployment menggunakan PostgreSQL melalui konfigurasi database; lokal dapat menggunakan SQLite.

## Alasan memilih struktur ini

1. **Sesuai skala aplikasi.** CookFit adalah satu aplikasi web, jadi satu proses Flask dengan service per fitur lebih sederhana daripada microservice atau banyak lapisan abstrak.
2. **Tanggung jawab mudah ditemukan.** Route HTTP ada di `app.py`, aturan fitur di service bernama sesuai domain, dan query/schema dekat di modul persistence.
3. **Mendukung pengujian.** Service dapat diuji langsung; endpoint Flask dapat diuji terpisah melalui test client.
4. **Mengikuti konvensi Flask dan deployment yang ada.** `app.py`, `templates/`, dan `static/` tetap di root sehingga perintah lokal, konfigurasi Flask, dan adapter Vercel tidak perlu mencari jalur khusus.
5. **Tidak menggandakan frontend.** Satu folder `static/` menjadi sumber CSS dan JavaScript untuk lokal maupun deployment.

`app.py` saat ini juga menampung route untuk beberapa fitur. Untuk ukuran proyek ini, satu entry point membuat alur request tetap mudah ditelusuri. Jika jumlah route bertambah besar, kelompok route dapat dipindah ke Flask Blueprint per fitur; service dan kontrak API dapat dipertahankan sehingga refaktor tidak perlu mengubah logika bisnis.

## Cara menjalankan test

```powershell
python -m unittest discover -s tests -v
```
