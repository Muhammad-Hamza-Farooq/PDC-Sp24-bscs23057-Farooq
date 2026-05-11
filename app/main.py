from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from .db import (
    WebhookProcessResult,
    ensure_user_exists,
    get_conn,
    get_event,
    get_user,
    init_db,
    insert_event_if_new,
    list_events,
    mark_attempt,
    mark_failed,
    mark_processed,
    set_premium,
)

STUDENT_ID = "bscs23057"

app = FastAPI(title="StudySync Task 3 - Webhook Reliability")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Student-ID"],
)


@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.middleware("http")
async def add_student_id_header(request: Request, call_next):  # type: ignore[no-untyped-def]
    response: Response = await call_next(request)
    response.headers["X-Student-ID"] = STUDENT_ID
    return response


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/users/{user_id}")
def read_user(user_id: str) -> dict[str, Any]:
    conn = get_conn()
    try:
        user = get_user(conn, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return user
    finally:
        conn.close()


@app.post("/users/{user_id}/make-premium")
def make_premium(user_id: str) -> dict[str, Any]:
    conn = get_conn()
    try:
        set_premium(conn, user_id, True)
        conn.commit()
        return {"ok": True, "user": get_user(conn, user_id)}
    finally:
        conn.close()


@app.post("/users/{user_id}/make-free")
def make_free(user_id: str) -> dict[str, Any]:
    conn = get_conn()
    try:
        set_premium(conn, user_id, False)
        conn.commit()
        return {"ok": True, "user": get_user(conn, user_id)}
    finally:
        conn.close()


@app.get("/events")
def read_events(limit: int = 50) -> dict[str, Any]:
    conn = get_conn()
    try:
        return {"ok": True, "events": list_events(conn, limit=limit)}
    finally:
        conn.close()


def _process_clerk_event(conn, event: dict[str, Any], simulate_transient_failure: bool) -> WebhookProcessResult:
    event_type = event.get("type")
    data = event.get("data") or {}
    user_id = data.get("user_id")

    if not isinstance(event_type, str) or not event_type:
        raise ValueError("Invalid event: missing type")
    if not isinstance(user_id, str) or not user_id:
        raise ValueError("Invalid event: missing data.user_id")

    ensure_user_exists(conn, user_id)

    if event_type == "user.subscription.canceled":
        if simulate_transient_failure:
            raise RuntimeError("Simulated transient processing failure")
        set_premium(conn, user_id, False)
        return WebhookProcessResult(status="processed", message=f"Premium canceled for user {user_id}")

    return WebhookProcessResult(status="processed", message=f"Ignored event type {event_type}")


@app.post("/webhooks/clerk")
async def clerk_webhook(
    request: Request,
    x_simulate_failure: str | None = Header(default=None),
) -> dict[str, Any]:
    event = await request.json()
    if not isinstance(event, dict):
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    event_id = event.get("id")
    event_type = event.get("type")
    if not isinstance(event_id, str) or not event_id:
        raise HTTPException(status_code=400, detail="Missing event id")
    if not isinstance(event_type, str) or not event_type:
        raise HTTPException(status_code=400, detail="Missing event type")

    simulate_transient_failure = (x_simulate_failure or "").lower() in {"1", "true", "yes", "on"}

    conn = get_conn()
    try:
        is_new = insert_event_if_new(conn, event_id, event_type)
        if not is_new:
            existing = get_event(conn, event_id)
            if existing and existing.get("status") == "processed":
                conn.commit()
                return {"ok": True, "duplicate": True, "event_id": event_id}

        mark_attempt(conn, event_id)
        try:
            result = _process_clerk_event(conn, event, simulate_transient_failure=simulate_transient_failure)
            mark_processed(conn, event_id)
            conn.commit()
            return {"ok": True, "duplicate": False, "event_id": event_id, "result": result.__dict__}
        except Exception as e:
            mark_failed(conn, event_id, str(e))
            conn.commit()
            raise HTTPException(status_code=500, detail=f"Webhook processing failed: {e}")
    finally:
        conn.close()

