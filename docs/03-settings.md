# Modul 03 — Konfigurasi dengan `pydantic-settings` + `.env`

## 1) Tujuan Modul Ini

Memahami kenapa dan bagaimana kita menyimpan konfigurasi (URL Redis, DSN MySQL, environment, dll) menggunakan **`pydantic-settings`**.

Kita ingin:
- konfigurasi bisa diubah tanpa edit code (cukup lewat env var),
- local dev nyaman (pakai `.env`),
- satu tempat sumber konfigurasi (single source of truth).

## 2) File yang Dibahas

- `app/core/settings.py`

## 3) Konsep: `BaseSettings`

`pydantic-settings` membaca nilai dari:

- environment variables (misalnya `CELERY_BROKER_URL`),
- file `.env` (opsional),
- default value di class (fallback).

Jadi urutan umumnya:
1) env var jika ada
2) `.env` jika ada
3) default

## 4) Isi `Settings` yang Kita Definisikan

Di `app/core/settings.py` kita punya beberapa kelompok konfigurasi:

- **App**
  - `app_name`
  - `environment`
  - `log_level`
- **MySQL**
  - `mysql_dsn` (masih placeholder, akan dipakai nanti)
- **Redis/Celery**
  - `redis_url`
  - `celery_broker_url`
  - `celery_result_backend`

## 5) `.env` untuk Local Development

Kamu bisa bikin file `.env` di root project (sejajar dengan `requirements.txt`).

Contoh `.env`:

```env
APP_NAME=scrapper-video-data
ENVIRONMENT=development
LOG_LEVEL=INFO

CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/1
REDIS_URL=redis://localhost:6379/0

# nanti saat MySQL repo sudah ada
MYSQL_DSN=mysql+pymysql://user:pass@localhost:3306/scrapper
```

## 6) Cara Akses Settings di Code

Kita membuat singleton:

- `settings = Settings()`

Lalu dipakai di file lain:

- `from app.core.settings import settings`
- `settings.celery_broker_url`

## 7) Kenapa `extra="ignore"`?

`extra="ignore"` berarti kalau `.env` atau environment berisi variabel lain yang tidak kita definisikan di class, aplikasi **tidak error**.

Ini berguna karena di environment nyata sering ada env var tambahan (misalnya dari OS/CI).

