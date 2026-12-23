"""Creates the tables. Safe to run again: files that already ran are skipped.

Run with:  python -m backend.db.migrate
"""

from pathlib import Path

from backend.db.connection import connect

FOLDER = Path(__file__).parent / "migrations"


def main() -> None:
    with connect() as db:  # everything succeeds together, or nothing is saved
        db.execute("create table if not exists schema_migrations (name text primary key)")
        db.execute("alter table schema_migrations enable row level security")
        done = {row[0] for row in db.execute("select name from schema_migrations")}
        for file in sorted(FOLDER.glob("*.sql")):
            if file.name in done:
                print(f"skip  {file.name} (already done)")
                continue
            db.execute(file.read_text(encoding="utf-8"))
            db.execute("insert into schema_migrations values (%s)", [file.name])
            print(f"ran   {file.name}")
    print("Database tables are ready.")


if __name__ == "__main__":
    main()
