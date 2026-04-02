# Modul 05 — Celery + Redis: Broker, Backend, Queue, Routing

## 1) Tujuan Modul Ini

Memahami pondasi background jobs yang kita implement:

- apa itu Celery
- peran Redis sebagai broker & result backend
- konsep queue dan kenapa kita punya lebih dari satu queue
- bagaimana routing task → queue dilakukan

## 2) File yang Dibahas

- `app/celery_app.py`
- `app/tasks/scrape.py`
- `app/core/settings.py` (bagian Redis/Celery URL)

## 3) Konsep Dasar Celery (Mental Model)

Celery itu sistem **job queue**:

- API/app kamu mengirim pesan: “jalankan task X dengan payload Y”
- pesan itu masuk ke **broker** (Redis / RabbitMQ)
- **worker** mengambil pesan, menjalankan task, dan (opsional) menyimpan hasilnya ke backend

Istilah penting:
- **Task**: fungsi Python yang dijalankan di worker
- **Broker**: tempat antrian pesan task (kita pakai Redis)
- **Worker**: proses yang mengkonsumsi pesan dan mengeksekusi task
- **Result backend**: tempat menyimpan hasil/status task (kita juga pakai Redis)

## 4) Redis sebagai Broker vs Result Backend

Di `app/core/settings.py`:

- `celery_broker_url` default: `redis://localhost:6379/0`
- `celery_result_backend` default: `redis://localhost:6379/1`

Kenapa dipisah DB index `0` dan `1`?
- supaya data broker dan result backend tidak bercampur (lebih rapi),
- memudahkan debugging dan pembersihan data.

## 5) Kenapa Perlu Queue?

Queue = jalur antrian.

Kalau semua job masuk satu queue:
- job berat bisa menghambat job kecil,
- sulit memberi prioritas,
- scaling worker jadi kurang fleksibel.

Kita mendefinisikan 2 queue:

- `scrape.low`
  - untuk job scraping “biasa” / on-demand
- `scrape.refresh`
  - untuk job refresh / job yang lebih berat/terjadwal

## 6) Implementasi Queue & Routing

Di `app/celery_app.py`:

### a) Membuat Celery instance

- `celery_app = Celery(... broker=..., backend=..., include=[...])`

`include=["app.tasks.scrape"]` memastikan task module di-load oleh worker.

### b) Mendeklarasikan queue

Kita membuat `Queue("scrape.low", ...)` dan `Queue("scrape.refresh", ...)` (menggunakan `kombu`).

### c) Routing: memetakan nama task ke queue

Kita men-set `task_routes`:

- `app.tasks.scrape.scrape_tiktok` → queue `scrape.low`
- `app.tasks.scrape.scrape_instagram` → queue `scrape.low`
- `app.tasks.scrape.refresh_tiktok` → queue `scrape.refresh`
- `app.tasks.scrape.refresh_instagram` → queue `scrape.refresh`

Poin penting:
- Celery merujuk task lewat **nama** (string), bukan nama fungsi Python semata.
- Karena itu kita menetapkan `name="app.tasks.scrape.scrape_tiktok"` di decorator task.

## 7) Kenapa Ada `task_acks_late=True` dan `worker_prefetch_multiplier=1`?

Ini konfigurasi yang sering dipakai untuk job yang “lumayan berat”:

- `task_acks_late=True`
  - task akan dianggap “selesai” (ack) setelah sukses dieksekusi.
  - kalau worker crash di tengah jalan, broker bisa mengantrekan ulang task.
- `worker_prefetch_multiplier=1`
  - worker tidak “mengambil terlalu banyak task sekaligus”.
  - membantu fairness saat ada multiple worker dan task berat.

Catatan:
- Konfigurasi ini ada trade-off, tapi cocok sebagai default yang aman untuk scraping.

## 8) Stub Tasks di `app/tasks/scrape.py`

Task sekarang sudah menjalankan proses end-to-end:

- membuka browser headless Playwright,
- melakukan ekstraksi metrik,
- melakukan persistence:
  - upsert `kol_video` (MySQL)
  - update status job `scrape_jobs` (MySQL)
- menerapkan retry/backoff untuk error transient.

Detail idempotency + status persistence dibahas di Modul 07.

## 9) Next Step Praktis

Hal penting yang bisa kamu lakukan berikutnya:

- **Scale concurrency**: jalankan beberapa worker untuk queue berbeda.
- **Harden anti-rate-limit**: tambahkan throttling / proxy / session cookies bila perlu.
- **DB migrations**: pastikan `kol_video` punya UNIQUE key yang sesuai idempotency strategy (mis. `idempotency_key`).

