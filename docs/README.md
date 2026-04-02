# Learning Modules — `scrapper-video-data`

Dokumen ini adalah materi belajar dari implementasi code yang sudah ada di repo ini. Materi dibagi per modul agar mudah dipahami dan dipraktikkan.

## Versi All-in-One

- [Semua Modul (All-in-One)](./00-all-modules.md)

## Daftar Modul

1. [Modul 01 — Gambaran Sistem & Alur](./01-overview.md)
2. [Modul 02 — Struktur Folder & Konvensi Import](./02-structure.md)
3. [Modul 03 — Konfigurasi dengan `pydantic-settings` + `.env`](./03-settings.md)
4. [Modul 04 — FastAPI: `create_app()`, Router, dan Endpoint Health](./04-fastapi.md)
5. [Modul 05 — Celery + Redis: Broker, Backend, Queue, Routing](./05-celery-redis.md)
6. [Modul 06 — Cara Menjalankan Lokal (API + Worker) & Verifikasi Cepat](./06-running-locally.md)
7. [Modul 07 — MySQL Persistence: `kol_video` Upsert + `scrape_jobs` Status + Idempotency](./07-mysql-persistence.md)

## Cara Baca yang Disarankan

- **Mulai dari Modul 01–04** untuk memahami FastAPI + config.
- Lanjut **Modul 05** untuk memahami konsep worker & queue.
- Tutup dengan **Modul 06** untuk menjalankan dan memverifikasi.
  - Setelah itu, baca **Modul 07** untuk memahami penyimpanan MySQL, idempotency, retry/backoff, dan observability.

