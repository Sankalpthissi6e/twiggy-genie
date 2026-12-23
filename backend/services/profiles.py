"""User profiles: diet, allergens, city and budget, always saved in one clean form."""

import re

from backend.db.connection import transaction
from backend.services.errors import AppError

DIETS = {
    "veg": "veg", "vegetarian": "veg",
    "jain": "jain",
    "eggetarian": "eggetarian",
    "nonveg": "nonveg", "nonvegetarian": "nonveg",
}

CITIES = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "delhi": "Delhi", "newdelhi": "Delhi",
    "hyderabad": "Hyderabad",
    "chennai": "Chennai", "madras": "Chennai",
    "pune": "Pune", "poona": "Pune",
}

# Different words people use -> the word the dataset uses.
# "fish" is our own addition: the dataset has no tag for it.
ALLERGENS = {
    "peanut": ["peanuts", "groundnut", "groundnuts", "moongphali"],
    "tree_nut": ["tree_nuts", "treenut", "treenuts", "cashew", "cashews",
                 "almond", "almonds", "walnut", "walnuts", "pistachio", "pistachios"],
    "dairy": ["milk", "lactose", "paneer", "cheese", "butter", "ghee", "curd", "cream"],
    "gluten": ["wheat", "maida", "naan", "roti", "paratha", "puri", "noodles", "bread"],
    "soy": ["soya", "soybean", "soybeans", "tofu"],
    "egg": ["eggs"],
    "shellfish": ["prawn", "prawns", "shrimp", "shrimps", "crab", "crabs", "lobster"],
    "fish": ["fishes"],
}
ALLERGEN_WORDS = {word: name for name, words in ALLERGENS.items() for word in [name, *words]}

# Words that could mean two allergens. We block both, because guessing wrong is dangerous.
WIDE_WORDS = {"nut": ["peanut", "tree_nut"], "nuts": ["peanut", "tree_nut"],
              "seafood": ["fish", "shellfish"]}

PROFILE_FIELDS = ("id", "email", "diet", "allergens", "budget", "city", "address")


def clean_diet(text: str) -> str:
    diet = DIETS.get(re.sub(r"[^a-z]", "", text.lower()))
    if diet is None:
        raise AppError("INVALID_INPUT", f"Unknown diet: {text}",
                       "Use veg, jain, eggetarian or nonveg.", 422)
    return diet


def clean_city(text: str) -> str:
    city = CITIES.get(re.sub(r"[^a-z]", "", text.lower()))
    if city is None:
        raise AppError("INVALID_INPUT", f"We do not deliver in {text}.",
                       "Choose one of: " + ", ".join(sorted(set(CITIES.values()))), 422)
    return city


def clean_allergens(words: list[str]) -> list[str]:
    """'Groundnuts' and 'peanut' both become 'peanut'. Unknown words are kept, never dropped."""
    result = set()
    for word in words:
        key = re.sub(r"[^a-z]+", "_", word.lower()).strip("_")
        if key and key != "none":
            result.update(WIDE_WORDS.get(key) or [ALLERGEN_WORDS.get(key, key)])
    return sorted(result)


def city_centre(db, city: str) -> tuple[float, float]:
    """The middle point of a city's restaurants. Used when we have no exact location."""
    row = db.execute("select avg(lat) as lat, avg(lng) as lng from restaurants where city = %s",
                     [city]).fetchone()
    if row["lat"] is None:
        raise AppError("NOT_READY", "The menu data is not loaded yet.", "Run the seed script.", 503)
    return row["lat"], row["lng"]


def create_user(db, *, diet: str, allergens: list[str], city: str, budget: int | None,
                address: str | None = None, email: str | None = None,
                password_hash: str | None = None, is_eval: bool = False) -> dict:
    city = clean_city(city)
    lat, lng = city_centre(db, city)
    return db.execute(
        """insert into users (email, password_hash, diet, allergens, budget, city, address,
                              lat, lng, is_eval)
           values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning *""",
        [email, password_hash, clean_diet(diet), clean_allergens(allergens), budget, city,
         address or f"City centre, {city}", lat, lng, is_eval],
    ).fetchone()


def update_profile(user: dict, changes: dict) -> dict:
    """Change only the fields that were sent."""
    new = {**user, **changes}
    city = clean_city(new["city"])
    with transaction() as db:
        moved = city != user["city"]
        lat, lng = city_centre(db, city) if moved else (user["lat"], user["lng"])
        if moved and "address" not in changes:
            new["address"] = f"City centre, {city}"  # the old address is in another city
        return db.execute(
            """update users set diet = %s, allergens = %s, budget = %s, city = %s, address = %s,
                                lat = %s, lng = %s
               where id = %s returning *""",
            [clean_diet(new["diet"]), clean_allergens(new["allergens"]), new["budget"], city,
             new["address"], lat, lng, user["id"]],
        ).fetchone()


def public_profile(user: dict) -> dict:
    """What we show the user. Leaves out the password hash."""
    return {field: user[field] for field in PROFILE_FIELDS}
