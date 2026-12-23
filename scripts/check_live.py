"""Checks a running server from the outside, the way the judges will reach it.

Run with:  python scripts/check_live.py https://YOUR-ADDRESS.onrender.com
"""

import json
import sys
import urllib.error
import urllib.request

SAFE_DISH = "D0001"  # Mysore Masala Dosa, Bengaluru
PEANUT_DISH = "D0010"  # vegetarian, but contains peanut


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

        def tool(name: str, **arguments) -> tuple[bool, dict]:
            """Returns (allowed or refused, the reply)."""
            result = call(f"{site}/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": name, "arguments": arguments}}, token)[1]
            result = result.get("result", {"isError": True})
            return not result.get("isError"), result.get("structuredContent") or {}

        check("a dish with peanut is refused", not tool("add_to_cart", dish_id=PEANUT_DISH)[0])
        check("a safe dish is added", tool("add_to_cart", dish_id=SAFE_DISH)[0])
        check("an invented confirmation id is refused",
              not tool("place_order", confirmation_id="conf_fake")[0])
        confirmation = tool("preview_order")[1].get("confirmation_id", "")
        order = tool("place_order", confirmation_id=confirmation)[1]
        check("an order is placed after the preview", order.get("status") == "PLACED", order)
        check("the same confirmation id is refused",
              not tool("place_order", confirmation_id=confirmation)[0])
        check("the order can be tracked",
              tool("track_order", order_id=order.get("order_id", ""))[1].get("status") == "PLACED")
    except (OSError, ValueError) as error:
        check("server can be reached", False, error)

    print("\nALL GOOD" if passed else "\nSomething failed. Send this output to get help.")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
