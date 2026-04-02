# Modul 04 — FastAPI: `create_app()`, Router, dan Endpoint (`/health`, `/scrape`)

## 1) Tujuan Modul Ini

Memahami:
- bagaimana FastAPI app dibuat (`create_app()`),
- bagaimana router dipasang (`include_router`),
- bagaimana endpoint sederhana (`/health`) bekerja,
- bagaimana settings dipakai untuk mengisi response.
- bagaimana enqueue job scraping (`POST /scrape`) dan cek status (`GET /scrape/jobs/{job_id}`) bekerja.

## 2) File yang Dibahas

- `app/main.py`
- `app/api/routers/health.py`
- `app/api/routers/scrape.py`
- `app/schemas/scrape.py`

## 3) Pola `create_app()`

Di `app/main.py` kita memakai pola factory:

- `create_app()` membuat instance `FastAPI`
- `app = create_app()` menjadi objek yang dipakai `uvicorn`

Keuntungan pola ini:
- mudah untuk testing (bisa membuat app baru),
- konfigurasi app (middleware, routers, event handlers) terpusat,
- memudahkan scaling fitur tanpa bikin `main.py` berantakan.

## 4) Router vs Endpoint Langsung di `main.py`

Kita taruh endpoint di file router agar:
- per fitur bisa modular (misalnya `scrape.py`, `jobs.py`, `auth.py`),
- tim lebih mudah kerja paralel,
- route grouping & tags rapi di OpenAPI docs.

## 5) Endpoint `/health`

`/health` adalah endpoint paling dasar untuk:
- memastikan aplikasi hidup,
- dipakai oleh load balancer / monitoring,
- debugging cepat saat deploy.

Implementasi saat ini mengembalikan:
- `status: ok`
- `app`: `settings.app_name`
- `env`: `settings.environment`

## 6) Cara Menjalankan FastAPI

Pastikan dependencies ter-install, lalu jalankan:

```bash
uvicorn app.main:app --reload
```

Lalu buka:
- `GET /health`

Jika berhasil, kamu akan melihat JSON yang mirip:

```json
{
  "status": "ok",
  "app": "scrapper-video-data",
  "env": "development"
}
```

## 7) Next Step (Kaitannya dengan Plan)

Endpoint scraping sudah tersedia:

- `POST /scrape`
  - mengirim task ke Celery (background),
  - membuat `correlation_id` untuk tracing,
  - best-effort menyimpan status awal job ke MySQL (lihat Modul 07).
- `GET /scrape/jobs/{job_id}`
  - membaca status dari Celery result backend,
  - best-effort menambahkan field `db` (status versi MySQL) bila MySQL tersedia.

Untuk detail persistence (kol_video upsert + scrape_jobs), lihat Modul 07.

