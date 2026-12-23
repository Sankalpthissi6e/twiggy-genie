"""A quick check that the server can reach the database and the menu is loaded."""

from backend.db.connection import transaction


def health() -> dict:
    with transaction() as db:
        dishes = db.execute("select count(*) as n from dishes").fetchone()["n"]
    return {"status": "ok" if dishes else "menu not loaded", "dishes": dishes}
