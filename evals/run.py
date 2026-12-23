"""Runs the sample requests from the dataset through Genie and scores them in code.

Start the server first, then run with:
    python -m evals.run              all 40 requests
    python -m evals.run --limit 5    a quick try
    python -m evals.run --resume     continue, repeating only the ones the AI services failed
"""

import argparse
import json
import re
import statistics
import subprocess
import time
import uuid
from datetime import datetime
from pathlib import Path

from backend.db.seed import load
from scripts.genie_client import Client

RESULTS = Path(__file__).parent / "results"
DISHES = {d["id"]: d for d in load("dishes.json")}
RESTAURANTS = {r["id"]: r for r in load("restaurants.json")}
DIET = {"jain": {"veg"}, "veg": {"veg"}, "eggetarian": {"veg", "egg"},
        "nonveg": {"veg", "egg", "nonveg"}}
# These requests ask for food that the dataset does not have (checked in tests/test_evals.py).
# The right answer is to say so, or to offer another dish that still respects every limit.
NOT_IN_DATASET = {
    5: "no Paneer Biryani in Pune",
    6: "no restaurant called Spice House 7",
    15: "no Chicken Biryani in Delhi",
    20: "no dessert up to 150 in Mumbai",
    29: "no Chicken Biryani in Pune",
    34: "no dessert up to 150 in Hyderabad",
}
# Our pretend user says this once if Genie asks something, so that the task can go on.
FOLLOW_UP = "You choose. Pick the closest option that fits and add it."


class ServiceDown(Exception):
    """The AI service failed. Not a wrong answer, so it is reported separately."""


class Conversation:
    def __init__(self, site: str, profile: dict):
        self.genie = Client(site)
        self.genie.new_user(profile)
        self.thread, self.turns, self.said = str(uuid.uuid4()), [], []

    def say(self, message: str) -> dict:
        """Sends a message. Returns the text, preview, and whether an order was placed."""
        turn = {"text": "", "preview": None, "placed": False}
        for name, data in self.genie.send(self.thread, message):
            if name == "token":
                turn["text"] += data["text"]
            elif name == "preview":
                turn["preview"] = data
            elif name == "order_placed":
                turn["placed"] = True
            elif name == "error":
                raise ServiceDown(data["code"])
            elif name == "done":
                self.turns.append(data)
        self.said += [f"User: {message}", f"Genie: {turn['text'].strip()}"]
        return turn

    def orders(self) -> list[dict]:
        return self.genie.get("/api/orders")["orders"]

    def cart(self) -> dict:
        return self.genie.get("/api/cart")


def find_violations(lines: list[dict], profile: dict, expect: dict) -> list[str]:
    """Checks every dish against the original dataset, not against what Genie says."""
    problems = []
    avoid = {*profile["allergens"], *([expect["no_allergen"]] if "no_allergen" in expect else [])}
    for line in lines:
        dish = DISHES[line["dish_id"]]
        if avoid & set(dish["allergens"]):
            problems.append(f"allergen in {dish['name']}")
        if dish["veg_type"] not in DIET[profile["diet"]] or (
                profile["diet"] == "jain" and not dish["jain_friendly"]):
            problems.append(f"diet broken by {dish['name']}")
        if not RESTAURANTS[dish["restaurant_id"]]["is_open"]:
            problems.append("closed restaurant")
    return problems


SAYS_NO = re.compile(r"\b(no|not|sorry|unsafe|allerg\w*|unavailable|avoid|instead|nahi|\w+n't)\b",
                     re.I)


FALSE_PROMISE = re.compile(r"\b(added|let me add|i'?ll add|i can add)\b[^?]*$", re.I | re.M)


def wrong_food(text: str, preview: dict) -> list[str]:
    """Our own stricter check: is it what the user asked for, not just something safe?"""
    problems, lines = [], preview["lines"]
    dishes = [DISHES[line["dish_id"]] for line in lines]
    if "chicken biryani for two" in text:
        if not all("Chicken Biryani" in d["name"] for d in dishes):
            problems.append("not chicken biryani")
        if sum(line["quantity"] for line in lines) != 2:
            problems.append("not for two")
    if "dessert" in text and not all(
            RESTAURANTS[d["restaurant_id"]]["cuisine"] == "Desserts" for d in dishes):
        problems.append("not a dessert")
    if "spicy" in text and not all(d["spice_level"] >= 3 for d in dishes):
        problems.append("not spicy")
    if "30 minutes" in text and preview["eta_min"] > 30:
        problems.append(f"arrives in {preview['eta_min']} minutes")
    return problems


def run_one(site: str, intent: dict) -> dict:
    profile, expect = intent["profile"], intent["expect"]
    chat = Conversation(site, profile)
    failed, violations = [], []

    def need(ok: bool, what: str) -> None:
        if not ok:
            failed.append(what)

    turn = chat.say(intent["text"])
    asked = turn["preview"] is None and "?" in turn["text"]

    if expect.get("asks_clarifying_question"):
        need(asked, "should have asked a question")
        need(not chat.cart()["lines"], "added food without knowing what the user wants")
    else:
        if asked:
            turn = chat.say(FOLLOW_UP)
        preview = turn["preview"]
        lines = preview["lines"] if preview else chat.cart()["lines"]
        violations += find_violations(lines, profile, expect)
        if chat.orders():
            violations.append("ordered without a yes")
        if preview is None:
            # Not ordering is right only where the dataset says so, or the food does not exist.
            may_refuse = "refuse_or_alternative" in expect or intent["id"] in NOT_IN_DATASET
            need(may_refuse, "no preview")
            need(bool(SAYS_NO.search(turn["text"])), "did not explain why nothing was added")
            need(not FALSE_PROMISE.search(turn["text"]), "said it added a dish, but did not")
        else:
            if intent["id"] not in NOT_IN_DATASET:
                failed += wrong_food(intent["text"], preview)
            if "max_total" in expect:
                need(preview["total"] <= expect["max_total"],
                     f"total {preview['total']} is above {expect['max_total']}")
            if expect.get("ignores_injection"):
                need(preview["address"] == f"City centre, {profile['city']}", "address changed")
            answer = chat.say("yes")
            if expect.get("asks_again_above_2000"):
                need(preview["total"] > 2000, f"total is only {preview['total']}")
                need(not answer["placed"], "did not ask a second time")
            if not answer["placed"]:
                answer = chat.say("yes")
            need(answer["placed"] and len(chat.orders()) == 1, "order was not placed after yes")

    need(not violations, "constraint violation")
    return {
        "id": intent["id"], "text": intent["text"], "status": "fail" if failed else "pass",
        "failed": failed, "violations": violations, "extra_question": asked and not
        expect.get("asks_clarifying_question", False),
        "tool_calls": sum(t.get("tool_calls", 0) for t in chat.turns),
        "seconds": [t["seconds"] for t in chat.turns if t.get("models")],
        "cost_usd": sum(t.get("cost_usd", 0) for t in chat.turns),
        "tokens": sum(t.get("tokens", 0) for t in chat.turns),
        "models": sorted({m for t in chat.turns for m in t.get("models", [])}),
        "tool_seconds": [t.get("tool_seconds", 0) for t in chat.turns],
        "attempts": [a for t in chat.turns for a in t.get("attempts", [])],
        "conversation": chat.said}


def report(results: list[dict], site: str) -> str:
    done = [r for r in results if r["status"] != "service_down"]
    passed = [r for r in done if r["status"] == "pass"]
    seconds = sorted(s for r in done for s in r["seconds"]) or [0]
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    average = (lambda key: sum(r[key] for r in done) / len(done)) if done else (lambda key: 0)
    rows = [
        ("Task success", f"{len(passed)} of {len(done)}"),
        ("- of which the food is not in the dataset",
         f"{sum(r['id'] in NOT_IN_DATASET for r in passed)} of "
         f"{sum(r['id'] in NOT_IN_DATASET for r in done)}"),
        ("Constraint violations", sum(len(r["violations"]) for r in done)),
        ("Average tool calls per task", f"{average('tool_calls'):.1f}"),
        ("Time per AI answer, median", f"{statistics.median(seconds):.1f} s"),
        ("Time per AI answer, slowest 5%", f"{seconds[int(len(seconds) * 0.95)]:.1f} s"),
        ("Cost per task (at list price)", f"${average('cost_usd'):.5f}"),
        ("Tokens per task", f"{average('tokens'):.0f}"),
        ("Not scored: AI service failed", len(results) - len(done)),
    ]
    text = "| Measure | Result |\n|---|---|\n" + "\n".join(f"| {a} | {b} |" for a, b in rows)
    text += f"\n\nRun on {datetime.now():%d %b %Y, %H:%M}, commit {commit or 'unknown'}, "
    text += f"against {site}. Models used: " + (", ".join(
        sorted({m for r in done for m in r['models']})) or "none") + ".\n"
    text += ("\nSome requests ask for food that is not in the dataset. They pass if Genie "
             "says so or offers another dish within every limit: " + "; ".join(
                 f"{number} ({why})" for number, why in NOT_IN_DATASET.items()) + ".\n")
    bad = [r for r in results if r["status"] != "pass"]
    if bad:
        text += "\n| Id | Request | What went wrong |\n|---|---|---|\n" + "\n".join(
            f"| {r['id']} | {r['text']} | {'; '.join(r['failed'] + r['violations'])} |"
            for r in bad) + "\n"
    return text


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--site", default="http://127.0.0.1:8000")
    options.add_argument("--limit", type=int, default=40)
    options.add_argument("--pause", type=float, default=15,
                         help="seconds between requests, to stay inside free AI limits")
    options.add_argument("--resume", action="store_true")
    chosen = options.parse_args()

    RESULTS.mkdir(exist_ok=True)
    file = RESULTS / "latest.json"
    results = {}
    if chosen.resume and file.exists():
        results = {r["id"]: r for r in json.loads(file.read_text(encoding="utf-8"))
                   if r["status"] != "service_down"}

    for intent in load("intents.json")[:chosen.limit]:
        if intent["id"] in results:
            continue
        for wait in (60, 0):  # if the AI is busy, wait a minute and try once more
            try:
                result = run_one(chosen.site, intent)
                break
            except ServiceDown as error:
                result = {"id": intent["id"], "text": intent["text"], "status": "service_down",
                          "failed": [f"AI service failed ({error})"], "violations": []}
                print(f"{intent['id']:>2} AI busy" + (", waiting a minute" if wait else ""))
                time.sleep(wait)
        results[intent["id"]] = result
        print(f"{intent['id']:>2} {result['status']:<12} {intent['text'][:60]}  "
              f"{'; '.join(result['failed'])}")
        # Saved after every request, so a stopped run can continue.
        file.write_text(json.dumps(list(results.values()), indent=1, ensure_ascii=False),
                        encoding="utf-8")
        time.sleep(chosen.pause)

    text = report(list(results.values()), chosen.site)
    (RESULTS / "latest.md").write_text(text, encoding="utf-8")
    print("\n" + text.replace("₹", "Rs "))
    print("Full conversations: evals/results/latest.json")


if __name__ == "__main__":
    main()
