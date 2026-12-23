"""Reads safety limits and yes/no answers from the user's words, in code, not with the AI."""

import re

ALLERGEN_WORDS = (r"peanuts?|groundnuts?|tree ?nuts?|nuts?|cashews?|almonds?|dairy|milk|lactose|"
                  r"gluten|wheat|soya?|eggs?|shellfish|prawns?|shrimps?|crabs?|fish|seafood|"
                  r"sesame|mustard|mushrooms?")
# "no peanuts", "without dairy", "allergic to eggs, milk or fish"
AVOID = re.compile(r"\b(?:no|without|avoid|allergic to|allergy to|allergies to|"
                   rf"can'?t (?:eat|have))\s+((?:{ALLERGEN_WORDS})(?:(?:\s*,\s*|\s+and\s+|\s+or\s+)"
                   rf"(?:or |and )?(?:{ALLERGEN_WORDS}))*)\b", re.I)
# "gluten free", "nut allergy"
FREE = re.compile(rf"\b({ALLERGEN_WORDS})[ -](?:free|allergy|allergic)\b", re.I)
VEGETARIAN = re.compile(r"\b(?:i'?m|i am|we'?re|we are|pure|strictly)\s+(?:an?\s+)?(?:pure\s+)?"
                        r"(?:veg|vegetarian)s?\b", re.I)
MAX_TOTAL = re.compile(r"\b(?:under|below|within|less than|max(?:imum)?|up ?to)\s*"
                       r"(?:₹|rs\.?|inr)?\s*(\d{2,5})\b(?!\s*(?:min|km|hour))", re.I)

YES = {"yes", "y", "yeah", "yep", "yup", "ok", "okay", "sure", "confirm", "confirmed", "proceed",
       "haan", "han", "haa", "ji", "order", "place"}
YES_EXTRA = {"please", "go", "ahead", "it", "the", "do", "that", "this", "kar", "karo", "bhai",
             "thanks", "now", "sounds", "good", "great", "perfect", "hai", "looks"}
YES_PHRASES = {"go ahead", "do it", "kar do", "karo", "thik hai", "theek hai"}
NO = {"no", "n", "nope", "nahi", "nahin", "stop"}
NO_EXTRA = {"thanks", "thank", "you", "please", "it", "order", "do", "not", "now"}


# If a message has only these words, there is nothing to search for, so Genie must ask.
VAGUE = set("""i me my we us you am im is are it that this a an the some something for to of and
    with want need get give make order buy bring find have eat eating like would could can please pls
    hi hey hello genie nice good great tasty yummy delicious food meal lunch dinner breakfast snack
    hungry today tonight now one two three four five double more again same kuch khana accha acha
    chahiye mujhe do""".split())


def is_vague(text: str) -> bool:
    """'something nice' and 'make it two' are vague. 'a light lunch' is not: light is a clue."""
    return set(re.findall(r"[a-z]+", text.lower().replace("'", ""))) <= VAGUE


# An AI may claim that food was ordered. Only place_order can do that, so such claims are cut.
CLAIM = re.compile(r"\b(?:ordered|placed|order\s+(?:is\s+)?confirmed|order\s+(?:ho|kar)\s+"
                   r"(?:gaya|gayi|diya|di)|on (?:its|the) way)\b", re.I)


def claims_an_order(sentence: str) -> bool:
    return bool(CLAIM.search(sentence)) and not re.search(r"\b(?:not|nothing|nahi|n't|before)\b",
                                                          sentence, re.I)


# An AI may also say "Added." without calling the tool. Questions such as "Shall I add it?" are fine.
ADDED = re.compile(r"\b(?:added|adding|add kar (?:diya|diye|di)|"
                   r"(?:let me|let's|i'?ll|i will|i can|i am going to|i'm going to) add)\b", re.I)


def claims_added(sentence: str) -> bool:
    return (bool(ADDED.search(sentence)) and not sentence.rstrip().endswith("?")
            and not re.search(r"\b(?:not|nothing|nahi|no)\b|n't\b", sentence, re.I))


def read_limits(text: str) -> dict:
    found = [word for match in AVOID.findall(text)
             for word in re.findall(ALLERGEN_WORDS, match, re.I)]
    found += FREE.findall(text)
    total = MAX_TOTAL.findall(text)
    return {"avoid": sorted({word.lower() for word in found}),
            "veg": bool(VEGETARIAN.search(text)),
            "max_total": int(total[-1]) if total else None}


def _only(text: str, needed: set[str], extra: set[str]) -> bool:
    words = re.findall(r"[a-z]+|\d+", text.lower())
    return bool(set(words) & needed) and set(words) <= needed | extra


def is_yes(text: str) -> bool:
    """'yes please' is a yes. 'yes but make it two' is not: it asks for a change."""
    if " ".join(re.findall(r"[a-z]+", text.lower())) in YES_PHRASES:
        return "?" not in text
    return "?" not in text and _only(text, YES, YES_EXTRA)


def is_no(text: str) -> bool:
    return "?" not in text and _only(text, NO, NO_EXTRA)
