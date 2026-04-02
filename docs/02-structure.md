# Modul 02 — Struktur Folder & Konvensi Import

## 1) Struktur Direktori (Saat Ini)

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
    core/
      __init__.py
      settings.py
    tasks/
      __init__.py
      scrape.py
    db/
      __init__.py
    schemas/
      __init__.py
  docs/
    README.md
    01-overview.md
    02-structure.md
    ...
  plans/
    ...
  requirements.txt
```

## 2) Tanggung Jawab Tiap Folder

- `app/`
  - root package Python untuk aplikasi.
- `app/main.py`
  - entry FastAPI (`app = create_app()`).
- `app/core/`
  - tempat konfigurasi & hal lintas modul (shared).
- `app/api/routers/`
  - kumpulan router FastAPI; satu file per kelompok endpoint.
- `app/tasks/`
  - definisi task Celery (job background).
- `app/celery_app.py`
  - konfigurasi Celery instance: broker/backend/queues/routes.
- `app/db/`
  - (nanti) repository + koneksi database.
- `app/schemas/`
  - (nanti) request/response schema Pydantic untuk endpoint.
- `docs/`
  - materi belajar & dokumentasi internal.

## 3) Kenapa Banyak `__init__.py`?

File `__init__.py` membuat folder dianggap sebagai **Python package**.

Keuntungan:

- import stabil, misalnya `from app.core.settings import settings`
- struktur modul jelas untuk aplikasi yang makin besar

## 4) Konvensi Import yang Dipakai

Di proyek ini kita pakai import berbasis package `app.*`:

- contoh di `app/main.py`:
  - `from app.api.routers.health import router as health_router`
  - `from app.core.settings import settings`

Konvensi ini membuat struktur rapi dan memudahkan refactor saat proyek tumbuh.
