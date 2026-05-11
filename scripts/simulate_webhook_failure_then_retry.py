from __future__ import annotations

import json
import os
import time
from typing import Any

import requests


BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8000")


def post_webhook(event: dict[str, Any], simulate_failure: bool) -> requests.Response:
    headers = {"Content-Type": "application/json"}
    if simulate_failure:
        headers["X-Simulate-Failure"] = "true"
    return requests.post(f"{BASE_URL}/webhooks/clerk", data=json.dumps(event), headers=headers, timeout=10)


def main() -> None:
    user_id = "user_123"
    event_id = f"evt_{int(time.time())}"
    event = {"id": event_id, "type": "user.subscription.canceled", "data": {"user_id": user_id}}

    r = requests.post(f"{BASE_URL}/users/{user_id}/make-premium", timeout=10)
    print("Make premium:", r.status_code, r.json())

    r1 = post_webhook(event, simulate_failure=True)
    print("\nAttempt 1 (expected failure):")
    print("status:", r1.status_code)
    try:
        print("body:", r1.json())
    except Exception:
        print("body:", r1.text)

    r2 = post_webhook(event, simulate_failure=False)
    print("\nAttempt 2 (retry, expected success):")
    print("status:", r2.status_code)
    print("body:", r2.json())

    r3 = post_webhook(event, simulate_failure=False)
    print("\nAttempt 3 (duplicate delivery, expected 200 duplicate=true):")
    print("status:", r3.status_code)
    print("body:", r3.json())

    u = requests.get(f"{BASE_URL}/users/{user_id}", timeout=10)
    print("\nFinal user state (expected is_premium=false):")
    print("status:", u.status_code)
    print("body:", u.json())

    print("\nCheck required header (expected X-Student-ID=bscs23057):")
    print("X-Student-ID:", u.headers.get("X-Student-ID"))


if __name__ == "__main__":
    main()

