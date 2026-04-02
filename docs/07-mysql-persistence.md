# Modul 07 — MySQL Persistence: `kol_video` Upsert + `scrape_jobs` Status + Idempotency

## 1) Tujuan Modul Ini

Setelah modul ini, kamu paham:

- bagaimana hasil scraping disimpan ke MySQL dengan **upsert** ke tabel `kol_video`,
- bagaimana sistem menyimpan status job ke tabel `scrape_jobs`,
- bagaimana **idempotency key** dibuat agar job “ulang” tidak bikin duplikasi,
- bagaimana **retry/backoff** dan **kategori error** bekerja,
- bagaimana `correlation_id` dipakai untuk tracing request → job → DB.

## 2) File yang Dibahas

- `app/db/mysql.py` — SQLAlchemy engine (MySQL)
- `app/db/repositories/kol_video.py` — repository upsert `kol_video`
- `app/db/repositories/scrape_jobs.py` — repository status job + auto-create tabel `scrape_jobs`
- `app/core/idempotency.py` — generator `idempotency_key`
- `app/tasks/errors.py` — error taxonomy + `categorize_exception`
- `app/tasks/scrape.py` — task Celery yang melakukan scraping + persist
- `app/api/routers/scrape.py` — enqueue job + expose status

## 3) Konfigurasi: `MYSQL_DSN`

Atur koneksi MySQL lewat env var:

```env
MYSQL_DSN=mysql+pymysql://user:pass@localhost:3306/scrapper
```

Catatan:

- DSN ini mengikuti format SQLAlchemy (`mysql+pymysql://...`).
- Pastikan database `scrapper` (atau nama DB kamu) sudah ada.
- Tabel `kol_video` diasumsikan **sudah ada** (repo melakukan reflect).

## 4) Tabel `kol_video` dan “Schema-tolerant Upsert”

Repository `KolVideoRepository` melakukan:

- **reflect** table `kol_video` dari database (mengambil kolom yang benar-benar ada),
- menyusun payload dari hasil scraping,
- **menulis hanya kolom yang ada** (kalau kolom tidak ada → di-skip).

Konsekuensi penting:

- Kamu bisa pakai `kol_video` yang sudah ada tanpa harus langsung migrasi besar.
- Tapi agar fitur lengkap bekerja, disarankan `kol_video` punya beberapa kolom berikut:
  - `idempotency_key` (disarankan UNIQUE)
  - `platform`
  - `video_url`
  - `video_id` (opsional)
  - `views`, `likes`, `comments`, `shares` (opsional sesuai kebutuhan)
  - `scraped_at`, `updated_at` (opsional tapi sangat berguna)
  - `job_id`, `correlation_id` (opsional untuk tracing)
  - `raw_json` (opsional untuk debug)

## 5) Idempotency Key

Idempotency key dibuat dari:

- `platform`
- identifier video terbaik yang tersedia:
  - prioritas `video_id` (kalau ada),
  - fallback `video_url`

Implementasinya ada di `app/core/idempotency.py`:

- SHA-256 digest dipotong menjadi 64 char (aman untuk `VARCHAR(64)`).

Tujuan idempotency:

- jika job yang sama diproses ulang (retry, re-enqueue), data **di-update**, bukan tambah baris baru.

## 6) Tabel `scrape_jobs` (Status Persistence)

Status job disimpan di MySQL via `ScrapeJobRepository`:

- `status`: `running` | `retrying` | `succeeded` | `failed`
- `attempts`: jumlah attempt (naik setiap worker mulai mencoba)
- `error_category` + `error_message` (ringkas, bukan traceback panjang)
- timestamps: `started_at`, `finished_at`, `updated_at`

Tabel `scrape_jobs` dibuat otomatis (best-effort) saat pertama kali dipakai.

## 7) Error Category + Retry/Backoff

Semua exception di task dikonversi menjadi:

- `category` (mis. `RateLimited`, `TransientNetwork`, `NotFound`, dll)
- `retryable` boolean

Heuristik ada di `app/tasks/errors.py`.

Kebijakan retry saat ini:

- hanya kategori **retryable** yang akan retry,
- backoff exponential berbasis `retries`:
  - \(countdown = 2^{retries}\) detik, dengan cap 30 menit
- `max_retries = 5`
- jika retries habis (max retries exceeded), job ditandai `failed`.

## 8) Observability: `correlation_id`

API akan generate `correlation_id` saat enqueue, lalu memasukkannya ke payload Celery.

Task worker:

- mengambil `job_id` dari `self.request.id`
- log selalu membawa `correlation_id` dan `job_id`
- status dan upsert juga menyimpan `correlation_id` jika kolom tersedia.

Dengan ini kamu bisa:

- cari log untuk satu request end-to-end,
- audit perubahan data di `kol_video` yang terkait satu job.

## 9) Contoh: Request/Response Endpoint

### Enqueue

`POST /scrape`

Body:

```json
{
  "platform": "tiktok",
  "video_url": "https://www.tiktok.com/@user/video/123",
  "mode": "scrape",
  "metadata": { "source": "manual" }
}
```

Response (202):

```json
{
  "job_id": "....",
  "correlation_id": "....",
  "platform": "tiktok",
  "mode": "scrape"
}
```

### Job status

`GET /scrape/jobs/{job_id}`

Response akan mengandung:

- status dari Celery backend (`state`, `ready`, `successful`)
- plus `db` (best-effort) dari `scrape_jobs` jika MySQL tersedia.
