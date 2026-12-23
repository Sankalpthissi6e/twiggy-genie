"""Checks a running server from the outside, the way the judges will reach it.

Run with:  python scripts/check_live.py https://YOUR-ADDRESS.onrender.com
"""

import json
import sys
import urllib.error
import urllib.request


def call(url: str, body: dict | None = None, token: str = "") -> tuple[int, dict]:
    headers = {"Content-Type": "application/json", "Accept": "application/json",
               "User-Agent": "twiggy-check"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    try:
        # A sleeping free server can take about a minute to wake up.
        with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=120) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as error:
        return error.code, {}


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].startswith("http"):
        raise SystemExit(__doc__)
    site = sys.argv[1].strip().rstrip("/").removesuffix("/health")
    passed = True

    def check(name: str, ok: bool, detail: object = "") -> None:
        nonlocal passed
        passed = passed and ok
        print("PASS" if ok else "FAIL", "-", name, "" if ok else f"(got {detail})")

    print("Checking", site, "- this can take a minute if the server is asleep")
    try:
        code, health = call(f"{site}/health")
        check("server is online with 3000 dishes", health.get("dishes") == 3000, code)
        code, reply = call(f"{site}/api/eval/token", {
            "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})
        token = reply.get("token", "")
        check("test token works", bool(token), code)

        search = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "search_restaurants", "arguments": {"max_price": 300, "min_spice": 3}}}
        check("/mcp refuses a missing token", (code := call(f"{site}/mcp", search)[0]) == 401, code)
        code, reply = call(f"{site}/mcp", search, token)
        found = reply.get("result", {}).get("structuredContent", {}).get("restaurants", [])
        check("/mcp finds restaurants", bool(found), code)
    except (OSError, ValueError) as error:
        check("server can be reached", False, error)

    print("\nALL GOOD" if passed else "\nSomething failed. Send this output to get help.")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
