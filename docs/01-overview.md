# Modul 01 — Gambaran Sistem & Alur

## 1) Masalah yang Diselesaikan

Kita membangun **layanan scraping** untuk TikTok & Instagram yang:

- menerima request dari client (misalnya daftar URL video / username),
- **tidak melakukan scraping di request thread** (supaya API tetap responsif),
- menjalankan scraping di **background worker**,
- lalu (nanti) menyimpan hasilnya ke database (MySQL).

Pada tahap implementasi saat ini, fokusnya adalah **pondasi**:

- FastAPI sebagai API service,
- konfigurasi terpusat via `pydantic-settings`,
- Celery sebagai background job system,
- Redis sebagai broker (antrian) dan result backend.

## 2) Komponen Utama

- **FastAPI**
  - menerima request HTTP,
  - mengembalikan respons cepat,
  - (nanti) enqueue job ke Celery.
- **Celery Worker**
  - mengeksekusi job scraping,
  - melakukan retry (nanti),
  - menjaga beban scraping agar tidak mengganggu API.
- **Redis**
  - sebagai **broker**: menyimpan pesan job di queue,
  - sebagai **result backend**: menyimpan hasil/status task (opsional tapi kita siapkan).

## 3) Alur Data Tingkat Tinggi

```mermaid
flowchart LR
  Client -->|HTTP| API[FastAPI]
  API -->|enqueue task| Broker[Redis Broker]
  Worker[Celery Worker] -->|consume tasks| Broker
  Worker -->|result/status| Backend[Redis Result Backend]
  Worker -->|upsert| DB[(MySQL)]:::future

classDef future fill:#eee,stroke:#bbb,color:#777;
```

Catatan:

- Node **MySQL** ditandai “future” karena repository/upsert belum kita implement.

## 4) Kenapa Dipisah API vs Worker?

Jika scraping dilakukan langsung di endpoint:

- request bisa timeout,
- API lambat untuk user lain,
- scraping sulit di-scale (concurrency), retry, dan monitoring.

Dengan Celery:

- API hanya “dispatcher”,
- worker bisa dinaikkan jumlahnya (horizontal scaling),
- ada konsep queue untuk membedakan prioritas.

## 5) Apa yang Sudah Ada di Code Saat Ini?

- **FastAPI app** dengan endpoint health `/health`
- **Settings** yang bisa dibaca dari environment / `.env`
- **Celery app** dengan queue & routing
- **Stub tasks** (placeholder) untuk memastikan routing bekerja

Modul berikutnya akan menjelaskan **pemetaan file** dan detail konfigurasi.
