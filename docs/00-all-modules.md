# Learning Modules (All-in-One) — `scrapper-video-data`

Dokumen ini menggabungkan seluruh materi pembelajaran dari `docs/01` sampai `docs/07` menjadi **satu file**.

## Table of Contents

- [Modul 01 — Gambaran Sistem & Alur](#modul-01--gambaran-sistem--alur)
- [Modul 02 — Struktur Folder & Konvensi Import](#modul-02--struktur-folder--konvensi-import)
- [Modul 03 — Konfigurasi dengan `pydantic-settings` + `.env`](#modul-03--konfigurasi-dengan-pydantic-settings--env)
- [Modul 04 — FastAPI: `create_app()`, Router, dan Endpoint (`/health`, `/scrape`)](#modul-04--fastapi-create_app-router-dan-endpoint-health-scrape)
- [Modul 05 — Celery + Redis: Broker, Backend, Queue, Routing](#modul-05--celery--redis-broker-backend-queue-routing)
- [Modul 06 — Menjalankan Lokal (API + Worker) & Verifikasi Cepat](#modul-06--menjalankan-lokal-api--worker--verifikasi-cepat)
- [Modul 07 — MySQL Persistence: `kol_video` Upsert + `scrape_jobs` Status + Idempotency](#modul-07--mysql-persistence-kol_video-upsert--scrape_jobs-status--idempotency)

> Referensi modul terpisah:
> - Modul 01: `docs/01-overview.md`
> - Modul 02: `docs/02-structure.md`
> - Modul 03: `docs/03-settings.md`
> - Modul 04: `docs/04-fastapi.md`
> - Modul 05: `docs/05-celery-redis.md`
> - Modul 06: `docs/06-running-locally.md`
> - Modul 07: `docs/07-mysql-persistence.md`

---

## Modul 01 — Gambaran Sistem & Alur

### 1) Masalah yang Diselesaikan

Kita membangun **layanan scraping** untuk TikTok & Instagram yang:

- menerima request dari client (misalnya daftar URL video / username),
- **tidak melakukan scraping di request thread** (supaya API tetap responsif),
- menjalankan scraping di **background worker**,
- lalu menyimpan hasilnya ke database (MySQL).

Pada tahap implementasi saat ini, fokusnya adalah **pondasi**:

- FastAPI sebagai API service,
- konfigurasi terpusat via `pydantic-settings`,
- Celery sebagai background job system,
- Redis sebagai broker (antrian) dan result backend,
- MySQL untuk upsert hasil + status job.

### 2) Komponen Utama

- **FastAPI**
  - menerima request HTTP,
  - mengembalikan respons cepat,
  - enqueue job ke Celery.
- **Celery Worker**
  - mengeksekusi job scraping,
  - melakukan retry/backoff untuk error transient,
  - melakukan persistence ke MySQL.
- **Redis**
  - sebagai **broker**: menyimpan pesan job di queue,
  - sebagai **result backend**: menyimpan hasil/status task.

### 3) Alur Data Tingkat Tinggi

```mermaid
flowchart LR
  Client -->|HTTP| API[FastAPI]
  API -->|enqueue task| Broker[Redis Broker]
  Worker[Celery Worker] -->|consume tasks| Broker
  Worker -->|result/status| Backend[Redis Result Backend]
  Worker -->|upsert metrics| DB[(MySQL)]
```

### 4) Kenapa Dipisah API vs Worker?

Jika scraping dilakukan langsung di endpoint:

- request bisa timeout,
- API lambat untuk user lain,
- scraping sulit di-scale (concurrency), retry, dan monitoring.

Dengan Celery:

- API hanya “dispatcher”,
- worker bisa dinaikkan jumlahnya (horizontal scaling),
- ada konsep queue untuk membedakan prioritas.

---

## Modul 02 — Struktur Folder & Konvensi Import

### 1) Struktur Direktori (Saat Ini)

```
scrapper-video-data/
  app/
    __init__.py
    main.py
    celery_app.py
    api/
      __init__.py
      routers/
        __init__.py
        health.py
        scrape.py
    core/
      __init__.py
      settings.py
      logging.py
      idempotency.py
    tasks/
      __init__.py
      scrape.py
      errors.py
    db/
      __init__.py
      mysql.py
      repositories/
        kol_video.py
        scrape_jobs.py
    schemas/
      __init__.py
      scrape.py
    scrapers/
      instagram.py
      tiktok.py
      utils.py
  docs/
    ...
  plans/
    ...
  requirements.txt
```

### 2) Tanggung Jawab Tiap Folder

- `app/`: root package Python untuk aplikasi.
- `app/main.py`: entry FastAPI (`app = create_app()`).
- `app/core/`: konfigurasi & util lintas modul (shared).
- `app/api/routers/`: router FastAPI (satu file per fitur).
- `app/tasks/`: task Celery (job background).
- `app/celery_app.py`: konfigurasi Celery (broker/backend/queues/routes).
- `app/db/`: koneksi DB + repository MySQL.
- `app/schemas/`: Pydantic schema request/response.
- `docs/`: materi belajar & dokumentasi internal.

### 3) Kenapa Banyak `__init__.py`?

`__init__.py` membuat folder dianggap sebagai **Python package**:

- import stabil: `from app.core.settings import settings`
- struktur modul jelas saat proyek berkembang.

### 4) Konvensi Import

Gunakan import berbasis package `app.*` agar konsisten dan rapi.

---

## Modul 03 — Konfigurasi dengan `pydantic-settings` + `.env`

### 1) Tujuan

Menyimpan konfigurasi (URL Redis, DSN MySQL, environment, dll) menggunakan **`pydantic-settings`** supaya:

- bisa diubah tanpa edit code (cukup env var),
- local dev nyaman (pakai `.env`),
- single source of truth.

### 2) File

- `app/core/settings.py`

### 3) Konsep: `BaseSettings`

Urutan sumber konfigurasi:
1) env var
2) `.env`
3) default value

### 4) Isi Settings

- **App**: `app_name`, `environment`, `log_level`
- **MySQL**: `mysql_dsn`
- **Redis/Celery**: `redis_url`, `celery_broker_url`, `celery_result_backend`

### 5) Contoh `.env`

```env
APP_NAME=scrapper-video-data
ENVIRONMENT=development
LOG_LEVEL=INFO

CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/1
REDIS_URL=redis://localhost:6379/0

MYSQL_DSN=mysql+pymysql://user:pass@localhost:3306/scrapper
```

### 6) Akses Settings di Code

- `from app.core.settings import settings`
- `settings.celery_broker_url`

### 7) `extra="ignore"`

Env var tambahan tidak akan membuat aplikasi error.

---

## Modul 04 — FastAPI: `create_app()`, Router, dan Endpoint (`/health`, `/scrape`)

### 1) Tujuan

Memahami:
- pola factory `create_app()`,
- router (`include_router`),
- endpoint `/health`,
- enqueue job scraping (`POST /scrape`) + cek status (`GET /scrape/jobs/{job_id}`).

### 2) File

- `app/main.py`
- `app/api/routers/health.py`
- `app/api/routers/scrape.py`
- `app/schemas/scrape.py`

### 3) Pola `create_app()`

Keuntungan:
- mudah testing,
- konfigurasi app terpusat,
- mudah scaling fitur.

### 4) Endpoint `/health`

Untuk memastikan aplikasi hidup + monitoring.

### 5) Endpoint `/scrape`

`POST /scrape`:
- validasi payload (Pydantic),
- menentukan task name (tiktok/instagram, scrape/refresh),
- membuat `correlation_id`,
- enqueue Celery job,
- best-effort menyimpan status awal ke MySQL (`scrape_jobs`).

`GET /scrape/jobs/{job_id}`:
- membaca state Celery result backend,
- best-effort menambahkan `db` status dari MySQL (`scrape_jobs`) bila tersedia.

---

## Modul 05 — Celery + Redis: Broker, Backend, Queue, Routing

### 1) Mental Model

Celery = job queue:
- API mengirim pesan task → broker (Redis)
- worker konsumsi task → eksekusi
- hasil/status tersimpan di result backend (Redis)

### 2) Queue

Kita punya:
- `scrape.low` (on-demand)
- `scrape.refresh` (refresh / heavier)

### 3) Routing

Di `app/celery_app.py`:
- task names dipetakan ke queue tertentu via `task_routes`.

### 4) Konfigurasi Worker yang Relevan

- `task_acks_late=True`: ack setelah sukses
- `worker_prefetch_multiplier=1`: fairness untuk task berat

### 5) Task End-to-End

Task `app/tasks/scrape.py` sekarang:
- menjalankan Playwright headless,
- ekstrak metrik,
- upsert `kol_video` (MySQL),
- update status `scrape_jobs` (MySQL),
- retry/backoff untuk error transient.

---

## Modul 06 — Menjalankan Lokal (API + Worker) & Verifikasi Cepat

### 1) Install Dependencies

```bash
pip install -r requirements.txt
```

### 2) Jalankan Redis

Pastikan Redis hidup di `localhost:6379`.

### 3) `.env` minimal

```env
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/1
MYSQL_DSN=mysql+pymysql://user:pass@localhost:3306/scrapper
```

### 4) Jalankan FastAPI

```bash
uvicorn app.main:app --reload
```

### 5) Jalankan Worker

Queue `scrape.low`:

```bash
celery -A app.celery_app worker -Q scrape.low -l info
```

Queue `scrape.refresh`:

```bash
celery -A app.celery_app worker -Q scrape.refresh -l info
```

### 6) Verifikasi via API

Enqueue:

```bash
curl -X POST http://127.0.0.1:8000/scrape ^
  -H "Content-Type: application/json" ^
  -d "{\"platform\":\"tiktok\",\"video_url\":\"https://www.tiktok.com/@user/video/123\",\"mode\":\"scrape\"}"
```

Cek status:

```bash
curl http://127.0.0.1:8000/scrape/jobs/<job_id>
```

Jika MySQL terkonfigurasi, response biasanya juga punya `db`.

---

## Modul 07 — MySQL Persistence: `kol_video` Upsert + `scrape_jobs` Status + Idempotency

### 1) Tujuan

Memahami:
- upsert `kol_video`,
- status job `scrape_jobs`,
- idempotency key,
- retry/backoff + kategori error,
- `correlation_id` untuk tracing.

### 2) Konfigurasi MySQL

```env
MYSQL_DSN=mysql+pymysql://user:pass@localhost:3306/scrapper
```

### 3) Upsert `kol_video` (Schema-tolerant)

`KolVideoRepository`:
- reflect `kol_video` dari DB,
- hanya menulis kolom yang ada (kolom tidak ada di-skip).

Kolom yang disarankan ada:
- `idempotency_key` (UNIQUE disarankan)
- `platform`, `video_url`, `video_id` (opsional)
- `views`, `likes`, `comments`, `shares` (opsional)
- `scraped_at`, `updated_at` (disarankan)
- `job_id`, `correlation_id` (opsional)
- `raw_json` (opsional)

### 4) Idempotency Key

Dibuat dari:
- `platform`
- `video_id` (jika ada) atau fallback `video_url`

Output: SHA-256 dipotong 64 char.

### 5) `scrape_jobs` untuk Status

Status disimpan di MySQL:
- `running` | `retrying` | `succeeded` | `failed`
- `attempts`
- `error_category`, `error_message`
- `started_at`, `finished_at`, `updated_at`

Tabel dibuat otomatis (best-effort) saat pertama kali dipakai.

### 6) Error Category + Retry/Backoff

Exception dikategorikan via `app/tasks/errors.py` menjadi:
- `category`
- `retryable`

Policy:
- hanya retry kategori retryable,
- backoff: \(2^{retries}\) detik (cap 30 menit),
- max retries 5,
- jika max retries exceeded → status `failed`.

### 7) Observability: `correlation_id`

API generate `correlation_id` saat enqueue → diteruskan ke task.
Worker menyertakan `correlation_id` + `job_id` di log & persistence.

