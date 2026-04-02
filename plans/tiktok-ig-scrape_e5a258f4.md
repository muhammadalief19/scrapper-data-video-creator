---
name: tiktok-ig-scrape
overview: Membangun sistem scraping TikTok & Instagram menggunakan Playwright dengan FastAPI sebagai API gateway, Celery+Redis untuk background workers, dan MySQL untuk upsert ke tabel `kol video`.
todos:
  - id: setup-project
    content: Scaffold FastAPI + struktur folder + pydantic-settings config
    status: pending
  - id: setup-celery-redis
    content: Implement Celery app dengan Redis broker + routing queue
    status: pending
  - id: fastapi-dispatch-endpoints
    content: Buat endpoint POST /scrape dan GET status job
    status: pending
  - id: playwright-scraper-tiktok
    content: Implement extractor TikTok (selectors + parser metrik) using Playwright
    status: pending
  - id: playwright-scraper-instagram
    content: Implement extractor Instagram (selectors + parser metrik) using Playwright
    status: pending
  - id: mysql-upsert-kol-video
    content: Buat repository MySQL untuk upsert ke tabel kol_video
    status: pending
  - id: idempotency-retry-dlq-style
    content: Terapkan idempotency key, retry/backoff, kategori error
    status: pending
  - id: observability
    content: Correlation_id logs + simpan job status (tabel atau Redis) + error summary
    status: pending
  - id: testing-strategy
    content: Unit tests parser/normalization + integration tests dengan mock/stub
    status: pending
  - id: runbook-deployment
    content: "Dockerfile/runbook: jalankan MySQL, Redis, FastAPI, worker concurrency"
    status: pending
isProject: false
---

# Sistem Scraping TikTok & IG (FastAPI + Playwright + Celery + MySQL)

## Understanding Summary

- Membangun layanan scraping yang menerima request untuk TikTok/IG (mis. username atau daftar `video_url`).
- Scraping dieksekusi di background worker memakai `Playwright` (headless) agar request API tetap cepat.
- FastAPI berperan sebagai dispatcher + endpoint status.
- Hasil scraping langsung meng-update tabel MySQL `kol video` (upsert) untuk menyimpan metrik & metadata video.
- Sistem harus tahan error (timeout/network/DOM berubah): retry dengan backoff + idempotency.
- (Berdasarkan `plans/planning.md`) arsitektur disarankan memakai `Celery` + `Redis` untuk scaling paralel, retry, dan monitoring.

## Assumptions (harap konfirmasi)

- Scraping dilakukan pada konten yang sebagian besar bisa diakses via publik (tanpa login) atau kamu punya cookies/session untuk kasus yang butuh autentikasi.
- `kol video` memiliki kolom unik untuk idempotency (contoh asumsi: kombinasi `platform` + `video_url` atau `video_id`). Jika belum, kita akan menambahkan constraint/kolom bantu.
- Kamu ingin menyimpan metrik minimal: `views`, `likes`, `comments` (+ `shares`, `saves` jika tersedia), serta `captured/scraped_at`.
- Web scraping tidak dimaksudkan untuk bypass mekanisme keamanan yang tidak semestinya; gunakan session & rate limiting yang wajar.

## Decision Log

- Keputusan: gunakan `FastAPI` sebagai API gateway. Alasan: validasi request, OpenAPI, dan respons cepat.
- Keputusan: gunakan `Celery` + `Redis` untuk background jobs. Alasan: retry/backoff, concurrency worker, dan DLQ pattern yang jelas (mengacu ke `plans/planning.md`).
- Keputusan: gunakan `Playwright` untuk scraping TikTok & IG. Alasan: DOM scraping, auto-wait, dan handling render dinamis.
- Keputusan: hasil worker melakukan upsert ke MySQL pada tabel `kol video`. Alasan: sesuai requirement kamu (langsung update record yang ada).

## Final Design

### Arsitektur (High Level)

```mermaid
flowchart TD
  Client[Client/User] -->|HTTP request| FastAPI[FastAPI API]
  FastAPI -->|enqueue job| Celery[Celery Worker]
  Celery -->|Run Playwright| TikTokScraper[Scraper TikTok]
  Celery -->|Run Playwright| IGScraper[Scraper Instagram]
  TikTokScraper -->|parsed metrics| Repo[MySQL Repository]
  IGScraper -->|parsed metrics| Repo[MySQL Repository]
  Repo -->|upsert kol_video| MySQL[(MySQL Database)]
  Celery -->|status/progress| FastAPI
```

### Komponen yang Dibutuhkan

- `FastAPI API`
  - Endpoint untuk enqueue job scraping (`POST /scrape`).
  - Endpoint untuk cek status (`GET /scrape/jobs/{job_id}`).
- `Celery app`
  - Konfigurasi queue: misalnya `scrape.low` dan `scrape.refresh`.
  - Retry policy untuk error sementara (timeout, connection, deteksi rate limit).
- `Scraper Layer (Playwright)`
  - `BaseScraper` (interface) + implementasi `TikTokScraper` dan `InstagramScraper`.
  - Normalisasi input: URL -> canonical, ekstrak `video_id` jika memungkinkan.
  - Parser ekstraksi metrik + metadata (timestamp, caption, thumbnail, dsb).
- `Persistence Layer (MySQL)`
  - `KolVideoRepository` untuk upsert ke tabel `kol_video`.
  - `idempotency` strategy: `idempotency_key` dari `platform + canonical_video_id/video_url`.
- `Observability`
  - Structured logs per `correlation_id`.
  - Menyimpan job status (opsional: tabel `scrape_jobs` atau state di Redis) + error payload ringkas.

### Data Flow (End-to-End)

1. Client kirim request: platform (`tiktok`/`instagram`) + scope (mis. `username` atau list `video_urls`).
2. FastAPI memvalidasi payload (Pydantic), membuat `correlation_id`, lalu enqueues task Celery.
3. Worker mengeksekusi Playwright:

- Open halaman video/creator.
- Tunggu elemen kunci muncul (selectors strategy).
- Ekstrak metrik & metadata.

1. Worker menghitung metrik turunan (mis. `engagement_rate`) bila diperlukan.
2. Repository melakukan upsert ke `kol video` menggunakan unique key/idempotency key.
3. Job status di-update (success/failed + error class).

### Idempotency, Retry, dan Error Handling

- Idempotency
  - Gunakan `make_idempotency_key(platform, canonical_video_id, canonical_video_url)`.
  - Upsert menggunakan constraint unik, atau mekanisme `INSERT ... ON DUPLICATE KEY UPDATE`.
- Retry Policy
  - Retry dengan exponential backoff untuk transient errors (timeout, network reset, Playwright navigation timeout).
  - Tidak retry untuk error permanen (video tidak ditemukan, akses ditolak permanen), atau gunakan retry terbatas + fallback.
- Categorization Error
  - `NotFound`, `AuthRequired`, `RateLimited`, `SelectorChanged`, `TransientNetwork`.

### Mode Operasi

- `Single Video` scraping (cepat untuk update refresh).
- `Batch Creator` scraping (masuk akal untuk schedule harian/periodik).
- `Refresh Strategy`
  - Menentukan kapan record dianggap “stale” (mis. scraped_at > X jam), lalu enqueue job refresh.

## Implementation Todos

1. `setup-project`

- Scaffolding FastAPI app + config management (`pydantic-settings`).
- Tentukan struktur folder: `api/`, `tasks/`, `scrapers/`, `db/`, `schemas/`.

1. `setup-celery-redis`

- Buat `celery_app.py` dan task routing (mengikuti prinsip di `plans/planning.md`).

1. `fastapi-dispatch-endpoints`

- Implement `POST /scrape` untuk enqueue.
- Implement `GET /scrape/jobs/{job_id}` untuk status.

1. `playwright-scraper-tiktok`

- Implement navigasi + selectors + parser metrik TikTok.

1. `playwright-scraper-instagram`

- Implement navigasi + selectors + parser metrik IG.

1. `mysql-upsert-kol-video`

- Buat `KolVideoRepository.upsert(...)` sesuai skema tabel `kol video` yang ada.

1. `idempotency-retry-dlq-style`

- Terapkan idempotency key + retry/backoff + handling error classes.

1. `observability`

- Implement correlation_id logging + status persistence (tabel `scrape_jobs` bila diperlukan).

1. `testing-strategy`

- Unit tests untuk normalisasi URL dan parser.
- Integration tests dengan Playwright mock/stub (atau snapshot HTML jika memungkinkan).

1. `runbook-deployment`

- Dockerfile untuk FastAPI + worker.
- Dokumen cara menjalankan: MySQL, Redis, worker concurrency, dan cara lihat status job.

## Verification (Definition of Done)

- Request ke FastAPI berhasil enqueue task dan mengembalikan `job_id`.
- Worker berhasil scraping minimal 1 video per platform dan melakukan upsert ke tabel `kol video`.
- Retry bekerja saat terjadi timeout/transient error.
- Idempotency mencegah duplikasi record (atau update field dengan benar saat job diulang).

## Open Questions (yang akan menentukan detail implementasi)

- Skema kolom & unique key di tabel `kol video` (agar mapping upsert presisi).
- Apakah scraping TikTok/IG perlu login/session (dan format cookies/session yang kamu punya).
- Rate limit/proxy requirement (kalau mulai kena pembatasan).
