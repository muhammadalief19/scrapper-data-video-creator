Bisa, dan untuk kebutuhan kamu saya **sangat sarankan pakai framework/task queue**, yaitu **Celery** (Python) + **Redis** sebagai broker.

Untuk scraper production, **tanpa framework** itu mungkin, tapi cepat jadi sulit di:

- retry/backoff,
- dead letter handling,
- monitoring,
- scaling worker paralel.

---

## Rekomendasi singkat

Untuk kasus KOL kamu:

- **Laravel**: producer event/job ke Redis
- **Python (Celery)**: consumer async + retry + idempotent upsert

Jadi jawabannya: **lebih baik pakai framework (Celery)**.

---

## Contoh implementasi Celery (siap pakai sebagai referensi)

Di bawah ini contoh minimal end-to-end:

### 1) `requirements.txt`

```txt
celery==5.4.0
redis==5.0.7
sqlalchemy==2.0.35
pymysql==1.1.1
```

### 2) `celery_app.py`

```python
from celery import Celery

celery_app = Celery(
    "kol_scraper",
    broker="redis://localhost:6379/0",
    backend="redis://localhost:6379/1",
)

celery_app.conf.update(
    task_default_queue="kol_scrape",
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Jakarta",
    enable_utc=True,
    task_acks_late=True,                 # safer for worker crash
    worker_prefetch_multiplier=1,        # avoid grabbing too many jobs
    task_default_retry_delay=30,         # default retry 30s
    task_routes={
        "tasks.scrape_creator_portfolio": {"queue": "kol_scrape"},
    },
)
```

### 3) `tasks.py`

```python
import hashlib
from datetime import datetime, timezone
from celery.utils.log import get_task_logger
from sqlalchemy import create_engine, text
from celery_app import celery_app

logger = get_task_logger(__name__)

DB_URL = "mysql+pymysql://user:pass@127.0.0.1:3306/app_satya_backend"
engine = create_engine(DB_URL, pool_pre_ping=True)

def normalize_url(url: str) -> str:
    return url.split("?")[0].strip()

def make_idempotency_key(platform: str, username: str, video_url: str) -> str:
    raw = f"{platform}:{username}:{normalize_url(video_url)}"
    return hashlib.sha256(raw.encode()).hexdigest()

def fake_scrape_metrics(platform: str, username: str, video_url: str) -> dict:
    # Ganti dengan logic scraper asli (Playwright/API/sumber lain)
    return {
        "views": 12000,
        "likes": 800,
        "comments": 120,
        "shares": 30,
        "saves": 45,
        "followers_count": 55000,
    }

@celery_app.task(
    bind=True,
    name="tasks.scrape_creator_portfolio",
    autoretry_for=(Exception,),
    retry_backoff=True,      # 1s,2s,4s,8s...
    retry_backoff_max=600,   # max 10 menit
    retry_jitter=True,
    max_retries=5,
)
def scrape_creator_portfolio(self, payload: dict):
    """
    payload contoh:
    {
      "correlation_id": "...",
      "creator_id": 123,
      "creator_account_id": 456,
      "platform": "instagram",
      "username": "namaakun",
      "video_links": ["https://instagram.com/p/abc", ...]
    }
    """
    correlation_id = payload.get("correlation_id")
    creator_account_id = payload["creator_account_id"]
    platform = payload["platform"]
    username = payload["username"]
    video_links = payload.get("video_links", [])

    logger.info(f"[{correlation_id}] start scrape {platform}@{username} links={len(video_links)}")

    processed = 0
    total_views = 0
    total_engagement = 0
    followers_count_latest = None

    with engine.begin() as conn:
        for raw_url in video_links:
            url = normalize_url(raw_url)
            idem_key = make_idempotency_key(platform, username, url)

            m = fake_scrape_metrics(platform, username, url)
            views = max(int(m["views"]), 0)
            likes = max(int(m["likes"]), 0)
            comments = max(int(m["comments"]), 0)
            shares = max(int(m["shares"]), 0)
            saves = max(int(m["saves"]), 0)
            followers_count_latest = max(int(m["followers_count"]), 0)

            engagement_rate = ((likes + comments + shares + saves) / views * 100) if views > 0 else 0.0

            # Upsert creator_videos berdasar (videoable_type, videoable_id, video_url)
            conn.execute(
                text("""
                INSERT INTO creator_videos
                    (videoable_type, videoable_id, video_url, platform, views, likes, comments, shares, saves, engagement_rate, scraped_at, created_at, updated_at)
                VALUES
                    (:vtype, :vid, :url, :platform, :views, :likes, :comments, :shares, :saves, :engagement_rate, :scraped_at, NOW(), NOW())
                ON DUPLICATE KEY UPDATE
                    views = VALUES(views),
                    likes = VALUES(likes),
                    comments = VALUES(comments),
                    shares = VALUES(shares),
                    saves = VALUES(saves),
                    engagement_rate = VALUES(engagement_rate),
                    scraped_at = VALUES(scraped_at),
                    updated_at = NOW()
                """),
                {
                    "vtype": "App\\Models\\CreatorAccount",
                    "vid": creator_account_id,
                    "url": url,
                    "platform": platform,
                    "views": views,
                    "likes": likes,
                    "comments": comments,
                    "shares": shares,
                    "saves": saves,
                    "engagement_rate": engagement_rate,
                    "scraped_at": datetime.now(timezone.utc),
                },
            )

            processed += 1
            total_views += views
            total_engagement += engagement_rate

        avg_views = int(total_views / processed) if processed else 0
        avg_er = float(total_engagement / processed) if processed else 0.0

        # Update summary creator_accounts (scraper-only fields)
        conn.execute(
            text("""
            UPDATE creator_accounts
            SET followers_count = :followers_count,
                avg_views = :avg_views,
                engagement_rate = :engagement_rate,
                updated_at = NOW()
            WHERE id = :id
            """),
            {
                "followers_count": followers_count_latest or 0,
                "avg_views": avg_views,
                "engagement_rate": avg_er,
                "id": creator_account_id,
            },
        )

    logger.info(f"[{correlation_id}] done processed={processed}")
    return {"processed": processed}
```

### 4) Menjalankan worker

```bash
celery -A celery_app.celery_app worker -Q kol_scrape -l info
```

---

## Cara kirim task dari Laravel (contoh konsep)

Di sisi Laravel, setelah transaksi sukses (`afterCommit`), kirim payload ke Redis queue yang dibaca Celery.
Kalau mau super cepat implementasi, bisa publish JSON via Redis list/channel; Celery juga bisa consume dari broker Redis langsung selama format task sesuai Celery.

Jika kamu mau, next saya bisa kasih **contoh Laravel producer** (job/event listener) yang langsung memanggil task Celery dengan payload persis dari `CreatorService::createListing()`.

---

Iya, pertanyaanmu nyambung semua, jadi aku jawab sekaligus biar utuh.

## 1) Perlu framework atau tidak untuk scraper?

**Bisa tanpa framework**, tapi untuk kebutuhan kamu (async, retry, worker paralel, DLQ) **lebih aman pakai framework task queue**.

- Tanpa framework: pakai Python script + Redis pub/sub/list manual
  - cepat untuk PoC
  - tapi retry/backoff/idempotency/monitoring jadi kamu rakit sendiri
- Dengan framework (rekomendasi): **Celery + Redis**
  - sudah ada queue, worker concurrency, retry, scheduling, task routing
  - cocok dengan desain di `docs/kol/08-kol-scraper-integration-brainstorm.md`

---

## 2) Contoh implementasi Celery (minimal tapi production-oriented)

### `celery_app.py`

```python
from celery import Celery

celery_app = Celery(
    "kol_scraper",
    broker="redis://localhost:6379/0",
    backend="redis://localhost:6379/1",
)

celery_app.conf.update(
    task_default_queue="kol.scrape",
    task_acks_late=True,                 # ack setelah task selesai
    worker_prefetch_multiplier=1,        # lebih aman untuk task scraping
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_time_limit=120,                 # hard timeout
    task_soft_time_limit=90,             # soft timeout
    task_routes={
        "tasks.scrape_creator_portfolio": {"queue": "kol.scrape"},
    },
)
```

### `tasks.py`

```python
import hashlib
from celery.utils.log import get_task_logger
from celery import Task
from celery_app import celery_app

logger = get_task_logger(__name__)

class BaseTaskWithRetry(Task):
    autoretry_for = (Exception,)
    retry_backoff = True
    retry_backoff_max = 600
    retry_jitter = True
    max_retries = 5

def make_idempotency_key(platform: str, username: str, video_url: str) -> str:
    raw = f"{platform}:{username}:{video_url}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

@celery_app.task(bind=True, base=BaseTaskWithRetry, name="tasks.scrape_creator_portfolio")
def scrape_creator_portfolio(self, payload: dict):
    """
    payload contoh:
    {
      "correlation_id": "...",
      "creator_account_id": 456,
      "platform": "instagram",
      "username": "namaakun",
      "video_links": ["https://instagram.com/p/abc123"],
      "requested_by": 99
    }
    """
    correlation_id = payload.get("correlation_id")
    platform = payload["platform"]
    username = payload["username"]
    links = payload.get("video_links", [])

    logger.info("scrape_start", extra={
        "correlation_id": correlation_id,
        "platform": platform,
        "username": username,
        "count_links": len(links),
    })

    for url in links:
        idem = make_idempotency_key(platform, username, url)

        # 1) normalize URL
        normalized_url = url.split("?")[0]

        # 2) scrape metrics (dummy)
        metrics = {
            "views": 1000,
            "likes": 120,
            "comments": 10,
            "shares": 5,
            "saves": 8,
        }
        views = max(metrics["views"], 1)
        engagement_rate = ((metrics["likes"] + metrics["comments"] + metrics["shares"] + metrics["saves"]) / views) * 100

        # 3) upsert ke DB (pseudo)
        # upsert_creator_video(videoable_type, videoable_id, normalized_url, metrics, engagement_rate, scraped_at, idem)
        # update_creator_account_summary(creator_account_id)

        logger.info("scrape_item_ok", extra={
            "correlation_id": correlation_id,
            "idempotency_key": idem,
            "url": normalized_url,
        })

    logger.info("scrape_done", extra={"correlation_id": correlation_id})
    return {"status": "ok", "processed": len(links)}
```

### Trigger dari Laravel (publish ke worker Celery)

Paling simpel: Laravel kirim HTTP ke service Python yang enqueue Celery task, atau Laravel push payload ke Redis key/list yang dibaca gateway Python.  
Kalau mau direct dari Python side:

```python
# contoh producer dari Python lain/service API
from tasks import scrape_creator_portfolio

scrape_creator_portfolio.delay({
    "correlation_id": "req-123",
    "creator_account_id": 456,
    "platform": "instagram",
    "username": "namaakun",
    "video_links": ["https://instagram.com/p/abc123"],
    "requested_by": 99
})
```

### Jalankan worker

```bash
celery -A celery_app.celery_app worker -Q kol.scrape -l info --concurrency=4
```

---

## 3) “Kalau worker jalan bersamaan, apakah sudah queue?”

Kalau kamu pakai Celery seperti di atas: **ya, sudah queue**.

- Banyak worker paralel **mengonsumsi antrean yang sama**
- Setiap message/task diproses sekali oleh salah satu worker (dengan ack semantics)
- Retry masuk antrean lagi
- Bisa tambah queue prioritas (mis. `kol.scrape.high`, `kol.scrape.refresh`)

### Catatan penting

“Punya banyak worker” **belum otomatis aman** kalau tidak ada:

- idempotency key
- retry policy
- ack-late + timeout
- DLQ / failed-task handling

Di desain dokumen kamu, ini sudah diarahkan dengan benar.

---

Kalau kamu mau, next aku kasih contoh **struktur project Python scraper** (FastAPI + Celery + Redis + SQLAlchemy) supaya tinggal plug ke Laravel event yang sudah kamu bangun.

---

Sip, ini contoh **minimal tapi real** untuk implementasi **queue + Celery** pada kasus scraper KOL kamu.

## 1) Python Celery App (`celery_app.py`)

```python
from celery import Celery

celery_app = Celery(
    "kol_scraper",
    broker="redis://localhost:6379/0",
    backend="redis://localhost:6379/1",
)

celery_app.conf.update(
    task_routes={
        "tasks.scrape_creator_portfolio": {"queue": "kol_scrape"},
    },
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Jakarta",
    enable_utc=True,
    task_acks_late=True,  # penting untuk reliability
    worker_prefetch_multiplier=1,  # hindari ambil task kebanyakan
)
```

---

## 2) Task Celery (`tasks.py`)

```python
import hashlib
from celery.utils.log import get_task_logger
from celery_app import celery_app

logger = get_task_logger(__name__)

@celery_app.task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,      # exponential backoff
    retry_backoff_max=600,   # max 10 menit
    retry_jitter=True,
    max_retries=5
)
def scrape_creator_portfolio(self, payload: dict):
    """
    payload contoh:
    {
      "event_name": "creator.video_portfolio.sync_requested",
      "creator_account_id": 456,
      "platform": "instagram",
      "username": "akunabc",
      "video_links": ["https://instagram.com/p/abc123"],
      "correlation_id": "...",
      "idempotency_key": "..."
    }
    """
    correlation_id = payload.get("correlation_id")
    platform = payload["platform"]
    username = payload["username"]
    links = payload.get("video_links", [])

    logger.info(
        "start scrape | correlation_id=%s | platform=%s | username=%s | links=%s",
        correlation_id, platform, username, len(links)
    )

    # TODO: panggil modul scraper asli kamu di sini
    # metrics = scrape(platform, username, links)

    # TODO: upsert ke DB creator_videos + update creator_accounts
    # upsert_metrics(payload, metrics)

    logger.info("done scrape | correlation_id=%s", correlation_id)
    return {"status": "ok", "processed_links": len(links)}
```

---

## 3) Menjalankan Worker Celery

```bash
celery -A celery_app.celery_app worker -Q kol_scrape -l info --concurrency=4
```

- `--concurrency=4` = 4 worker process paralel
- Karena pakai queue (`kol_scrape`), task otomatis diantrikan dan dibagi ke worker

---

## 4) Laravel Producer (kirim task ke Celery via Redis)

Karena Celery pakai protokol sendiri, cara termudah dan stabil:

- Laravel publish event ke Redis stream/list **ATAU**
- Laravel call endpoint kecil Python yang lalu `delay()` ke Celery

Contoh paling simpel: Laravel kirim HTTP ke Python dispatcher.

### Laravel service (contoh)

```php
<?php

namespace App\Services\Kol;

use Illuminate\Support\Facades\Http;
use Illuminate\Support\Str;

class ScraperDispatcher
{
    public function dispatchPortfolioSync(array $data): void
    {
        $payload = [
            'event_name' => 'creator.video_portfolio.sync_requested',
            'event_version' => 1,
            'occurred_at' => now()->toIso8601String(),
            'correlation_id' => (string) Str::uuid(),
            'idempotency_key' => hash(
                'sha256',
                ($data['platform'] ?? '').'|'.($data['username'] ?? '').'|'.implode(',', $data['video_links'] ?? [])
            ),
            'creator_account_id' => $data['creator_account_id'] ?? null,
            'platform' => $data['platform'] ?? null,
            'username' => $data['username'] ?? null,
            'video_links' => $data['video_links'] ?? [],
            'requested_by' => $data['requested_by'] ?? null,
        ];

        Http::timeout(5)->post(config('services.scraper.dispatch_url').'/dispatch/scrape', $payload);
    }
}
```

> Trigger-nya dipanggil **setelah DB commit sukses** (sesuai desain kamu).

---

## 5) Python Dispatcher API (FastAPI) -> Celery

```python
from fastapi import FastAPI
from pydantic import BaseModel
from tasks import scrape_creator_portfolio

app = FastAPI()

class ScrapePayload(BaseModel):
    event_name: str
    event_version: int
    occurred_at: str
    correlation_id: str
    idempotency_key: str
    creator_account_id: int | None = None
    platform: str
    username: str
    video_links: list[str]
    requested_by: int | None = None

@app.post("/dispatch/scrape")
def dispatch_scrape(payload: ScrapePayload):
    task = scrape_creator_portfolio.delay(payload.model_dump())
    return {"queued": True, "task_id": task.id}
```

---

## Jawaban pertanyaanmu: “kalau worker jalan bersamaan, sudah queue?”

**Ya**, kalau pakai Celery + Redis seperti di atas:

- task masuk queue dulu,
- worker paralel ambil task dari queue,
- jadi aman untuk concurrency,
- bisa retry, backoff, dan nanti bisa tambah DLQ strategy.

---

Kalau kamu mau, saya bisa lanjut kasih versi **production-ready** (dengan Redis lock untuk idempotency + dead-letter queue pattern + monitoring Flower).
