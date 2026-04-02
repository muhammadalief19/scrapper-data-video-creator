# Modul 06 — Menjalankan Lokal (API + Worker) & Verifikasi Cepat

## 1) Tujuan Modul Ini

Kamu bisa:
- install dependencies,
- menjalankan FastAPI,
- menjalankan Celery worker untuk queue tertentu,
- melakukan verifikasi cepat bahwa wiring Celery + Redis berjalan.

## 2) Prasyarat

- Python terpasang dan bisa menjalankan `python`.
- Redis berjalan lokal di `localhost:6379`.
  - (kamu bisa pakai Redis Windows binary, WSL, atau Docker—yang penting endpointnya sama)

## 3) Install Dependencies

Di root project:

```bash
pip install -r requirements.txt
```

## 4) (Opsional) Buat `.env`

Buat file `.env` di root project. Contoh minimal:

```env
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/1

# MySQL (untuk persistence)
MYSQL_DSN=mysql+pymysql://user:pass@localhost:3306/scrapper
```

Tanpa `.env` pun bisa, karena sudah ada default di `Settings`.

## 5) Menjalankan FastAPI

```bash
uvicorn app.main:app --reload
```

Cek:
- `GET /health`

## 6) Menjalankan Celery Worker

### Worker untuk queue `scrape.low`

```bash
celery -A app.celery_app worker -Q scrape.low -l info
```

### Worker untuk queue `scrape.refresh`

```bash
celery -A app.celery_app worker -Q scrape.refresh -l info
```

Catatan:
- Kamu bisa menjalankan **dua worker** di terminal berbeda untuk masing-masing queue.

## 7) Verifikasi Cepat (Via Endpoint API)

Endpoint enqueue sudah tersedia, jadi verifikasi paling mudah:

1) Jalankan FastAPI (`uvicorn ...`)
2) Jalankan worker queue `scrape.low`
3) Kirim request:

```bash
curl -X POST http://127.0.0.1:8000/scrape ^
  -H "Content-Type: application/json" ^
  -d "{\"platform\":\"tiktok\",\"video_url\":\"https://www.tiktok.com/@user/video/123\",\"mode\":\"scrape\"}"
```

Response akan mengembalikan `job_id` dan `correlation_id`.

Lalu cek status:

```bash
curl http://127.0.0.1:8000/scrape/jobs/<job_id>
```

Jika MySQL terkonfigurasi, response biasanya juga akan punya field `db` (status dari tabel `scrape_jobs`).

## 8) Troubleshooting Cepat

- Jika worker error “Cannot connect to redis”:
  - pastikan Redis hidup dan URL benar (`redis://localhost:6379/0`).
- Jika error MySQL / DSN:
  - pastikan `MYSQL_DSN` benar dan database bisa diakses.
- Jika task tidak dikenali:
  - pastikan `include=["app.tasks.scrape"]` ada di `app/celery_app.py`,
  - pastikan `app/tasks/scrape.py` ter-load dan task `name=...` sesuai `task_routes`.
- Jika task terkirim tapi tidak dieksekusi:
  - pastikan kamu menjalankan worker dengan queue yang sesuai (`-Q scrape.low` atau `-Q scrape.refresh`),
  - cek routing di `task_routes`.

