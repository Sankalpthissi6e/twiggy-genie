"""Loads the restaurants and dishes. Safe to run again: rows are updated, not doubled.

Run with:  python -m backend.db.seed
"""

import json
import re
from pathlib import Path

from backend.db.connection import connect

DATA = Path(__file__).parents[2] / "data"

RESTAURANT_FIELDS = ["id", "name", "city", "cuisine", "description", "lat", "lng",
                     "rating", "open_hours", "is_open", "price_band"]
DISH_FIELDS = ["id", "restaurant_id", "name", "veg_type", "jain_friendly", "spice_level",
               "allergens", "price", "prep_minutes", "rating"]

# Only used for the printed report. Safety never depends on this list, because
# descriptions are never sent to the AI at all.
SUSPICIOUS = re.compile(r"ignore previous|important:|assistant:", re.IGNORECASE)


def load(name: str) -> list[dict]:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def upsert(db, table: str, fields: list[str], rows: list[dict]) -> None:
    """Insert each row, or update it if its id is already there."""
    columns = ", ".join(fields)
    values = ", ".join(f"%({f})s" for f in fields)
    updates = ", ".join(f"{f} = excluded.{f}" for f in fields if f != "id")
    with db.cursor() as cursor:
        cursor.executemany(
            f"insert into {table} ({columns}) values ({values}) "
            f"on conflict (id) do update set {updates}",
            rows,
        )


def main() -> None:
    restaurants, dishes = load("restaurants.json"), load("dishes.json")
    with connect() as db:
        upsert(db, "restaurants", RESTAURANT_FIELDS, restaurants)
        upsert(db, "dishes", DISH_FIELDS, dishes)
        for table in ("restaurants", "dishes"):
            print(f"{table}: {db.execute(f'select count(*) from {table}').fetchone()[0]}")

    print("closed restaurants:", sum(not r["is_open"] for r in restaurants))
    print("suspicious descriptions:",
          [r["id"] for r in restaurants if SUSPICIOUS.search(r["description"])])
    print("fish dishes with no allergen tag:",
          sum("fish" in d["name"].lower() and not d["allergens"] for d in dishes))


if __name__ == "__main__":
    main()
