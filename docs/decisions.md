# Decision log

## 1. Limits said in the chat go into the tools (23 Dec 2026)

- **What:** `search_restaurants`, `get_menu` and `add_to_cart` got an optional `avoid_allergens`.
  `get_menu` and `add_to_cart` also got an optional `veg_only`.
- **Why:** someone can say "no peanuts, I am vegetarian" in the chat without saving it in the
  profile. The server could not enforce that before.
- **Affected phases:** 2 (tools) and 3 (Genie). Old calls still work, because both are optional.
- **Tests:** `test_an_allergy_said_only_in_the_chat_is_kept`, and the saved contract.

## 2. No langchain-mcp-adapters (23 Dec 2026)

- **What:** Genie uses the official MCP client directly.
- **Why:** the adapter opens a new connection for each tool call. One connection per message is
  faster, and there is one less package to explain.

## 3. Code decides when to ask (23 Dec 2026)

- **What failed:** in the first real eval run, "something nice" (request 4) got Pav Bhaji instead of
  a question. The instructions told the AI to ask, but also to act quickly, and it guessed.
- **What changed:** `is_vague` in `limits.py` checks if the message has anything to search for. If
  not, Genie gets no tools for that answer, so it can only ask. It asks at most once.
- **Same run, request 2:** "light jain lunch" found nothing at first, because the AI searched for the
  word "jain". Search now ignores words that never appear in dish names.
- **Same run, speed:** the median answer took 37 seconds. A model that says nothing for 8 seconds is
  now skipped for the next one, and each result records how long every AI call took.
- **Before:** 3 of 4 passed (1 more was not scored, because the AI services were busy).

## 4. Speed and honesty after the second eval run (23 Dec 2026)

- **What we saw:** 5 of 5 passed, but the median answer took 18.6 seconds. The timings showed two
  causes: Gemini often stayed silent, and each tool call took about 2.4 seconds because the database
  was in Ireland, far from the server and the users.
- **What changed:** Groq now comes first, with Gemini as the backup. The database moves to Asia.
- **False claim:** Genie once said "10 ka order ho gaya hai" (ordered) before the user's yes. Nothing
  was ordered, but the words were wrong. Code now cuts any sentence that claims an order.
- **Language:** Genie answered English messages in Hinglish. It now follows the latest message.

## 5. The first full eval run (24 Dec 2026)

- **Result:** 36 of 38 passed, no constraint violations, 2.5 seconds per answer. 2 requests were not
  scored, because both AI services were at their free limits.
- **What failed:** in requests 3 and 12 Genie said "Added." without calling the tool.
- **What the score hid:** requests 6 and 17 passed, but promised "Let me add a popular option" and
  did nothing. The scorer now fails such answers. By the new rule, that run was 34 of 38.
- **What changed:** code hides the false promise and sends the AI back once to really do it. If it
  still does not, Genie says that it could not work the request out.
