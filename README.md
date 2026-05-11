Muhammad Hamza Farooq - bscs23057

# Task 3 — Problem 2 (Coordination): Fault-tolerant Clerk Webhook Handler

This folder contains a minimal FastAPI backend + React website that prevents permanent state inconsistency when a Clerk cancellation webhook is dropped or fails transiently.

## What this implements (distributed systems pattern)
- **Idempotency / Deduplication**: stores `event_id` in a DB table with a UNIQUE constraint; duplicates are safely ignored.
- **Durable event storage**: webhook events are persisted before/while processing so failures are visible and retryable.
- **Retry-safe processing**: returning non-2xx on failure allows the sender (Clerk) to retry; retries are safe due to idempotency.
- **Student header middleware**: every response includes `X-Student-ID: bscs23057` (assignment requirement).

> Repo naming requirement (assignment): rename your GitHub repo to `PDC-Sp24-bscs23057-[Your-LastName]`.

## Setup
Create a virtual environment (recommended), then install deps:

```bash
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

## Run the API

```bash
uvicorn app.main:app --reload
```

The API starts at `http://127.0.0.1:8000`.

## Run the website (React)

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Then open the local link printed by Vite (usually `http://127.0.0.1:5173`).

## Run the demo simulation (proves failure then success)
In a second terminal (with the API running):

```bash
python scripts\simulate_webhook_failure_then_retry.py
```

What you should see:
- First webhook attempt intentionally fails (simulated transient error) → backend returns non-2xx.
- Second attempt retries the same `event_id` and succeeds.
- The user’s premium status ends up correctly downgraded.
- A third “duplicate delivery” attempt is ignored safely (idempotent).

## Notes about Clerk
This demo uses a simplified webhook payload structure and does not require Clerk credentials.
In a real integration you must verify Clerk webhook signatures (HMAC) using your Clerk webhook secret.

