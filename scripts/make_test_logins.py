"""Creates the two public test accounts from the README. Safe to run again.

Run with:  python -m scripts.make_test_logins https://YOUR-ADDRESS.onrender.com
"""

import sys

import httpx

# Public on purpose: these accounts hold no real data.
PASSWORD = "twiggy-demo-2026"
ACCOUNTS = [
    {"email": "veg@twiggy.example", "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru",
     "budget": 500, "address": "12 Test Street, Indiranagar"},
    {"email": "nonveg@twiggy.example", "diet": "nonveg", "allergens": ["shellfish"],
     "city": "Mumbai", "budget": 800, "address": "7 Test Lane, Bandra"},
]


def main() -> None:
    site = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
    for account in ACCOUNTS:
        login = {"email": account["email"], "password": PASSWORD}
        reply = httpx.post(f"{site}/api/auth/login", json=login, timeout=120)
        if reply.status_code == 401:
            reply = httpx.post(f"{site}/api/auth/signup", json={**account, **login}, timeout=120)
        print("ready" if reply.is_success else f"FAILED ({reply.text})", "-", account["email"])


if __name__ == "__main__":
    main()
